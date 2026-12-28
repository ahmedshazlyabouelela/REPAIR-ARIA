#!/usr/bin/env python3
"""CLI entry point and compatibility imports for the REPAIR dashboard."""

from repair.agents.base import Agent
from repair.agents.context import AgentContext
from repair.agents.depot import DepotAgent
from repair.agents.operator import UtilityOperator
from repair.agents.team import RepairTeam
from repair.cli import main, print_header, print_summary
from repair.messaging import MessageBus
from repair.models import (
    OPERATORS, SERVICES, TEAM_IDS, VERSION, Assignment, Config, Message,
    Reservation, Task, TeamBody,
)
from repair.roads import RoadMap
from repair.scenarios import build_simulation
from repair.simulation import Simulation
from repair.test_engine import RepairTests

__all__ = [
    'OPERATORS', 'SERVICES', 'TEAM_IDS', 'VERSION', 'Agent', 'AgentContext',
    'Assignment', 'Config', 'DepotAgent', 'Message', 'MessageBus', 'RepairTeam',
    'RepairTests', 'Reservation', 'RoadMap', 'Simulation', 'Task', 'TeamBody',
    'UtilityOperator', 'build_simulation', 'main', 'print_header', 'print_summary',
]


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\nStopped by user (Ctrl+C).')
        raise SystemExit(130)
