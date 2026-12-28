"""Repair crew feasibility, bids, movement, and local state."""
from __future__ import annotations

import copy
import math

from ..models import OPERATORS
from .base import Agent
from . import bdi
from ..market import charge_value


class RepairTeam(Agent):
    def __init__(self, agent_id, skills):
        super().__init__(agent_id)
        self.skills = tuple(skills)
        self.mode = 'IDLE'
        self.catalog: dict[str, dict] = {}
        self.responded: set[str] = set()
        self.current: dict | None = None
        self.reservation_id: str | None = None
        self.charge_requested = False
        self.last_heartbeat = -100
        self.last_failure = False
        self.decision = None
        self.last_observation = None
        self.reviewed = set()
        self.charge_bid_override = None
        self.private_charge_values = {}

    def estimate(self, ctx, body, task):
        """Feasibility first; normalized utility second. Uses public roads + own body."""
        if task['skill'] not in self.skills:
            return None, 'Skill mismatch'
        if body['transit_target'] is not None:
            return None, 'Currently between nodes'
        need_part = not task['part_consumed']
        to_depot, _ = ctx.route(body['position'], 'D')
        to_task, _ = ctx.route('D' if need_part else body['position'], task['node'])
        back, _ = ctx.route(task['node'], 'D')
        if math.isinf(to_task) or math.isinf(back) or (need_part and math.isinf(to_depot)):
            return None, 'No reachable route'
        travel = (to_depot if need_part else 0) + to_task
        remaining = task['duration'] - task['progress']
        energy = (travel + back) * ctx.config.move_energy + remaining * ctx.config.repair_energy
        if body['battery'] < energy + ctx.config.safety_margin:
            return None, f'Energy insufficient: need {energy + ctx.config.safety_margin}, have {body["battery"]}'
        age = min(1.0, max(0, ctx.tick - task['created_tick']) / 100)
        benefit = min(1.0, task['benefit'] / 240)
        dep_gain = 1.0 if task['service'] == 'power' else 0.0
        time_cost = min(1.0, (travel + remaining) / 40)
        energy_cost = energy / ctx.config.energy_capacity
        utility = .45 * benefit + .20 * dep_gain + .10 * age - .15 * time_cost - .10 * energy_cost
        return {'utility': round(utility, 6), 'estimated_ticks': travel + remaining,
                'total_energy': energy, 'components': {'benefit': benefit, 'dependency_gain': dep_gain,
                'age': age, 'time_cost': time_cost, 'energy_cost': energy_cost}}, 'Feasible'

    def move_towards(self, ctx, body, target, assigned=False):
        if body['position'] == target and body['transit_target'] is None:
            return True
        if body['transit_target']:
            nxt = body['transit_target']
        else:
            _, path = ctx.route(body['position'], target)
            if len(path) < 2:
                ctx.record('NO_ROUTE', f'Cannot reach {target}')
                return False
            nxt = path[1]
        ctx.act('MOVE', next_node=nxt,
                task_id=self.current['id'] if assigned and self.current else None,
                epoch=self.current['epoch'] if assigned and self.current else None)
        return False

    def abort(self, ctx, reason):
        ctx.record('LOCAL_ABORT', reason, task_id=self.current['id'] if self.current else None)
        if self.current:
            ctx.send(OPERATORS[self.current['service']], 'REJECT', task_id=self.current['id'],
                     epoch=self.current['epoch'], reason=reason)
        self.current = None
        self.reservation_id = None
        self.mode = 'RETURNING'

    def step(self, ctx):
        body=ctx.team_view()
        old_mode, old_task=self.mode, self.current and self.current['id']
        beliefs=bdi.observe(self,ctx,body)
        self._execute(ctx,body)
        if ctx.tracing:
            # Newly received offers belong to this decision's evidence.
            if body['enabled']:
                beliefs['offers']=[{'task':p['task_id'],'priority':p['task']['priority']}
                    for p in self.catalog.values() if p['close_tick']>ctx.tick and p['task']['skill'] in self.skills]
                self.last_observation=beliefs
            self.decision=bdi.finish(self,ctx,beliefs,old_mode,old_task)

    def _execute(self, ctx, body):
        if not body['enabled']:
            if not self.last_failure:
                ctx.record('TEAM_OFFLINE', 'Simulated team failure; no heartbeat or actions')
            self.last_failure = True
            return
        if self.last_failure:
            ctx.record('TEAM_ONLINE', 'Team returned; old authorization must be checked')
            self.last_failure = False
            if self.mode in ('WAITING_CHARGE','CHARGING') and not body['has_slot']:
                self.mode='IDLE'
                self.charge_requested=False
        own = body['assignment']
        for msg in self.messages():
            p = msg.payload
            if msg.kind == 'ANNOUNCEMENT' and msg.sender in OPERATORS.values():
                if msg.sender == OPERATORS.get(p['task']['service']):
                    old = self.catalog.get(p['task_id'])
                    if old is None or p['epoch'] >= old['epoch']:
                        self.catalog[p['task_id']] = copy.deepcopy(p)
                        if self.current and p['task']['skill'] in self.skills and p['task']['priority'] > self.current['priority'] and p['auction_id'] not in self.reviewed:
                            self.reviewed.add(p['auction_id'])
                            ctx.record('BDI_REVIEW','Higher priority offer observed; retain the exclusive active commitment.',task_id=self.current['id'])
            elif msg.kind == 'AWARD' and msg.sender in OPERATORS.values():
                if (msg.sender != OPERATORS.get(p['task']['service']) or not own
                    or own['task_id'] != p['task_id'] or own['epoch'] != p['epoch']):
                    continue
                if self.current and self.current['id'] == p['task_id']:
                    continue
                estimate, why = self.estimate(ctx, body, p['task'])
                if self.mode != 'IDLE' or estimate is None:
                    ctx.send(msg.sender, 'REJECT', task_id=p['task_id'], epoch=p['epoch'],
                             reason='Team busy' if self.mode != 'IDLE' else why)
                    continue
                if ctx.accept(p['task_id'], p['epoch']):
                    self.current = copy.deepcopy(p['task'])
                    self.reservation_id = None
                    self.mode = 'AWAITING_RESOURCES'
                    ctx.send(msg.sender, 'ACCEPT', task_id=p['task_id'], epoch=p['epoch'])
                    ctx.send('depot', 'RESOURCE_REQUEST', task_id=p['task_id'], epoch=p['epoch'])
                    ctx.record('AWARD_ACCEPTED', f'Accepted {p["task_id"]}', task_id=p['task_id'])
            elif msg.kind == 'RESOURCE_GRANTED' and msg.sender == 'depot':
                if (self.current and p['task_id'] == self.current['id']
                    and p['epoch'] == self.current['epoch'] and self.mode == 'AWAITING_RESOURCES'):
                    self.reservation_id = p['reservation_id']
                    ctx.send(OPERATORS[self.current['service']], 'COMMIT',
                             task_id=p['task_id'], epoch=p['epoch'], reservation_id=self.reservation_id)
                    self.mode = 'AWAITING_START'
            elif msg.kind == 'RESOURCE_DENIED' and msg.sender == 'depot':
                if self.current and (p['task_id'], p['epoch']) == (self.current['id'], self.current['epoch']):
                    self.abort(ctx, p['reason'])
            elif msg.kind == 'START' and self.current:
                if (msg.sender == OPERATORS[self.current['service']]
                    and (p['task_id'], p['epoch']) == (self.current['id'], self.current['epoch'])
                    and self.mode == 'AWAITING_START'):
                    self.mode = 'TO_TASK' if self.current['part_consumed'] else 'TO_DEPOT'
            elif msg.kind == 'CHARGE_GRANTED' and msg.sender == 'depot':
                if self.mode == 'WAITING_CHARGE':
                    self.mode = 'CHARGING'
                    ctx.record('CHARGE_STARTED', 'Charging slot granted')

        # Current authorization is explicitly observable by its team.
        body = ctx.team_view()
        own = body['assignment']
        if self.current:
            if (not own or own['task_id'] != self.current['id']
                or own['epoch'] != self.current['epoch']):
                # Completion is reported by the physical action result, not assumed.
                if (body['last_result'].get('kind') == 'REPAIR'
                    and body['last_result'].get('completed')
                    and body['last_result'].get('task_id') == self.current['id']
                    and body['last_result'].get('epoch') == self.current['epoch']):
                    ctx.send(OPERATORS[self.current['service']], 'COMPLETED',
                             task_id=self.current['id'], epoch=self.current['epoch'])
                    self.current = None
                    self.reservation_id = None
                    self.mode = 'RETURNING'
                else:
                    self.abort(ctx, 'Authorization expired or superseded; old task cannot continue')
            elif own['state']=='ACTIVE' and body['battery'] < bdi.commitment_energy(ctx,body,self.current,self.mode,self.reservation_id):
                ctx.cancel(self.current['id'],self.current['epoch'],self.id,'Energy budget changed')
                self.abort(ctx,'Battery cannot cover remaining repair, return and reserve.')
            elif own['state'] == 'ACTIVE' and ctx.tick - self.last_heartbeat >= 2:
                ctx.send(OPERATORS[self.current['service']], 'HEARTBEAT',
                         task_id=self.current['id'], epoch=self.current['epoch'])
                self.last_heartbeat = ctx.tick

        if self.mode in ('AWAITING_RESOURCES', 'AWAITING_START'):
            return
        if self.mode == 'TO_DEPOT' and self.current:
            if self.move_towards(ctx, body, 'D', assigned=True):
                if self.reservation_id in body['carried']:
                    self.mode = 'TO_TASK'
                else:
                    ctx.act('PICKUP', task_id=self.current['id'], epoch=self.current['epoch'],
                            reservation_id=self.reservation_id)
            return
        if self.mode == 'TO_TASK' and self.current:
            if self.move_towards(ctx, body, self.current['node'], assigned=True):
                self.mode = 'REPAIRING'
            else:
                return
        if self.mode == 'REPAIRING' and self.current:
            ctx.act('REPAIR', task_id=self.current['id'], epoch=self.current['epoch'])
            return
        if self.mode == 'RETURNING':
            if not self.move_towards(ctx, body, 'D'):
                return
            if body['carried']:
                ctx.act('RETURN_PARTS')
                return
            self.mode = 'IDLE'
            ctx.record('TEAM_IDLE', 'At depot and available')
        if self.mode == 'WAITING_CHARGE':
            return
        if self.mode == 'CHARGING':
            if body['battery'] >= ctx.config.energy_capacity:
                ctx.send('depot', 'CHARGE_RELEASE')
                self.charge_requested = False
                self.mode = 'IDLE'
                ctx.record('CHARGE_FINISHED', 'Battery is full')
            else:
                ctx.act('CHARGE')
                return
        if self.mode == 'IDLE':
            candidates = []
            need_charge = body['battery'] < 25
            for p in self.catalog.values():
                if p['auction_id'] in self.responded or ctx.tick >= p['close_tick']:
                    continue
                estimate, reason = self.estimate(ctx, body, p['task'])
                if estimate is None:
                    self.responded.add(p['auction_id'])
                    ctx.send(OPERATORS[p['task']['service']],'REFUSE',task_id=p['task_id'],
                             epoch=p['epoch'],auction_id=p['auction_id'],reason=reason)
                    if p['task']['skill'] in self.skills:
                        need_charge = need_charge or reason.startswith('Energy insufficient')
                        ctx.record('BID_REFUSED', f'{p["task_id"]}: {reason}', task_id=p['task_id'])
                else:
                    candidates.append((estimate['utility'], p['task_id'], p, estimate))
            choice, offer = bdi.idle_choice(candidates,need_charge,body,ctx.config)
            if choice == 'charge':
                if not self.move_towards(ctx, body, 'D'):
                    return
                self.mode = 'WAITING_CHARGE'
                self.charge_requested = True
                value,priority=charge_value(body,self.catalog,ctx.tick,ctx.config)
                report = value if self.charge_bid_override is None else self.charge_bid_override
                request_id = ctx.send('depot', 'CHARGE_REQUEST', bid=report, priority=priority)
                self.private_charge_values[request_id] = value
                ctx.record('CHARGE_REQUESTED', f'Battery={body["battery"]}; requesting charge')
                return
            if choice == 'bid':
                _, _, p, estimate = offer
                self.responded.add(p['auction_id'])
                valid_until = p['close_tick'] + 2 * ctx.config.max_message_delay + 2
                ctx.send(OPERATORS[p['task']['service']], 'BID', task_id=p['task_id'],
                         epoch=p['epoch'], auction_id=p['auction_id'], valid_until=valid_until, **estimate)
                ctx.record('BID_SENT', f'{p["task_id"]}: U={estimate["utility"]:.3f}, '
                           f'energy={estimate["total_energy"]}', task_id=p['task_id'], estimate=estimate)
