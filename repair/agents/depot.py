"""Spare-part requests and charging-market clearing."""
from __future__ import annotations

from collections import deque

from ..models import TEAM_IDS
from ..market import clear_bids
from .base import Agent


class DepotAgent(Agent):
    def __init__(self):
        super().__init__('depot')
        self.charge_queue: deque[str] = deque()
        self.offers={}
        self.charge_policy='fifo'
        self.priorities={}
        self.rounds=[]
        self.waits={team:[] for team in TEAM_IDS}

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
                    self.offers[msg.sender] = {
                        'team': msg.sender, 'bid': p.get('bid', 0), 'arrived': ctx.tick,
                        'priority': self.priorities.get(msg.sender, p.get('priority', 0)),
                        'request_id': msg.id,
                    }
            elif msg.kind == 'CHARGE_RELEASE':
                ctx.release_charge(msg.sender)
        if not self.charge_queue:
            return
        for team in list(self.charge_queue):
            if not ctx.at_charger(team):
                self.charge_queue.remove(team)
                self.offers.pop(team,None)
        free=ctx.config.charge_slots-len(ctx.depot_view()['charge_slots'])
        eligible=[self.offers[t] for t in self.charge_queue if ctx.can_charge(t)]
        if free<=0 or not eligible:
            return
        public_offers = [{k:v for k,v in entry.items() if k!='request_id'} for entry in eligible]
        result = clear_bids(public_offers, free, self.charge_policy)
        result['request_ids'] = {entry['team']:entry['request_id'] for entry in eligible}
        result['tick']=ctx.tick
        self.rounds.append(result)
        for row in result['rows']:
            if not row['won']:
                continue
            team=row['team']
            if not ctx.grant_charge(team):
                raise RuntimeError('Eligibility changed during a single depot allocation')
            wait=ctx.tick-row['arrived']
            self.waits[team].append(int(wait))
            self.charge_queue.remove(team)
            del self.offers[team]
            ctx.send(team,'CHARGE_GRANTED',payment=row['payment'])
            ctx.record('CHARGE_ALLOCATED',f'{self.charge_policy.upper()} slot -> {team}',
                       team_id=team,wait_ticks=int(wait),policy=self.charge_policy,
                       payment=row['payment'],round=len(self.rounds))
