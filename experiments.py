"""Validated experiment inputs and reproducible scheduled events for REPAIR."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite

import repair as engine
from repair.agents.thermal import ThermalPort

SCENARIOS = ('demo', 'recovery', 'charging', 'shortage', 'dependency')
EXPERIMENT_SCHEMA = 'repair-experiment/1'
POLICIES = ('utility', 'first_eligible')
PARTS = ('electrical', 'mechanical', 'telecom')
DEFAULT_THRESHOLD = 40.0


def require_fields(value, allowed, label):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError(f'Invalid {label} fields')
    return value


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label} must be an integer from {low} to {high}')
    return value


def number(value, low, high, label):
    if type(value) not in (int, float) or not isfinite(value) or not low <= value <= high:
        raise ValueError(f'{label} must be a number from {low} to {high}')
    return float(value)


def title(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 100
        or any(ord(ch) < 32 for ch in value)):
        raise ValueError('Experiment name must contain 1–100 printable characters')
    return value.strip()


@dataclass(frozen=True)
class Experiment:
    name: str
    scenario: str
    config: engine.Config
    policy: str
    stock: dict | None
    tasks: tuple | None
    events: tuple
    threshold: float
    manual_thermal: bool
    charging_policy: str
    initial_batteries: dict
    bid_overrides: dict
    network_faults: dict
    charge_priorities: dict

    def export(self):
        return {'schema': EXPERIMENT_SCHEMA, 'name': self.name,
                'scenario': self.scenario, 'config': asdict(self.config), 'policy': self.policy,
                'stock': self.stock, 'tasks': list(self.tasks) if self.tasks is not None else None,
                'events': list(self.events), 'charging_policy':self.charging_policy,
                'initial_batteries':dict(self.initial_batteries),'bid_overrides':dict(self.bid_overrides),
                'network_faults':dict(self.network_faults),'charge_priorities':dict(self.charge_priorities),
                'thermal_threshold_c': self.threshold, 'manual_thermal': self.manual_thermal}


def parse_experiment(data):
    raw = require_fields(data, ('schema', 'name', 'scenario', 'config', 'policy',
                               'stock', 'tasks', 'events', 'thermal_threshold_c',
                               'manual_thermal','charging_policy','initial_batteries','bid_overrides','network_faults','charge_priorities'), 'experiment')
    if raw.get('schema', EXPERIMENT_SCHEMA) != EXPERIMENT_SCHEMA:
        raise ValueError('Unknown experiment schema')
    scenario = raw.get('scenario', 'recovery')
    if scenario not in SCENARIOS:
        raise ValueError('Unknown scenario')
    policy = raw.get('policy', 'utility')
    if policy not in POLICIES:
        raise ValueError('Unknown dispatch policy')
    supplied = require_fields(raw.get('config', {}), asdict(engine.Config()), 'configuration')
    bounds = {
        'seed': (0, 2147483647), 'max_ticks': (1, 600), 'max_message_delay': (1, 5),
        'energy_capacity': (13, 1000), 'move_energy': (1, 100), 'repair_energy': (1, 100),
        'safety_margin': (0, 100), 'charge_rate': (1, 100), 'charge_slots': (1, 4),
    }
    clean = {key: integer(value, *bounds[key], key)
             if key != 'duplicate_rate' else number(value, 0, 1, key)
             for key, value in supplied.items()}
    config = engine.Config(**clean)
    stock = raw.get('stock')
    if stock is not None:
        require_fields(stock, PARTS, 'stock')
        if set(stock) != set(PARTS):
            raise ValueError('Stock must define electrical, mechanical and telecom quantities')
        stock = {key: integer(value, 0, 1000, key) for key, value in stock.items()}
    tasks = raw.get('tasks')
    if tasks is not None:
        standard = engine.build_simulation('demo', quiet=True).tasks
        if not isinstance(tasks, list) or len(tasks) > len(standard):
            raise ValueError('Expected up to six tasks from the standard road graph')
        seen = set()
        selected = []
        for task in tasks:
            require_fields(task, ('id', 'duration', 'benefit', 'priority'), 'task')
            task_id = task.get('id')
            if not isinstance(task_id, str) or task_id not in standard or task_id in seen:
                raise ValueError('Choose a unique standard task ID')
            default = standard[task_id]
            selected.append({
                'id': task_id,
                'duration': integer(task.get('duration', default.duration), 1, 100, 'work ticks'),
                'benefit': number(task.get('benefit', default.benefit), 0, 1000, 'benefit'),
                'priority': integer(task.get('priority', default.priority), 0, 100, 'priority'),
            })
            seen.add(task_id)
        tasks = tuple(selected)
    events = raw.get('events', [])
    if not isinstance(events, list) or len(events) > 30:
        raise ValueError('Expected at most 30 scheduled events')
    parsed = []
    ends = {}
    for item in events:
        require_fields(item, ('tick', 'kind', 'team_id', 'duration', 'temp_c'), 'event')
        tick = integer(item.get('tick'), 0, config.max_ticks - 1, 'event tick')
        kind = item.get('kind')
        if kind == 'team_failure':
            require_fields(item, ('kind', 'tick', 'team_id', 'duration'), 'team failure')
            team = item.get('team_id')
            if team not in engine.TEAM_IDS:
                raise ValueError('Unknown team ID')
            duration = integer(item.get('duration'), 1, config.max_ticks, 'offline duration')
            parsed.append({'kind': kind, 'tick': tick, 'team_id': team, 'duration': duration})
        elif kind == 'temperature':
            require_fields(item, ('kind', 'tick', 'temp_c'), 'temperature event')
            parsed.append({'kind': kind, 'tick': tick,
                           'temp_c': number(item.get('temp_c'), -40, 125, 'temperature')})
        elif kind == 'thermal_reset':
            require_fields(item, ('kind', 'tick'), 'thermal reset')
            parsed.append({'kind': kind, 'tick': tick})
        else:
            raise ValueError('Event kind must be team_failure, temperature or thermal_reset')
    parsed.sort(key=lambda event: event['tick'])
    for event in parsed:
        if event['kind'] != 'team_failure':
            continue
        team = event['team_id']
        if event['tick'] < ends.get(team, -1):
            raise ValueError(f'Overlapping scripted failures for {team}')
        ends[team] = event['tick'] + event['duration']
    name = title(raw.get('name', scenario.replace('_', ' ').title()))
    threshold = number(raw.get('thermal_threshold_c', DEFAULT_THRESHOLD), 25, 80, 'threshold')
    manual_thermal = raw.get('manual_thermal', False)
    if type(manual_thermal) is not bool:
        raise ValueError('manual_thermal must be a boolean')
    from repair.market import POLICIES as CHARGING, points
    charging=raw.get('charging_policy','fifo')
    if charging not in CHARGING: raise ValueError('Unknown charging policy')
    batteries={t:integer(v,0,config.energy_capacity,'initial battery') for t,v in
               require_fields(raw.get('initial_batteries',{}),engine.TEAM_IDS,'starting batteries').items()}
    bids={t:points(v) for t,v in require_fields(raw.get('bid_overrides',{}),engine.TEAM_IDS,'charge bids').items()}
    faults=require_fields(raw.get('network_faults',{}),('late_bid','duplicate_bid'),'network faults')
    if any(type(v) is not bool for v in faults.values()): raise ValueError('Network fault flags are booleans')
    priorities={t:integer(v,0,100,'public priority') for t,v in
                require_fields(raw.get('charge_priorities',{}),engine.TEAM_IDS,'public charge priorities').items()}
    return Experiment(name, scenario, config, policy, stock, tasks, tuple(parsed), threshold, manual_thermal,
                      charging,batteries,bids,dict(faults),priorities)


class ExperimentSimulation(engine.Simulation):
    def __init__(self, experiment):
        # The original scenario builder supplies the map, workload, and defaults.
        base = engine.build_simulation(experiment.scenario, experiment.config, quiet=True)
        tasks = list(base.tasks.values())
        if experiment.tasks is not None:
            standard = engine.build_simulation('demo', quiet=True).tasks
            tasks = []
            for data in experiment.tasks:
                source = standard[data['id']].description()
                tasks.append(engine.Task(**{**source, **data}))
        super().__init__(tasks, base.roads, experiment.config,
                         scenario=experiment.scenario, quiet=True,
                         initial_stock=experiment.stock if experiment.stock is not None else base.initial_stock,
                         low_batteries=experiment.scenario == 'charging')
        for agent in self.agents.values():
            if isinstance(agent, engine.UtilityOperator):
                agent.dispatch_policy = experiment.policy
        for team,value in experiment.initial_batteries.items():
            self.bodies[team].battery=value
        self.agents['depot'].priorities=experiment.charge_priorities
        self.agents['depot'].charge_policy=experiment.charging_policy
        for team, report in experiment.bid_overrides.items():
            self.agents[team].charge_bid_override = report
        self.bus.faults=experiment.network_faults
        self.power_agent=self.agents['power_op']
        self.thermal=self.power_agent.configure_thermal(ThermalPort(lambda:self.tick,lambda:self.power_interlock,
                                    self.set_power_interlock,self.record),experiment.threshold)
        self.manual_thermal = experiment.manual_thermal
        self.script = {}
        for event in experiment.events:
            self.script.setdefault(event['tick'], []).append(event)
        self.scripted_returns = {}
        self.scripted_failures = []
        self.scripted_recoveries = []
        self.use_preset_failure = not any(e['kind'] == 'team_failure' for e in experiment.events)

    def has_pending_scenario_events(self):
        return super().has_pending_scenario_events() or bool(self.script or self.scripted_returns)

    def inject_scenario_events(self):
        if self.use_preset_failure:
            super().inject_scenario_events()
        for team, at in tuple(self.scripted_returns.items()):
            if self.tick >= at:
                self.bodies[team].enabled = True
                del self.scripted_returns[team]
                self.record('RETURN_INJECTED', 'environment', f'{team} enabled again', team_id=team)
        for event in self.script.pop(self.tick, ()):
            if event['kind'] == 'team_failure':
                team = event['team_id']
                assignment = self.assignment_for(team)
                task_id = assignment.task_id if assignment else None
                self.fail_team(team, track_recovery=False)
                self.scripted_returns[team] = self.tick + event['duration']
                self.scripted_failures.append((self.tick, team, task_id))
            elif event['kind'] == 'temperature':
                self.power_agent.perceive_temperature(event['temp_c'], 'script')
            else:
                try:
                    self.power_agent.request_reconnection()
                except ValueError as error:
                    self.record('THERMAL_RESET_BLOCKED', 'thermal_interlock', str(error))

    def record_recovery_progress(self, task_id, team_id):
        super().record_recovery_progress(task_id, team_id)
        for failure in self.scripted_failures:
            at, failed_team, task = failure
            if task == task_id and failed_team != team_id and self.tick > at:
                self.scripted_recoveries.append(self.tick - at)
                self.record('RECOVERY_PROGRESS', team_id, f'{task_id} making progress again',
                            task_id=task_id, failed_team=failed_team, failure_tick=at)
        self.scripted_failures[:] = [failure for failure in self.scripted_failures
                                     if not (failure[2] == task_id and self.tick > failure[0])]

    def summary(self):
        result = super().summary()
        if result['recovery_time_ticks'] is None and self.scripted_recoveries:
            result['recovery_time_ticks'] = self.scripted_recoveries[0]
        return result

