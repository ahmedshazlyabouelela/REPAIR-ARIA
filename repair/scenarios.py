"""Road graph, task definitions, and scenario presets."""
from __future__ import annotations

from .models import Task
from .roads import RoadMap
from .simulation import Simulation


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
