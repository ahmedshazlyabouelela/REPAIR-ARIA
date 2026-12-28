"""Console execution and JSON export for REPAIR."""
from __future__ import annotations

import argparse
import json
import unittest
from pathlib import Path

from .models import VERSION, Config
from .scenarios import build_simulation
from .test_engine import RepairTests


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


def main(argv=None):
    parser = argparse.ArgumentParser(description='REPAIR Part 1: 8 agents in a dependency-free simulation',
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
