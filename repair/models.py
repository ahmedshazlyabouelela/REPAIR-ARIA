"""Simulation configuration and data contracts."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


VERSION = '2.0.0'
SERVICES = ('power', 'water', 'telecom')
TEAM_IDS = ('team_1', 'team_2', 'team_3', 'team_4')
OPERATORS = {s: s + '_op' for s in SERVICES}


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
    performative: str = 'INFORM'
    conversation_id: str = ''
    protocol: str = ''
    ontology: str = 'repair-infrastructure/1'
    reply_by: int | None = None
