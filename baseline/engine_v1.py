#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
REPAIR - Part 1: eight agents, simulation, messages and resources in ONE file.
Python 3.10+; STANDARD LIBRARY ONLY. No pip install, API key or internet needed.

QUICK START (Windows Terminal / VS Code Terminal):
    python repair_agents_part1.py
    python repair_agents_part1.py --scenario recovery
    python repair_agents_part1.py --scenario charging
    python repair_agents_part1.py --self-test
    python repair_agents_part1.py --scenario demo --export run.json
If Windows does not recognise 'python', replace it with 'py'.

الملف الأول للمشروع: 3 مشغلي خدمات + 4 فرق إصلاح + مخزن/شحن = 8 Agents.
ابدأ بـ --self-test ثم شغل السيناريو العادي، وبعده recovery.
البرنامج يعرض تشغيلًا حقيقيًا في Terminal؛ الداشبورد وESP32 مراحل لاحقة.
الأرقام تعليمية وليست قياسات لمرافق حقيقية. لا توجد مكتبات خارجية.

SECTIONS:
  1. Configuration and data contracts
  2. Public road map (Dijkstra)
  3. Deterministic message bus
  4. Agent base and restricted observation/action context
  5. UtilityOperator (3 instances)
  6. RepairTeam (4 instances)
  7. DepotAgent (1 instance)
  8. Simulation: physical rules, authority, resources and metrics
  9. Scenario builders, output and JSON export
 10. Self-tests and CLI

IMPLEMENTED: auctions, local feasibility/utility, assignment epochs and leases,
reservation/pickup/consumption/return, charging slots, dependencies, partial work,
delay/duplicate messages, injected agent failure, recovery, invariants, JSON log.

EXPLICIT LIMITS: one process; simulated agent failure (not process crash);
reliable delivery with bounded delay/optional duplicates (NO message loss);
public static roads; three binary services; fixed faults at run start; no ML,
LLM, SQL, API, GUI, hardware, centralized baseline or road closures in Part 1.
The local clock/authority is a simulation correctness mechanism, not a scheduler.
Operators choose awards; teams choose bids; depot chooses resource/charge order.

TRANSACTION POLICY: pending award -> team accepts -> depot reserves -> team
COMMIT -> operator authorizes -> START -> pickup -> travel -> repair -> complete.
One pending/active assignment per team. No action before valid authorization.
Part is consumed on first repair tick, once per physical repair task; partial
progress and consumed flag survive reallocation. Uncollected reserves release;
collected parts return only physically at depot; a failed carrier retains them.
"""
from __future__ import annotations

import argparse
import copy
import heapq
import json
import math
import random
import sys
import time
import unittest
from collections import Counter, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VERSION = '1.0.0'
SERVICES = ('power', 'water', 'telecom')
TEAM_IDS = ('team_1', 'team_2', 'team_3', 'team_4')
OPERATORS = {s: s + '_op' for s in SERVICES}

# ============================================================================
# 1. CONFIGURATION AND DATA CONTRACTS | الإعدادات وشكل البيانات
# ============================================================================
@dataclass(frozen=True)
class Config:
    max_ticks: int = 240
    seed: int = 7
    max_message_delay: int = 1
    duplicate_rate: float = 0.0
    energy_capacity: int = 100
    move_energy: int = 1
    repair_energy: int = 2
    safety_margin: int = 5
    charge_rate: int = 10
    charge_slots: int = 2

    def __post_init__(self):
        if self.max_ticks < 1 or not 1 <= self.max_message_delay <= 5:
            raise ValueError('max_ticks must be positive; delay must be 1..5 ticks')
        if not 0 <= self.duplicate_rate <= 1:
            raise ValueError('duplicate_rate must be between 0 and 1')
        if min(self.energy_capacity, self.move_energy, self.repair_energy,
               self.charge_rate, self.charge_slots) <= 0 or self.safety_margin < 0:
            raise ValueError('invalid energy/charging settings')

    @property
    def bid_window(self):
        return 3 * self.max_message_delay + 4

    @property
    def pending_ttl(self):
        return 7 * self.max_message_delay + 12

    @property
    def lease_ttl(self):
        return 3 * self.max_message_delay + 8


@dataclass
class Task:
    id: str
    service: str
    node: str
    skill: str
    part: str
    duration: int
    benefit: float
    priority: int
    prerequisites: tuple[str, ...] = ()
    epoch: int = 1
    state: str = 'OPEN'
    progress: int = 0
    part_consumed: bool = False
    created_tick: int = 0
    completed_tick: int | None = None

    def description(self):
        return asdict(self)


@dataclass
class Assignment:
    task_id: str
    epoch: int
    team_id: str
    operator_id: str
    auction_id: str
    deadline: int
    state: str = 'PENDING'
    accepted: bool = False
    reservation_id: str | None = None


@dataclass
class Reservation:
    id: str
    task_id: str
    epoch: int
    team_id: str
    part: str
    quantity: int
    status: str = 'RESERVED'   # RESERVED / PICKED / CONSUMED / RELEASED / RETURNED


@dataclass
class TeamBody:
    id: str
    skills: tuple[str, ...]
    position: str = 'D'
    battery: int = 100
    enabled: bool = True
    transit_target: str | None = None
    transit_remaining: int = 0
    carried: dict[str, str] = field(default_factory=dict)  # reservation ID -> part
    last_result: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Message:
    id: str
    sender: str
    receiver: str
    kind: str
    sent_tick: int
    payload: dict[str, Any]


# ============================================================================
# 2. PUBLIC STATIC ROAD MAP | أقصر طريق على خريطة معلنة للجميع
# ============================================================================
class RoadMap:
    def __init__(self, edges):
        self.graph: dict[str, dict[str, int]] = {}
        for a, b, cost in edges:
            if not isinstance(cost, int) or isinstance(cost, bool) or cost <= 0:
                raise ValueError('road costs must be positive integer ticks')
            self.graph.setdefault(a, {})[b] = cost
            self.graph.setdefault(b, {})[a] = cost

    def route(self, start: str, end: str) -> tuple[int, list[str]]:
        if start not in self.graph or end not in self.graph:
            return math.inf, []
        queue = [(0, (start,), start)]
        best = {start: 0}
        while queue:
            cost, path, node = heapq.heappop(queue)
            if cost != best[node]:
                continue
            if node == end:
                return cost, list(path)
            for nxt, edge in sorted(self.graph[node].items()):
                new_cost = cost + edge
                if new_cost < best.get(nxt, math.inf):
                    best[nxt] = new_cost
                    heapq.heappush(queue, (new_cost, path + (nxt,), nxt))
        return math.inf, []


# ============================================================================
# 3. MESSAGE BUS | توصيل الرسائل، وليس اختيار الفريق الفائز
# ============================================================================
class MessageBus:
    def __init__(self, config: Config):
        self.config = config
        self.rng = random.Random(config.seed + 1009)
        self.queue: list[tuple[int, int, Message]] = []
        self.message_counter = 0
        self.queue_counter = 0
        self.sent = 0
        self.delivered = 0
        self.duplicates = 0
        self.log: list[dict] = []

    def send(self, tick, sender, receiver, kind, payload):
        self.message_counter += 1
        message = Message(f'msg-{self.message_counter:06d}', sender, receiver,
                          kind, tick, copy.deepcopy(payload))
        delay = self.rng.randint(1, self.config.max_message_delay)
        self._enqueue(tick + delay, message)
        self.sent += 1
        self.log.append({**asdict(message), 'deliver_tick': tick + delay})
        if self.rng.random() < self.config.duplicate_rate:
            self._enqueue(tick + delay + 1, message)
            self.duplicates += 1
        return message.id

    def _enqueue(self, tick, message):
        self.queue_counter += 1
        heapq.heappush(self.queue, (tick, self.queue_counter, message))

    def deliver(self, tick):
        ready = []
        while self.queue and self.queue[0][0] <= tick:
            _, _, msg = heapq.heappop(self.queue)
            ready.append(msg)
            self.delivered += 1
        return ready


# ============================================================================
# 4. AGENT BASE / CONTEXT | الوكيل لا يستقبل حالة العالم كاملة
# ============================================================================
class Agent:
    def __init__(self, agent_id):
        self.id = agent_id
        self.inbox: deque[Message] = deque()
        self.seen_messages: set[str] = set()
        self.reason = 'Not started'

    def receive(self, message):
        self.inbox.append(message)

    def messages(self):
        while self.inbox:
            message = self.inbox.popleft()
            if message.id in self.seen_messages:
                continue
            self.seen_messages.add(message.id)
            yield message

    def step(self, ctx: 'AgentContext'):
        raise NotImplementedError


class AgentContext:
    """Narrow API, copies for observations; no global snapshot given to an agent.
    This is architectural separation, not a Python security sandbox.
    """
    def __init__(self, simulation: 'Simulation', agent: Agent):
        self.__sim = simulation
        self.agent = agent

    @property
    def tick(self):
        return self.__sim.tick

    @property
    def config(self):
        return self.__sim.config

    def route(self, a, b):
        return self.__sim.roads.route(a, b)

    def send(self, receiver, kind, **payload):
        if receiver not in self.__sim.agents:
            raise ValueError('Unknown receiver: ' + receiver)
        return self.__sim.bus.send(self.tick, self.agent.id, receiver, kind, payload)

    def broadcast_teams(self, kind, **payload):
        for team in TEAM_IDS:
            self.send(team, kind, **payload)

    def record(self, kind, text, **data):
        self.agent.reason = text
        self.__sim.record(kind, self.agent.id, text, **data)

    def operator_view(self):
        if not isinstance(self.agent, UtilityOperator):
            raise PermissionError('Only service operators have operator observations')
        s = self.agent.service
        return {
            'tasks': [t.description() for t in self.__sim.tasks.values() if t.service == s],
            'service_available': self.__sim.service_state()[s],
            'assignments': [asdict(a) for a in self.__sim.assignments.values()
                            if a.operator_id == self.agent.id],
        }

    def team_view(self):
        if not isinstance(self.agent, RepairTeam):
            raise PermissionError('Only a repair team can observe its body')
        body = self.__sim.bodies[self.agent.id]
        own = self.__sim.assignment_for(self.agent.id)
        return {**asdict(body), 'assignment': asdict(own) if own else None}

    def depot_view(self):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot sees its resource ledger')
        return {'stock': dict(self.__sim.stock),
                'available': self.__sim.available_stock(),
                'charge_slots': dict(self.__sim.charge_authority)}

    def award(self, task_id, epoch, team_id, auction_id):
        if not isinstance(self.agent, UtilityOperator):
            raise PermissionError('Only operators choose awards')
        return self.__sim.create_award(self.agent.id, task_id, epoch, team_id, auction_id)

    def accept(self, task_id, epoch):
        return self.__sim.accept_award(self.agent.id, task_id, epoch)

    def commit(self, task_id, epoch, team_id, reservation_id):
        if not isinstance(self.agent, UtilityOperator):
            raise PermissionError('Only operators commit their awarded task')
        return self.__sim.commit_award(self.agent.id, task_id, epoch, team_id, reservation_id)

    def cancel(self, task_id, epoch, team_id, reason):
        return self.__sim.cancel_assignment(self.agent.id, task_id, epoch, team_id, reason)

    def renew(self, task_id, epoch, team_id):
        if not isinstance(self.agent, UtilityOperator):
            raise PermissionError('Only operators renew assignments')
        return self.__sim.renew_assignment(self.agent.id, task_id, epoch, team_id)

    def reserve(self, task_id, epoch, team_id):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot allocates parts')
        return self.__sim.reserve_part(task_id, epoch, team_id)

    def grant_charge(self, team_id):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot allocates charge slots')
        return self.__sim.grant_charge(team_id)

    def release_charge(self, team_id):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot releases charge slots')
        self.__sim.charge_authority.pop(team_id, None)

    def act(self, kind, **payload):
        if not isinstance(self.agent, RepairTeam):
            raise PermissionError('Physical actions belong to repair teams')
        if self.agent.id in self.__sim.actions:
            raise RuntimeError('Only one physical action per team per tick')
        self.__sim.actions[self.agent.id] = (kind, copy.deepcopy(payload))


# ============================================================================
# 5. UTILITY OPERATOR | ثلاثة وكلاء: كهرباء ومياه واتصالات
# ============================================================================
class UtilityOperator(Agent):
    def __init__(self, service):
        super().__init__(OPERATORS[service])
        self.service = service
        self.known_services: dict[str, bool] = {}
        self.last_service: bool | None = None
        self.auctions: dict[str, dict] = {}
        self.auction_serial = 0
        self.next_attempt: dict[str, int] = {}
        self.last_blocked: dict[str, str] = {}
        self.dispatch_policy = 'utility'

    def step(self, ctx):
        view = ctx.operator_view()
        tasks = {t['id']: t for t in view['tasks']}
        for msg in self.messages():
            p = msg.payload
            if msg.kind == 'SERVICE_STATUS':
                service = p.get('service')
                if service in SERVICES and msg.sender == OPERATORS[service]:
                    self.known_services[service] = bool(p['available'])
            elif msg.kind == 'BID':
                round_ = self.auctions.get(p.get('task_id'))
                if (round_ and msg.sender in TEAM_IDS
                    and p.get('epoch') == round_['epoch']
                    and p.get('auction_id') == round_['id']
                    and ctx.tick <= round_['close_tick']
                    and p.get('valid_until', -1) >= ctx.tick):
                    round_['bids'][msg.sender] = copy.deepcopy(p)
            elif msg.kind == 'COMMIT' and msg.sender in TEAM_IDS:
                ok = ctx.commit(p['task_id'], p['epoch'], msg.sender, p['reservation_id'])
                if ok:
                    ctx.send(msg.sender, 'START', task_id=p['task_id'], epoch=p['epoch'],
                             reservation_id=p['reservation_id'])
            elif msg.kind == 'REJECT' and msg.sender in TEAM_IDS:
                ctx.cancel(p['task_id'], p['epoch'], msg.sender, p['reason'])
            elif msg.kind == 'HEARTBEAT' and msg.sender in TEAM_IDS:
                ctx.renew(p['task_id'], p['epoch'], msg.sender)
            elif msg.kind == 'COMPLETED' and msg.sender in TEAM_IDS:
                ctx.record('REPORT_RECEIVED', f"Completion report for {p['task_id']}",
                           task_id=p['task_id'])

        available = view['service_available']
        self.known_services[self.service] = available
        if self.last_service is None or available != self.last_service:
            self.last_service = available
            ctx.record('SERVICE_STATUS', f'{self.service.upper()} is '
                       + ('AVAILABLE' if available else 'DOWN'), available=available)
            for service, operator in OPERATORS.items():
                if operator != self.id:
                    ctx.send(operator, 'SERVICE_STATUS', service=self.service, available=available)

        for task_id, round_ in list(self.auctions.items()):
            t = tasks[task_id]
            if t['state'] != 'OPEN' or t['epoch'] != round_['epoch']:
                del self.auctions[task_id]
                continue
            if ctx.tick <= round_['close_tick']:
                continue
            # Each operator selects the winner; the registry only checks conflicts.
            bids = round_['bids'].items()
            if self.dispatch_policy == 'utility':
                bids = sorted(bids, key=lambda item: (-item[1]['utility'],
                                                      item[1]['estimated_ticks'], item[0]))
            selected = False
            for team_id, bid in bids:
                if bid['valid_until'] < ctx.tick:
                    continue
                if ctx.award(task_id, t['epoch'], team_id, round_['id']):
                    ctx.send(team_id, 'AWARD', task_id=task_id, epoch=t['epoch'],
                             task=t, auction_id=round_['id'])
                    ctx.record('AWARD_SELECTED',
                               f'{task_id} -> {team_id}; utility={bid["utility"]:.3f}',
                               task_id=task_id, team_id=team_id, bid=bid)
                    selected = True
                    break
            if not selected:
                self.next_attempt[task_id] = ctx.tick + 3
            del self.auctions[task_id]

        for t in sorted(tasks.values(), key=lambda x: (-x['priority'], x['id'])):
            if t['state'] != 'OPEN' or t['id'] in self.auctions:
                continue
            if ctx.tick < self.next_attempt.get(t['id'], 0):
                continue
            missing = [s for s in t['prerequisites'] if not self.known_services.get(s, False)]
            if missing:
                why = 'Waiting for dependency: ' + ', '.join(missing)
                if self.last_blocked.get(t['id']) != why:
                    self.last_blocked[t['id']] = why
                    ctx.record('DEPENDENCY_WAIT', t['id'] + ': ' + why, task_id=t['id'])
                continue
            self.last_blocked.pop(t['id'], None)
            self.auction_serial += 1
            auction_id = f'{self.id}-auction-{self.auction_serial}'
            close_tick = ctx.tick + ctx.config.bid_window
            self.auctions[t['id']] = {'id': auction_id, 'epoch': t['epoch'],
                                     'close_tick': close_tick, 'bids': {}}
            ctx.broadcast_teams('ANNOUNCEMENT', task=t, task_id=t['id'], epoch=t['epoch'],
                                auction_id=auction_id, close_tick=close_tick)
            ctx.record('TASK_ANNOUNCED', f'{t["id"]}, epoch={t["epoch"]}, skill={t["skill"]}',
                       task_id=t['id'], epoch=t['epoch'])


# ============================================================================
# 6. REPAIR TEAM | أربعة وكلاء يختارون ويرفضون ويتحركون
# ============================================================================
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
        body = ctx.team_view()
        if not body['enabled']:
            if not self.last_failure:
                ctx.record('TEAM_OFFLINE', 'Simulated team failure; no heartbeat or actions')
            self.last_failure = True
            return
        if self.last_failure:
            ctx.record('TEAM_ONLINE', 'Team returned; old authorization must be checked')
            self.last_failure = False
        own = body['assignment']
        for msg in self.messages():
            p = msg.payload
            if msg.kind == 'ANNOUNCEMENT' and msg.sender in OPERATORS.values():
                if msg.sender == OPERATORS.get(p['task']['service']):
                    old = self.catalog.get(p['task_id'])
                    if old is None or p['epoch'] >= old['epoch']:
                        self.catalog[p['task_id']] = copy.deepcopy(p)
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
                    if p['task']['skill'] in self.skills:
                        need_charge = need_charge or reason.startswith('Energy insufficient')
                        ctx.record('BID_REFUSED', f'{p["task_id"]}: {reason}', task_id=p['task_id'])
                else:
                    candidates.append((estimate['utility'], p['task_id'], p, estimate))
            if need_charge and body['battery'] < ctx.config.energy_capacity:
                if not self.move_towards(ctx, body, 'D'):
                    return
                self.mode = 'WAITING_CHARGE'
                self.charge_requested = True
                ctx.send('depot', 'CHARGE_REQUEST')
                ctx.record('CHARGE_REQUESTED', f'Battery={body["battery"]}; requesting charge')
                return
            if candidates:
                _, _, p, estimate = sorted(candidates, key=lambda x: (-x[0], x[1]))[0]
                self.responded.add(p['auction_id'])
                valid_until = p['close_tick'] + 2 * ctx.config.max_message_delay + 2
                ctx.send(OPERATORS[p['task']['service']], 'BID', task_id=p['task_id'],
                         epoch=p['epoch'], auction_id=p['auction_id'], valid_until=valid_until, **estimate)
                ctx.record('BID_SENT', f'{p["task_id"]}: U={estimate["utility"]:.3f}, '
                           f'energy={estimate["total_energy"]}', task_id=p['task_id'], estimate=estimate)


# ============================================================================
# 7. DEPOT AGENT | مخزون ذري، وشحن بترتيب الوصول FCFS
# ============================================================================
class DepotAgent(Agent):
    def __init__(self):
        super().__init__('depot')
        self.charge_queue: deque[str] = deque()

    def step(self, ctx):
        for msg in self.messages():
            if msg.sender not in TEAM_IDS:
                continue
            p = msg.payload
            if msg.kind == 'RESOURCE_REQUEST':
                token, reason = ctx.reserve(p['task_id'], p['epoch'], msg.sender)
                if token:
                    ctx.send(msg.sender, 'RESOURCE_GRANTED', task_id=p['task_id'], epoch=p['epoch'],
                             reservation_id=token)
                    ctx.record('RESOURCE_RESERVED', f'{p["task_id"]} reserved for {msg.sender}',
                               task_id=p['task_id'], reservation_id=token)
                else:
                    ctx.send(msg.sender, 'RESOURCE_DENIED', task_id=p['task_id'], epoch=p['epoch'],
                             reason=reason)
                    ctx.record('RESOURCE_DENIED', f'{p["task_id"]}: {reason}', task_id=p['task_id'])
            elif msg.kind == 'CHARGE_REQUEST':
                if msg.sender not in self.charge_queue and msg.sender not in ctx.depot_view()['charge_slots']:
                    self.charge_queue.append(msg.sender)
            elif msg.kind == 'CHARGE_RELEASE':
                ctx.release_charge(msg.sender)
        # FIFO policy belongs here, not in the environment.
        while self.charge_queue:
            if len(ctx.depot_view()['charge_slots']) >= ctx.config.charge_slots:
                break
            team_id = self.charge_queue.popleft()
            if ctx.grant_charge(team_id):
                ctx.send(team_id, 'CHARGE_GRANTED')
                ctx.record('CHARGE_ALLOCATED', f'FCFS slot -> {team_id}')


# ============================================================================
# 8. SIMULATION | قوانين العالم، صحة التفويض، الموارد والمقاييس
# ============================================================================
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
        self.quiet = quiet
        self.verbose = verbose
        self.step_delay = step_delay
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

    def record(self, kind, actor, text, **data):
        event = {'sequence': len(self.events) + 1, 'tick': self.tick,
                 'kind': kind, 'actor': actor, 'text': text, 'data': copy.deepcopy(data)}
        self.events.append(event)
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
            or self.assignment_for(team_id) is not None):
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
        del self.assignments[task_id]
        t = self.tasks[task_id]
        t.epoch += 1
        t.state = 'OPEN'
        self.metrics['reassignments'] += 1
        self.record('TASK_REOPENED', requester, f'{task_id}: {reason}; new epoch={t.epoch}',
                    task_id=task_id, epoch=t.epoch, previous_team=team_id)
        return True

    def grant_charge(self, team_id):
        body = self.bodies.get(team_id)
        if (not body or not body.enabled or body.position != 'D' or body.transit_target
            or self.assignment_for(team_id) or team_id in self.charge_authority
            or len(self.charge_authority) >= self.config.charge_slots):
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
            t.progress += 1
            body.battery -= self.config.repair_energy
            self.metrics['energy_used'] += self.config.repair_energy
            completed = t.progress == t.duration
            body.last_result = {'kind': kind, 'ok': True, 'completed': completed,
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


# ============================================================================
# 9. SCENARIOS AND CONSOLE OUTPUT | تشغيل جاهز ونتائج فعلية
# ============================================================================
def build_simulation(scenario='demo', config=None, **options):
    roads = RoadMap([('D', 'A', 2), ('A', 'B', 2), ('A', 'P1', 2), ('B', 'P2', 2),
                     ('B', 'W1', 3), ('A', 'W2', 3), ('B', 'C1', 2), ('A', 'C2', 3)])
    # Dependencies gate actual repairs in this first implementation; see module limits.
    tasks = [Task('P-01', 'power', 'P1', 'electrical', 'electrical', 6, 240, 10),
             Task('P-02', 'power', 'P2', 'electrical', 'electrical', 5, 240, 9),
             Task('W-01', 'water', 'W1', 'mechanical', 'mechanical', 6, 80, 8, ('power',)),
             Task('W-02', 'water', 'W2', 'mechanical', 'mechanical', 4, 80, 7, ('power',)),
             Task('C-01', 'telecom', 'C1', 'telecom', 'telecom', 5, 60, 7, ('power',)),
             Task('C-02', 'telecom', 'C2', 'telecom', 'telecom', 4, 60, 6, ('power',))]
    if scenario == 'dependency':
        tasks = tasks[:1]  # healthy water/telecom: down only because power is down
    if scenario == 'shortage':
        options['initial_stock'] = {'electrical': 3, 'mechanical': 0, 'telecom': 3}
    if scenario == 'charging':
        options['low_batteries'] = True
    if scenario not in ('demo', 'recovery', 'charging', 'shortage', 'dependency'):
        raise ValueError('Unknown scenario')
    return Simulation(tasks, roads, config, scenario=scenario, **options)


def print_header(sim):
    print('\nREPAIR - PART 1 - EIGHT AGENTS | Python standard library only')
    print(f'Version: {VERSION} | Scenario: {sim.scenario} | Seed: {sim.config.seed}')
    print('AGENTS: 8 = 3 service operators + 4 repair teams + 1 depot/charging agent')
    print('TEAM SKILLS: team_1 electrical | team_2 electrical+telecom | '
          'team_3 mechanical | team_4 mechanical+telecom')
    print('Stages: ANNOUNCEMENT -> BID -> AWARD -> RESERVE -> COMMIT -> PICKUP -> REPAIR')
    print('Physical actions are checked against task epoch, lease, energy and resources.\n')


def print_summary(sim):
    r = sim.summary()
    print('\n' + '=' * 72)
    print('RUN SUMMARY')
    print(f'AGENTS: {r["agent_count"]} | TICKS: {r["ticks"]}')
    print(f'TASKS COMPLETED: {r["tasks_completed"]}/{r["tasks_total"]}')
    print(f'SERVICES RESTORED: {r["services_restored"]}/3')
    for service, available in r['services'].items():
        print(f'  {service.upper():<9}: {"AVAILABLE" if available else "DOWN"}')
    print(f'SERVICE-LOSS AREA: {r["service_loss_area"]} demand-units * ticks')
    print(f'ENERGY USED: {r["energy_used"]} simulated units')
    print(f'MESSAGES SENT: {r["messages_sent"]} | REASSIGNMENTS: {r["reassignments"]}')
    print(f'INVARIANT VIOLATIONS: {r["invariant_violations"]} '
          f'({r["invariant_checks"]} live checks)')
    print(f'CONSUMED PARTS: {r["consumed_parts"]}')
    print(f'STOCK AT DEPOT: {r["stock_at_depot"]}')
    if sim.scenario == 'recovery':
        print(f'RECOVERY TIME: {r["recovery_time_ticks"]} ticks (failure to first new progress)')
    if sim.all_complete():
        print('ALL TASKS COMPLETED')
        print('TEAMS RETURNED TO DEPOT' if r['all_teams_settled'] else 'TASKS DONE; TEAMS STILL RETURNING')
    else:
        print('RUN INCOMPLETE - unfinished tasks: ' + ', '.join(r['incomplete_tasks']))
        if sim.scenario == 'shortage':
            print('Expected shortage demonstration: mechanical spare stock is zero.')
    print('=' * 72)


# ============================================================================
# 10. SELF-TESTS AND CLI | اختبارات صحة ومناقشة داخل نفس الملف
# ============================================================================
class RepairTests(unittest.TestCase):
    def fresh(self, scenario='demo', **config):
        return build_simulation(scenario, Config(**config), quiet=True)

    def active(self, sim, tid='P-01', team='team_1'):
        op = OPERATORS[sim.tasks[tid].service]
        self.assertTrue(sim.create_award(op, tid, sim.tasks[tid].epoch, team, 'test-auction'))
        epoch = sim.tasks[tid].epoch
        self.assertTrue(sim.accept_award(team, tid, epoch))
        rid, _ = sim.reserve_part(tid, epoch, team)
        self.assertIsNotNone(rid)
        self.assertTrue(sim.commit_award(op, tid, epoch, team, rid))
        return epoch, rid

    def test_01_eight_distinct_agents(self):
        sim = self.fresh()
        self.assertEqual(len(sim.agents), 8)
        self.assertEqual(sum(isinstance(a, UtilityOperator) for a in sim.agents.values()), 3)
        self.assertEqual(sum(isinstance(a, RepairTeam) for a in sim.agents.values()), 4)
        self.assertEqual(sum(isinstance(a, DepotAgent) for a in sim.agents.values()), 1)

    def test_02_demo_completes_and_returns(self):
        sim = self.fresh(); r = sim.run()
        self.assertEqual((r['tasks_completed'], r['services_restored']), (6, 3))
        self.assertTrue(r['all_teams_settled'])
        self.assertEqual(r['invariant_violations'], 0)
        self.assertEqual(r['consumed_parts'], {'electrical': 2, 'mechanical': 2, 'telecom': 2})

    def test_03_failure_recovers_partial_progress(self):
        sim = self.fresh('recovery'); r = sim.run()
        self.assertTrue(sim.failed_once)
        self.assertEqual(r['tasks_completed'], 6)
        self.assertIsNotNone(r['recovery_time_ticks'])
        self.assertGreater(r['reassignments'], 0)
        self.assertEqual(r['consumed_parts']['electrical'], 2)
        self.assertTrue(any(e['kind'] == 'RECOVERY_PROGRESS' for e in sim.events))
        self.assertTrue(any(e['kind'] == 'LOCAL_ABORT' for e in sim.events))

    def test_04_low_batteries_request_and_receive_charge(self):
        sim = self.fresh('charging'); r = sim.run()
        self.assertEqual(r['tasks_completed'], 6)
        starters = {e['actor'] for e in sim.events if e['kind'] == 'CHARGE_STARTED'}
        self.assertEqual(starters, set(TEAM_IDS))

    def test_05_shortage_never_fabricates_parts_or_success(self):
        sim = self.fresh('shortage', max_ticks=160); r = sim.run()
        self.assertEqual(r['tasks_completed'], 4)
        self.assertFalse(r['services']['water'])
        self.assertEqual(r['consumed_parts'].get('mechanical', 0), 0)
        self.assertEqual(r['stock_at_depot']['mechanical'], 0)

    def test_06_dependency_outage_does_not_create_fake_water_tasks(self):
        sim = self.fresh('dependency')
        self.assertFalse(sim.service_state()['water'])
        self.assertEqual(len(sim.tasks), 1)
        self.assertTrue(sim.run()['services']['water'])
        self.assertEqual(len(sim.tasks), 1)

    def test_07_only_one_reservation_for_last_part(self):
        sim = self.fresh(); sim.stock['electrical'] = sim.initial_stock['electrical'] = 1
        self.assertTrue(sim.create_award('power_op', 'P-01', 1, 'team_1', 'a'))
        self.assertTrue(sim.create_award('power_op', 'P-02', 1, 'team_2', 'b'))
        sim.accept_award('team_1', 'P-01', 1); sim.accept_award('team_2', 'P-02', 1)
        first, _ = sim.reserve_part('P-01', 1, 'team_1')
        second, _ = sim.reserve_part('P-02', 1, 'team_2')
        self.assertIsNotNone(first); self.assertIsNone(second)
        sim.check_invariants()

    def test_08_team_cannot_hold_two_awards(self):
        sim = self.fresh()
        self.assertTrue(sim.create_award('power_op', 'P-01', 1, 'team_1', 'a'))
        self.assertFalse(sim.create_award('power_op', 'P-02', 1, 'team_1', 'b'))

    def test_09_stale_epoch_cannot_repair_after_reassignment(self):
        sim = self.fresh(); epoch, rid = self.active(sim)
        sim.apply_action('team_1', 'PICKUP', {'task_id': 'P-01', 'epoch': epoch, 'reservation_id': rid})
        sim.bodies['team_1'].position = 'P1'
        sim.apply_action('team_1', 'REPAIR', {'task_id': 'P-01', 'epoch': epoch})
        before = sim.tasks['P-01'].progress
        sim.cancel_assignment('clock', 'P-01', epoch, 'team_1', 'test timeout')
        self.active(sim, 'P-01', 'team_2')
        sim.apply_action('team_1', 'REPAIR', {'task_id': 'P-01', 'epoch': epoch})
        self.assertEqual(sim.tasks['P-01'].progress, before)
        self.assertEqual(sim.metrics['stale_actions_rejected'], 1)
        sim.check_invariants()

    def test_10_no_repair_before_commit(self):
        sim = self.fresh(); sim.create_award('power_op', 'P-01', 1, 'team_1', 'a')
        sim.bodies['team_1'].position = 'P1'
        sim.apply_action('team_1', 'REPAIR', {'task_id': 'P-01', 'epoch': 1})
        self.assertEqual(sim.tasks['P-01'].progress, 0)

    def test_11_no_pickup_away_from_depot(self):
        sim = self.fresh(); epoch, rid = self.active(sim)
        sim.bodies['team_1'].position = 'A'
        sim.apply_action('team_1', 'PICKUP', {'task_id': 'P-01', 'epoch': epoch, 'reservation_id': rid})
        self.assertFalse(sim.bodies['team_1'].carried)
        self.assertEqual(sim.stock['electrical'], 3)

    def test_12_unpicked_reservation_releases_once(self):
        sim = self.fresh(); epoch, rid = self.active(sim)
        sim.cancel_assignment('clock', 'P-01', epoch, 'team_1', 'timeout')
        sim.cancel_assignment('clock', 'P-01', epoch, 'team_1', 'duplicate')
        self.assertEqual(sim.available_stock()['electrical'], 3)
        self.assertEqual(sim.stock['electrical'], 3)
        self.assertEqual(sim.reservations[rid].status, 'RELEASED')

    def test_13_carried_part_not_magically_restored_on_failure(self):
        sim = self.fresh(); epoch, rid = self.active(sim)
        sim.apply_action('team_1', 'PICKUP', {'task_id': 'P-01', 'epoch': epoch, 'reservation_id': rid})
        sim.fail_team('team_1')
        sim.cancel_assignment('clock', 'P-01', epoch, 'team_1', 'timeout')
        self.assertEqual(sim.stock['electrical'], 2)
        self.assertEqual(sim.bodies['team_1'].carried[rid], 'electrical')
        sim.check_invariants()

    def test_14_repair_checks_dependencies(self):
        sim = self.fresh(); epoch, rid = self.active(sim, 'W-01', 'team_3')
        sim.apply_action('team_3', 'PICKUP', {'task_id': 'W-01', 'epoch': epoch, 'reservation_id': rid})
        sim.bodies['team_3'].position = 'W1'
        sim.apply_action('team_3', 'REPAIR', {'task_id': 'W-01', 'epoch': epoch})
        self.assertEqual(sim.tasks['W-01'].progress, 0)
        self.assertIn('Dependency', sim.bodies['team_3'].last_result['reason'])

    def test_15_negative_stock_input_rejected(self):
        with self.assertRaises(ValueError):
            build_simulation(initial_stock={'electrical': -1, 'mechanical': 1, 'telecom': 1})

    def test_16_public_dijkstra_and_invalid_road(self):
        roads = RoadMap([('A', 'B', 4), ('A', 'C', 1), ('C', 'B', 1)])
        self.assertEqual(roads.route('A', 'B'), (2, ['A', 'C', 'B']))
        self.assertEqual(roads.route('A', 'missing')[1], [])
        with self.assertRaises(ValueError):
            RoadMap([('A', 'B', -1)])

    def test_17_observations_are_scoped_and_copied(self):
        sim = self.fresh()
        ctx = AgentContext(sim, sim.agents['water_op'])
        view = ctx.operator_view()
        self.assertTrue(all(t['service'] == 'water' for t in view['tasks']))
        view['tasks'][0]['progress'] = 999
        self.assertEqual(sim.tasks['W-01'].progress, 0)
        with self.assertRaises(PermissionError):
            AgentContext(sim, sim.agents['team_1']).operator_view()
        with self.assertRaises(PermissionError):
            AgentContext(sim, sim.agents['power_op']).team_view()

    def test_18_same_seed_same_events_and_result(self):
        a = self.fresh(max_message_delay=3, duplicate_rate=.4)
        b = self.fresh(max_message_delay=3, duplicate_rate=.4)
        self.assertEqual(a.run(), b.run())
        self.assertEqual(a.events, b.events)
        self.assertEqual(a.bus.log, b.bus.log)

    def test_19_duplicate_and_delayed_messages_preserve_resources(self):
        for scenario in ('demo', 'recovery', 'charging'):
            for seed in (1, 7, 23):
                with self.subTest(scenario=scenario, seed=seed):
                    sim = self.fresh(scenario, seed=seed, max_message_delay=3, duplicate_rate=1,
                                     max_ticks=400)
                    r = sim.run()
                    self.assertEqual(r['tasks_completed'], 6)
                    self.assertEqual(r['invariant_violations'], 0)
                    self.assertEqual(sum(r['consumed_parts'].values()), 6)

    def test_20_lease_expires_and_invalidates_heartbeat(self):
        sim = self.fresh(); epoch, _ = self.active(sim)
        sim.tick = sim.assignments['P-01'].deadline
        self.assertFalse(sim.authorized('team_1', 'P-01', epoch))
        self.assertFalse(sim.renew_assignment('power_op', 'P-01', epoch, 'team_1'))
        sim.step()
        self.assertGreater(sim.tasks['P-01'].epoch, epoch)

    def test_21_charging_slots_do_not_exceed_capacity(self):
        sim = self.fresh()
        self.assertTrue(sim.grant_charge('team_1'))
        self.assertTrue(sim.grant_charge('team_2'))
        self.assertFalse(sim.grant_charge('team_3'))
        sim.check_invariants()

    def test_22_wrong_operator_cannot_award(self):
        sim = self.fresh()
        self.assertFalse(sim.create_award('water_op', 'P-01', 1, 'team_1', 'a'))

    def test_23_service_loss_example(self):
        sim = self.fresh('dependency')
        # All three services depend on the only failed power asset: 240 demand per tick.
        sim.step()
        self.assertEqual(sim.metrics['service_loss_area'], 240)

    def test_24_skill_and_energy_feasibility(self):
        sim = self.fresh()
        agent = sim.agents['team_3']; ctx = AgentContext(sim, agent)
        bid, reason = agent.estimate(ctx, ctx.team_view(), sim.tasks['P-01'].description())
        self.assertIsNone(bid); self.assertEqual(reason, 'Skill mismatch')
        sim.bodies['team_3'].battery = 3
        bid, reason = agent.estimate(ctx, ctx.team_view(), sim.tasks['W-01'].description())
        self.assertIsNone(bid); self.assertTrue(reason.startswith('Energy insufficient'))


    def test_25_cancel_midway_can_finish_edge_and_return(self):
        sim = self.fresh(); epoch, _ = self.active(sim)
        sim.apply_action('team_1', 'MOVE', {'next_node': 'A', 'task_id': 'P-01', 'epoch': epoch})
        self.assertEqual(sim.bodies['team_1'].transit_target, 'A')
        sim.cancel_assignment('clock', 'P-01', epoch, 'team_1', 'timeout during travel')
        # At an edge midpoint, finish that edge before following a return route.
        sim.apply_action('team_1', 'MOVE', {'next_node': 'A', 'task_id': None})
        self.assertEqual(sim.bodies['team_1'].position, 'A')
        self.assertIsNone(sim.bodies['team_1'].transit_target)
        sim.apply_action('team_1', 'MOVE', {'next_node': 'D', 'task_id': None})
        sim.apply_action('team_1', 'MOVE', {'next_node': 'D', 'task_id': None})
        self.assertEqual(sim.bodies['team_1'].position, 'D')
        sim.check_invariants()


def main(argv=None):
    parser = argparse.ArgumentParser(description='REPAIR Part 1: 8 agents in a single dependency-free file',
        epilog='Start with --self-test, then demo, recovery and charging. Shortage intentionally stays incomplete.')
    parser.add_argument('--scenario', choices=('demo', 'recovery', 'charging', 'shortage', 'dependency'), default='demo')
    parser.add_argument('--self-test', action='store_true', help='Run built-in correctness and integration tests')
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--max-ticks', type=int, default=240)
    parser.add_argument('--network-delay', type=int, default=1, help='Maximum reliable message delay: 1..5 ticks')
    parser.add_argument('--duplicate-rate', type=float, default=0, help='Duplicate probability 0..1; no message loss')
    parser.add_argument('--delay', type=float, default=0, help='Real-time pause per tick, 0..1 seconds; does not change simulation')
    parser.add_argument('--verbose', action='store_true', help='Also print bids and local feasibility explanations')
    parser.add_argument('--quiet', action='store_true', help='Print summary only')
    parser.add_argument('--export', type=Path, help='Write actual run state, decisions and logs as UTF-8 JSON')
    args = parser.parse_args(argv)
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RepairTests))
        if result.wasSuccessful():
            print(f'\nSELF-TESTS PASSED ({result.testsRun} tests)')
            return 0
        print('\nSELF-TESTS FAILED - see failures above')
        return 1
    if not 0 <= args.delay <= 1:
        parser.error('--delay must be between 0 and 1 seconds')
    try:
        config = Config(max_ticks=args.max_ticks, seed=args.seed,
                        max_message_delay=args.network_delay, duplicate_rate=args.duplicate_rate)
    except ValueError as exc:
        parser.error(str(exc))
    sim = build_simulation(args.scenario, config, quiet=args.quiet, verbose=args.verbose, step_delay=args.delay)
    if not args.quiet:
        print_header(sim)
    sim.run()
    print_summary(sim)
    if args.export:
        args.export.parent.mkdir(parents=True, exist_ok=True)
        with args.export.open('w', encoding='utf-8') as file:
            json.dump(sim.snapshot(), file, ensure_ascii=False, indent=2)
        print('JSON exported to: ' + str(args.export.resolve()))
    return 0 if sim.all_complete() else 2


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\nStopped by user (Ctrl+C).')
        raise SystemExit(130)
