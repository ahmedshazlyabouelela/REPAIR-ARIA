"""Scoped observations and authorized agent operations."""
from __future__ import annotations

import copy
from dataclasses import asdict
from typing import TYPE_CHECKING

from ..models import TEAM_IDS
from .base import Agent
from .depot import DepotAgent
from .operator import UtilityOperator
from .team import RepairTeam

if TYPE_CHECKING:
    from ..simulation import Simulation


class AgentContext:
    """Narrow API, copies for observations; no global snapshot given to an agent.
    This is architectural separation, not a Python security sandbox.
    """
    def __init__(self, simulation: 'Simulation', agent: Agent):
        self.__sim = simulation
        self.agent = agent
        self.notes=[]
        self.outbound=[]
        self.physical=None

    @property
    def tracing(self):
        return self.__sim.capture_decisions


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
        if self.tracing and isinstance(self.agent, RepairTeam):
            self.outbound.append({'kind':kind,'to':receiver,'task':payload.get('task_id'),
                                  **{k:payload[k] for k in ('reason','utility','estimated_ticks','total_energy','bid')
                                     if k in payload}})
        return self.__sim.bus.send(self.tick, self.agent.id, receiver, kind, payload)

    def broadcast_teams(self, kind, **payload):
        for team in TEAM_IDS:
            self.send(team, kind, **payload)

    def record(self, kind, text, **data):
        if self.tracing: self.notes.append((kind,text))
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
        return {**asdict(body), 'assignment': asdict(own) if own else None,
                'has_slot':self.agent.id in self.__sim.charge_authority}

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

    def at_charger(self, team_id):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot senses its charging bays')
        body=self.__sim.bodies[team_id]
        return body.enabled and body.position=='D' and body.transit_target is None

    def can_charge(self, team_id):
        if not isinstance(self.agent, DepotAgent):
            raise PermissionError('Only the depot checks charger eligibility')
        return self.__sim.eligible_charge(team_id)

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
        self.physical=(kind,dict(payload))
        self.__sim.actions[self.agent.id] = (kind, copy.deepcopy(payload))
