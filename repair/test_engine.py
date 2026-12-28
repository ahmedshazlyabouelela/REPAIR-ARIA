"""Correctness and integration tests for the simulation."""
from __future__ import annotations

import unittest

from .agents.context import AgentContext
from .agents.depot import DepotAgent
from .agents.operator import UtilityOperator
from .agents.team import RepairTeam
from .models import OPERATORS, TEAM_IDS, Config
from .roads import RoadMap
from .scenarios import build_simulation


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
