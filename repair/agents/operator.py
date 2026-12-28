"""Auctions, assignments, and service status for each utility operator."""
from __future__ import annotations

import copy

from ..models import OPERATORS, SERVICES, TEAM_IDS
from .base import Agent
from .thermal import ThermalSafetyPolicy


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

    def configure_thermal(self,port,threshold):
        if self.service!='power': raise ValueError('Thermal isolation belongs to the power operator')
        self.thermal_supervisor=ThermalSafetyPolicy(port,threshold)
        return self.thermal_supervisor

    def perceive_temperature(self,temperature,source):
        return self.thermal_supervisor.observe(temperature,source)

    def request_reconnection(self,*,sensor_fresh=False):
        return self.thermal_supervisor.reset(sensor_fresh=sensor_fresh)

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
                elif msg.sender in TEAM_IDS:
                    ctx.send(msg.sender, 'REJECT_PROPOSAL', task_id=p.get('task_id'),
                             epoch=p.get('epoch'), auction_id=p.get('auction_id'),
                             reason='LATE_OR_CLOSED')
                    ctx.record('BID_LATE', 'Bid reached a closed or expired round',
                               conversation_id=msg.conversation_id, team=msg.sender)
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
            for bidder in round_['bids']:
                if not selected or bidder != team_id:
                    ctx.send(bidder,'REJECT_PROPOSAL',task_id=task_id,epoch=t['epoch'],
                             auction_id=round_['id'],reason='NOT_SELECTED')
            if not selected:
                ctx.record('ROUND_CLOSED', 'No eligible award before deadline',
                           task_id=task_id, conversation_id=round_['id'])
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
