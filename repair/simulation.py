"""World rules, simulation ticks, assignment authority, and metrics."""
from __future__ import annotations

import copy
import time
from collections import Counter
from dataclasses import asdict

from .agents.base import Agent
from .agents.context import AgentContext
from .agents.depot import DepotAgent
from .agents.operator import UtilityOperator
from .agents.team import RepairTeam
from .messaging import MessageBus
from .market import score_round
from .models import OPERATORS, SERVICES, TEAM_IDS, VERSION, Assignment, Config, Reservation, TeamBody


class Simulation:
    def __init__(self, tasks, roads, config=None, scenario='demo', initial_stock=None,
                 low_batteries=False, quiet=False, verbose=False, step_delay=0.0):
        self.config = config or Config()
        self.scenario = scenario
        self.roads = roads
        self.tick = 0
        self.tasks = {t.id: copy.deepcopy(t) for t in tasks}
        if len(self.tasks) != len(tasks):
            raise ValueError('Task IDs must be unique')
        for t in self.tasks.values():
            if (t.service not in SERVICES or t.duration < 1 or t.node not in roads.graph
                or t.part not in ('electrical', 'mechanical', 'telecom')
                or any(s not in SERVICES for s in t.prerequisites)):
                raise ValueError('Invalid task: ' + t.id)
        skill_sets = [('electrical',), ('electrical', 'telecom'),
                      ('mechanical',), ('mechanical', 'telecom')]
        self.agents: dict[str, Agent] = {OPERATORS[s]: UtilityOperator(s) for s in SERVICES}
        self.bodies: dict[str, TeamBody] = {}
        for i, (team_id, skills) in enumerate(zip(TEAM_IDS, skill_sets)):
            self.agents[team_id] = RepairTeam(team_id, skills)
            battery = 10 + i if low_batteries else self.config.energy_capacity
            self.bodies[team_id] = TeamBody(team_id, skills, battery=battery)
        self.agents['depot'] = DepotAgent()
        self.bus = MessageBus(self.config)
        for agent in self.agents.values(): agent.on_read=self._mail_read
        self.stock = dict(initial_stock if initial_stock is not None else
                          {'electrical': 3, 'mechanical': 3, 'telecom': 3})
        if set(self.stock) != {'electrical', 'mechanical', 'telecom'} or any(
            not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in self.stock.values()):
            raise ValueError('Stock must contain three nonnegative integer counts')
        self.initial_stock = dict(self.stock)
        self.consumed: Counter[str] = Counter()
        self.reservations: dict[str, Reservation] = {}
        self.reservation_serial = 0
        self.assignments: dict[str, Assignment] = {}
        self.charge_authority: dict[str, int] = {}
        self.actions: dict[str, tuple[str, dict]] = {}
        self.events: list[dict] = []
        self.warehouse={'active':False,'incident':0,'denials':0,'event_tick':None,'task':None,'reason':None}
        self.quiet = quiet
        self.verbose = verbose
        self.step_delay = step_delay
        self.repair_work = Counter()
        self.capture_decisions = True
        self.metrics = {'service_loss_area': 0, 'energy_used': 0, 'reassignments': 0,
                        'stale_actions_rejected': 0, 'invariant_checks': 0,
                        'invariant_violations': 0}
        self.failed_once = False
        self.failed_team: str | None = None
        self.return_tick: int | None = None
        self.failure_task: str | None = None
        self.failure_tick: int | None = None
        self.recovery_tick: int | None = None
        self.power_interlock = False

    def _mail_read(self,msg,duplicate):
        row=self.bus.rows.get(msg.id)
        if row is not None: row.setdefault('consumed',[]).append({'tick':self.tick,'ignored':duplicate})

    def record(self, kind, actor, text, **data):
        event = {'sequence': len(self.events) + 1, 'tick': self.tick,
                 'kind': kind, 'actor': actor, 'text': text, 'data': copy.deepcopy(data)}
        self.events.append(event)
        if kind=='RESOURCE_DENIED' and actor=='depot':
            if not self.warehouse['active']: self.warehouse['incident']=event['sequence']
            self.warehouse.update(active=True,denials=self.warehouse['denials']+1,
                                  event_tick=self.tick,task=data.get('task_id'),reason=text)
        noisy = {'BID_SENT', 'BID_REFUSED', 'REPORT_RECEIVED', 'TEAM_IDLE'}
        if not self.quiet and (self.verbose or kind not in noisy):
            print(f'[t={self.tick:03d}] {actor:<11} {kind:<22} {text}')

    def service_state(self):
        own = {s: all(t.state == 'COMPLETED' for t in self.tasks.values() if t.service == s)
               for s in SERVICES}
        power = own['power'] and not self.power_interlock
        return {'power': power, 'water': own['water'] and power,
                'telecom': own['telecom'] and power}

    def set_power_interlock(self, active, **evidence):
        self.power_interlock = active
        if active:
            # Simulate protective isolation at the authoritative environment boundary.
            self.record('THERMAL_TRIPPED', 'thermal_interlock',
                        'Temperature threshold reached; simulated power isolated', **evidence)
        else:
            self.record('THERMAL_RESET', 'thermal_interlock',
                        'Temperature cleared; simulated power isolation released', **evidence)

    def assignment_for(self, team_id):
        return next((a for a in self.assignments.values() if a.team_id == team_id), None)

    def authorized(self, team_id, task_id, epoch):
        a = self.assignments.get(task_id)
        return bool(a and a.team_id == team_id and a.epoch == epoch
                    and a.state == 'ACTIVE' and self.tick < a.deadline)

    def create_award(self, operator_id, task_id, epoch, team_id, auction_id):
        t = self.tasks.get(task_id)
        body = self.bodies.get(team_id)
        if (not t or not body or operator_id != OPERATORS[t.service]
            or t.epoch != epoch or t.state != 'OPEN' or task_id in self.assignments
            or self.assignment_for(team_id) is not None or team_id in self.charge_authority):
            return False
        # The registry does not rank candidates and does not inspect team utility.
        self.assignments[task_id] = Assignment(task_id, epoch, team_id, operator_id,
                                             auction_id, self.tick + self.config.pending_ttl)
        t.state = 'AWARDED'
        return True

    def accept_award(self, team_id, task_id, epoch):
        a = self.assignments.get(task_id)
        if not a or (a.team_id, a.epoch, a.state) != (team_id, epoch, 'PENDING'):
            return False
        if self.tick >= a.deadline:
            return False
        a.accepted = True
        return True

    def available_stock(self):
        held = Counter(r.part for r in self.reservations.values()
                       if r.status == 'RESERVED' and r.quantity == 1)
        return {part: self.stock[part] - held[part] for part in self.stock}

    def reserve_part(self, task_id, epoch, team_id):
        a = self.assignments.get(task_id)
        t = self.tasks.get(task_id)
        if (not a or not t or (a.team_id, a.epoch, a.state) != (team_id, epoch, 'PENDING')
            or not a.accepted or self.tick >= a.deadline):
            return None, 'Invalid or expired pending assignment'
        if a.reservation_id:
            return a.reservation_id, 'Reservation already exists'
        qty = 0 if t.part_consumed else 1
        if qty and self.available_stock()[t.part] < 1:
            return None, 'No available ' + t.part + ' spare part'
        self.reservation_serial += 1
        rid = f'res-{self.reservation_serial:05d}'
        self.reservations[rid] = Reservation(rid, task_id, epoch, team_id, t.part, qty)
        a.reservation_id = rid
        return rid, 'Reserved'

    def commit_award(self, operator_id, task_id, epoch, team_id, rid):
        a = self.assignments.get(task_id)
        r = self.reservations.get(rid)
        if (not a or not r or a.operator_id != operator_id
            or (a.team_id, a.epoch, a.state) != (team_id, epoch, 'PENDING')
            or not a.accepted or a.reservation_id != rid or r.status != 'RESERVED'
            or (r.task_id, r.epoch, r.team_id) != (task_id, epoch, team_id)
            or self.tick >= a.deadline):
            return False
        a.state = 'ACTIVE'
        a.deadline = self.tick + self.config.lease_ttl
        self.tasks[task_id].state = 'COMMITTED'
        self.record('ASSIGNMENT_COMMITTED', operator_id, f'{task_id} -> {team_id}; epoch={epoch}',
                    task_id=task_id, epoch=epoch, team_id=team_id)
        return True

    def renew_assignment(self, operator_id, task_id, epoch, team_id):
        if not self.authorized(team_id, task_id, epoch):
            return False
        a = self.assignments[task_id]
        if a.operator_id != operator_id:
            return False
        a.deadline = self.tick + self.config.lease_ttl
        return True

    def cancel_assignment(self, requester, task_id, epoch, team_id, reason):
        a = self.assignments.get(task_id)
        if (not a or (a.epoch, a.team_id) != (epoch, team_id)
            or requester not in (team_id, a.operator_id, 'clock')):
            return False
        if a.reservation_id:
            r = self.reservations[a.reservation_id]
            if r.status == 'RESERVED':
                r.status = 'RELEASED'  # stock was never decremented
        if requester == 'clock':
            self.bus.send(self.tick, a.operator_id, team_id, 'TIMEOUT_NOTICE',
                          dict(task_id=task_id,epoch=epoch,auction_id=a.auction_id,reason=reason))
        del self.assignments[task_id]
        t = self.tasks[task_id]
        t.epoch += 1
        t.state = 'OPEN'
        self.metrics['reassignments'] += 1
        self.record('TASK_REOPENED', requester, f'{task_id}: {reason}; new epoch={t.epoch}',
                    task_id=task_id, epoch=t.epoch, previous_team=team_id)
        return True

    def charging_outcome(self, cleared):
        # Observer/export only. The depot never receives private values.
        private = {team:self.agents[team].private_charge_values[request]
                   for team,request in cleared['request_ids'].items()}
        return score_round(cleared, private)

    def eligible_charge(self, team_id):
        body=self.bodies.get(team_id)
        return bool(body and body.enabled and body.position=='D' and not body.transit_target
                    and not self.assignment_for(team_id) and team_id not in self.charge_authority)

    def grant_charge(self, team_id):
        if not self.eligible_charge(team_id) or len(self.charge_authority) >= self.config.charge_slots:
            return False
        self.charge_authority[team_id] = self.tick + 2 * self.config.max_message_delay + 15
        return True

    def fail_team(self, team_id, *, track_recovery=True):
        body = self.bodies[team_id]
        body.enabled = False
        self.charge_authority.pop(team_id, None)
        a = self.assignment_for(team_id)
        self.record('FAILURE_INJECTED', 'environment', f'{team_id} failed; lease is NOT revoked immediately',
                    team_id=team_id, task_id=a.task_id if a else None)
        if a and track_recovery:
            self.failure_task, self.failure_tick = a.task_id, self.tick

    def record_recovery_progress(self, task_id, team_id):
        if (self.failure_task == task_id and self.recovery_tick is None
            and self.tick > self.failure_tick):
            self.recovery_tick = self.tick
            self.record('RECOVERY_PROGRESS', team_id, f'{task_id} making progress again', task_id=task_id)

    def _reject_action(self, body, kind, reason):
        body.last_result = {'kind': kind, 'ok': False, 'reason': reason}
        if reason == 'Stale or invalid authorization':
            self.metrics['stale_actions_rejected'] += 1
        self.record('ACTION_REJECTED', body.id, f'{kind}: {reason}')

    def apply_action(self, team_id, kind, p):
        body = self.bodies[team_id]
        if not body.enabled:
            self._reject_action(body, kind, 'Team disabled')
            return
        tid, epoch = p.get('task_id'), p.get('epoch')
        if kind in ('REPAIR', 'PICKUP') or (kind == 'MOVE' and tid is not None):
            if not self.authorized(team_id, tid, epoch):
                self._reject_action(body, kind, 'Stale or invalid authorization')
                return
        if kind == 'MOVE':
            target = p.get('next_node')
            if target not in self.roads.graph.get(body.position, {}):
                self._reject_action(body, kind, 'Not an adjacent road')
                return
            if body.transit_target and body.transit_target != target:
                self._reject_action(body, kind, 'Cannot change direction midway along an edge')
                return
            if tid is None:
                _, path = self.roads.route(body.position, 'D')
                if not body.transit_target and (len(path) < 2 or target != path[1]):
                    self._reject_action(body, kind, 'Unassigned movement is only return-to-depot')
                    return
            if body.battery < self.config.move_energy:
                self._reject_action(body, kind, 'Insufficient movement energy')
                return
            if body.transit_target is None:
                body.transit_target = target
                body.transit_remaining = self.roads.graph[body.position][target]
            body.transit_remaining -= 1
            body.battery -= self.config.move_energy
            self.metrics['energy_used'] += self.config.move_energy
            if body.transit_remaining == 0:
                body.position = target
                body.transit_target = None
                self.record('ARRIVED', team_id, f'At {target}', node=target)
            body.last_result = {'kind': kind, 'ok': True}
        elif kind == 'PICKUP':
            rid = p.get('reservation_id')
            r = self.reservations.get(rid)
            a = self.assignments[tid]
            if (not r or a.reservation_id != rid or r.team_id != team_id
                or body.position != 'D' or body.transit_target or r.status != 'RESERVED'):
                self._reject_action(body, kind, 'Invalid pickup location or reservation')
                return
            if r.quantity:
                if self.stock[r.part] < 1:
                    raise RuntimeError('Ledger corruption: reserved part unavailable')
                self.stock[r.part] -= 1
                body.carried[rid] = r.part
                r.status = 'PICKED'
            else:
                r.status = 'CONSUMED'  # zero-quantity continuation token
            body.last_result = {'kind': kind, 'ok': True}
            self.record('PART_PICKED_UP', team_id, f'{tid}: quantity={r.quantity}', task_id=tid, quantity=r.quantity)
        elif kind == 'REPAIR':
            t = self.tasks[tid]
            if body.position != t.node or body.transit_target:
                self._reject_action(body, kind, 'Not at the task site')
                return
            if t.skill not in body.skills:
                self._reject_action(body, kind, 'Skill mismatch')
                return
            if any(not self.service_state()[s] for s in t.prerequisites):
                self._reject_action(body, kind, 'Dependency is not available')
                return
            if body.battery < self.config.repair_energy:
                self._reject_action(body, kind, 'Insufficient repair energy')
                return
            if not t.part_consumed:
                rid = self.assignments[tid].reservation_id
                r = self.reservations[rid]
                if r.status != 'PICKED' or body.carried.get(rid) != t.part:
                    self._reject_action(body, kind, 'Required part is not physically carried')
                    return
                del body.carried[rid]
                r.status = 'CONSUMED'
                self.consumed[t.part] += 1
                t.part_consumed = True
                self.record('PART_CONSUMED', team_id, f'{tid}: one {t.part} part', task_id=tid)
            if t.state != 'IN_PROGRESS':
                t.state = 'IN_PROGRESS'
                self.record('REPAIR_STARTED', team_id, f'{tid}: progress {t.progress}/{t.duration}',
                            task_id=tid, epoch=t.epoch, services=self.service_state())
            self.record_recovery_progress(tid, team_id)
            self.repair_work[team_id] += 1
            t.progress += 1
            body.battery -= self.config.repair_energy
            self.metrics['energy_used'] += self.config.repair_energy
            completed = t.progress == t.duration
            body.last_result = {'kind': kind, 'ok': True, 'progress': t.progress, 'completed': completed,
                                'task_id': tid, 'epoch': epoch}
            if completed:
                t.state = 'COMPLETED'
                t.completed_tick = self.tick + 1
                del self.assignments[tid]
                self.record('TASK_COMPLETED', team_id, f'{tid} completed', task_id=tid, epoch=t.epoch)
        elif kind == 'RETURN_PARTS':
            if body.position != 'D' or body.transit_target:
                self._reject_action(body, kind, 'Parts can return only at depot')
                return
            for rid, part in list(body.carried.items()):
                self.stock[part] += 1
                self.reservations[rid].status = 'RETURNED'
                del body.carried[rid]
            body.last_result = {'kind': kind, 'ok': True}
            self.record('PARTS_RETURNED', team_id, 'Carried parts physically returned')
        elif kind == 'CHARGE':
            if (team_id not in self.charge_authority or body.position != 'D'
                or body.transit_target or self.assignment_for(team_id)):
                self._reject_action(body, kind, 'No valid charging slot')
                return
            body.battery = min(self.config.energy_capacity, body.battery + self.config.charge_rate)
            self.charge_authority[team_id] = self.tick + 5
            body.last_result = {'kind': kind, 'ok': True}
        else:
            self._reject_action(body, kind, 'Unknown action')

    def check_invariants(self):
        """Live checks: actual resource accounting, exclusivity, battery and progress."""
        problems = []
        if len({a.team_id for a in self.assignments.values()}) != len(self.assignments):
            problems.append('team has multiple assignments')
        for tid, a in self.assignments.items():
            t = self.tasks[tid]
            if a.epoch != t.epoch or t.state == 'COMPLETED':
                problems.append('assignment refers to stale/completed task')
            if a.state == 'ACTIVE' and a.reservation_id not in self.reservations:
                problems.append('active assignment without reservation')
        carried = Counter(part for b in self.bodies.values() for part in b.carried.values())
        for part, initial in self.initial_stock.items():
            if self.stock[part] < 0 or self.available_stock()[part] < 0:
                problems.append('negative or over-reserved inventory')
            if self.stock[part] + carried[part] + self.consumed[part] != initial:
                problems.append('stock conservation violated')
        for body in self.bodies.values():
            if not 0 <= body.battery <= self.config.energy_capacity:
                problems.append('battery outside bounds')
            for rid, part in body.carried.items():
                r = self.reservations.get(rid)
                if not r or r.status != 'PICKED' or r.team_id != body.id or r.part != part:
                    problems.append('carried resource not backed by pickup ledger')
        for t in self.tasks.values():
            if not 0 <= t.progress <= t.duration:
                problems.append('invalid progress')
            if (t.state == 'COMPLETED') != (t.progress == t.duration):
                problems.append('completion and progress disagree')
            if t.progress and not t.part_consumed:
                problems.append('repair progress without consumed resource')
        if any(self.assignment_for(team) for team in self.charge_authority):
            problems.append('team cannot simultaneously charge and hold a repair assignment')
        if len(self.charge_authority) > self.config.charge_slots:
            problems.append('too many charging slots')
        self.metrics['invariant_checks'] += 1
        if problems:
            self.metrics['invariant_violations'] += len(problems)
            raise RuntimeError('INVARIANT VIOLATION: ' + '; '.join(problems))

    def inject_scenario_events(self):
        if self.scenario != 'recovery':
            return
        if not self.failed_once:
            for team_id in TEAM_IDS:
                a = self.assignment_for(team_id)
                if a and self.tasks[a.task_id].service == 'power' and self.tasks[a.task_id].progress >= 2:
                    self.failed_once = True
                    self.failed_team = team_id
                    self.fail_team(team_id)
                    self.return_tick = self.tick + self.config.lease_ttl + 3 * self.config.max_message_delay + 15
                    break
        elif self.return_tick is not None and self.tick >= self.return_tick:
            self.bodies[self.failed_team].enabled = True
            self.record('RETURN_INJECTED', 'environment', f'{self.failed_team} enabled again')
            self.return_tick = None

    def step(self):
        self.inject_scenario_events()
        # Expiry is authoritative: an old authorization becomes invalid before reallocation.
        for tid, a in list(self.assignments.items()):
            if self.tick >= a.deadline:
                self.cancel_assignment('clock', tid, a.epoch, a.team_id, 'Lease/handshake timeout')
        for team_id, deadline in list(self.charge_authority.items()):
            if self.tick >= deadline:
                del self.charge_authority[team_id]
        for msg in self.bus.deliver(self.tick):
            self.agents[msg.receiver].receive(msg)
        self.actions = {}
        # Stable order is part of reproducibility, not a central decision policy.
        for agent_id in sorted(self.agents):
            agent = self.agents[agent_id]
            agent.step(AgentContext(self, agent))
        before = self.service_state()
        demand = {'power': 100, 'water': 80, 'telecom': 60}
        self.metrics['service_loss_area'] += sum(demand[s] for s in SERVICES if not before[s])
        for team_id in sorted(self.actions):
            kind, payload = self.actions[team_id]
            self.apply_action(team_id, kind, payload)
        self.check_invariants()
        self.tick += 1

    def all_complete(self):
        return all(t.state == 'COMPLETED' for t in self.tasks.values())

    def has_pending_scenario_events(self):
        return self.return_tick is not None

    def settled(self):
        return all(not b.enabled or (b.position == 'D' and b.transit_target is None
                   and self.agents[b.id].mode == 'IDLE' and not b.carried)
                   for b in self.bodies.values()) and not self.charge_authority

    def run(self):
        for _ in range(self.config.max_ticks):
            self.step()
            if self.all_complete() and self.settled() and not self.has_pending_scenario_events():
                break
            if self.step_delay:
                time.sleep(self.step_delay)
        return self.summary()

    def summary(self):
        states = self.service_state()
        incomplete = [t.id for t in self.tasks.values() if t.state != 'COMPLETED']
        return {'version': VERSION, 'scenario': self.scenario, 'agent_count': len(self.agents),
                'ticks': self.tick, 'tasks_completed': len(self.tasks) - len(incomplete),
                'tasks_total': len(self.tasks), 'incomplete_tasks': incomplete,
                'services': states, 'services_restored': sum(states.values()),
                'stock_at_depot': dict(self.stock), 'available_stock': self.available_stock(),
                'consumed_parts': dict(self.consumed), 'messages_sent': self.bus.sent,
                'messages_delivered': self.bus.delivered, 'duplicate_deliveries_scheduled': self.bus.duplicates,
                'recovery_time_ticks': (self.recovery_tick - self.failure_tick)
                    if self.recovery_tick is not None and self.failure_tick is not None else None,
                'all_teams_settled': self.settled(), **self.metrics}

    def snapshot(self, *, include_logs=True):
        """Observer/export view. This full view is NOT passed to any agent."""
        snapshot = {'summary': self.summary(), 'config': asdict(self.config),
                'tasks': [t.description() for t in self.tasks.values()],
                'teams': {k: {**asdict(b), 'mode': self.agents[k].mode,
                             'last_decision': self.agents[k].reason} for k, b in self.bodies.items()},
                'assignments': [asdict(a) for a in self.assignments.values()],
                'reservations': [asdict(r) for r in self.reservations.values()],
                'operators': {OPERATORS[s]: {'known_services': dict(self.agents[OPERATORS[s]].known_services),
                             'last_decision': self.agents[OPERATORS[s]].reason} for s in SERVICES}}
        if include_logs:
            snapshot.update(events=copy.deepcopy(self.events), messages=copy.deepcopy(self.bus.log))
        return snapshot
