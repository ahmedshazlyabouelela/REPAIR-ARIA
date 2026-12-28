"""Integration and model-property tests for the final release. Python standard library."""
import copy
import itertools
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from course_lab import dominant, evaluate, market_lab, validate_batch
from dashboard_server import SimulationController, create_recording, start_dashboard, stop_dashboard
from experiments import ExperimentSimulation, parse_experiment
from repair import TEAM_IDS
from repair.market import allocate
from verify_platform import MockSerial, wait_for


ROOT=Path(__file__).resolve().parents[1]


def preset(name):
    return json.loads((ROOT/'dist'/'data'/(name+'.json')).read_text(encoding='utf-8'))


class ChargingMarketTests(unittest.TestCase):
    def test_truthful_welfare_and_externality_for_each_slot_count(self):
        entries=[dict(team=t,value=v,bid=v) for t,v in zip(TEAM_IDS,(10,7,5,1))]
        for slots in range(5):
            result=allocate(entries,slots,'vcg')
            ideal=max(sum(e['value'] for e in combo) for combo in itertools.combinations(entries,slots))
            self.assertEqual(ideal,result['welfare'])
            for row in result['rows']:
                others=[e['value'] for e in entries if e['team']!=row['team']]
                other_chosen=sum(t['value'] for t in result['rows'] if t['won'] and t['team']!=row['team'])
                self.assertEqual(row['payment'],sum(sorted(others,reverse=True)[:slots])-other_chosen)

    def test_misreports_do_not_improve_single_round_utility(self):
        for own in (0,2,5,9,18):
            for slots in (1,2,3):
                for adversary in (0,4,12):
                    entries=[dict(team=t,value=v,bid=v) for t,v in zip(TEAM_IDS,(own,adversary,5,8))]
                    def utility(bid):
                        entries[0]['bid']=bid
                        return next(r['utility'] for r in allocate(entries,slots,'vcg')['rows'] if r['team']==TEAM_IDS[0])
                    honest=utility(own)
                    self.assertTrue(all(utility(b)<=honest for b in range(21)))

    def test_live_bids_hide_true_values_until_observer_scores_grants(self):
        exp=parse_experiment({'scenario':'charging','charging_policy':'vcg','bid_overrides':{'team_4':999}})
        sim=ExperimentSimulation(exp)
        for _ in range(5):sim.step()
        bid=next(m for m in sim.bus.log if m['kind']=='CHARGE_REQUEST' and m['sender']=='team_4')
        self.assertEqual(bid['payload']['bid'],999)
        self.assertNotIn('value',bid['payload'])
        cleared=sim.agents['depot'].rounds[0]
        self.assertTrue(all('value' not in r for r in cleared['rows']))
        audited=next(r for r in sim.charging_outcome(cleared)['rows'] if r['team']=='team_4')
        self.assertTrue(audited['won'])
        self.assertNotEqual(audited['value'],audited['bid'])
        self.assertLess(audited['utility'],0)

    def test_charging_and_awarding_are_exclusive(self):
        sim=ExperimentSimulation(parse_experiment(dict(scenario='charging')))
        self.assertTrue(sim.grant_charge('team_1'))
        self.assertFalse(sim.create_award('power_op','P-01',1,'team_1','test-auction'))
        sim.check_invariants()

    def test_three_different_allocations_and_ties(self):
        entries=[dict(team=t,value=v,bid=v,priority=p,arrived=i) for i,(t,v,p) in
                 enumerate(zip(TEAM_IDS,(3,6,12,18),(3,9,2,6)))]
        a,b,c=market_lab(dict(entries=entries,slots=2))['actual']
        self.assertEqual([a['winners'],b['winners'],c['winners']],
                         [['team_1','team_2'],['team_2','team_4'],['team_4','team_3']])
        for e in entries:e['bid']=8
        self.assertEqual(allocate(list(reversed(entries)),2,'vcg')['winners'],['team_1','team_2'])
        self.assertEqual([r['payment'] for r in allocate(entries,2,'vcg')['rows']],[8,8,0,0])
        with self.assertRaises(ValueError): allocate(entries+[entries[0]],2,'vcg')
        with self.assertRaises(ValueError): allocate([dict(team='team_1',value=float('nan'))],2,'vcg')


class EngineTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.rec=create_recording('recovery')

    def test_recovery_intention_moves_with_lease_and_preserved_work(self):
        rec=self.rec;frames=rec['dashboard']['frames']
        e=next(e for e in rec['events'] if e['kind']=='RECOVERY_PROGRESS')
        successor=e['actor'];tid=e['data']['task_id']
        frame=frames[e['tick']+1]; d=frame['decisions'][successor]
        self.assertEqual(d['action'],'REPAIR')
        self.assertEqual(d['beliefs']['progress'],2)
        self.assertEqual(d['intention'],'repair '+tid)
        self.assertEqual(d['parameters']['epoch'],2)
        self.assertNotIn('stock',d['beliefs'])
        off=next(e for e in rec['events'] if e['kind']=='TEAM_OFFLINE')
        self.assertEqual(frames[off['tick']+1]['decisions'][off['actor']]['action'],'NO_ACTION')
        stale=next(e for e in rec['events'] if e['kind']=='LOCAL_ABORT')
        d=frames[stale['tick']+1]['decisions'][stale['actor']]
        self.assertIn('expired',';'.join(d['reconsideration']).lower())
        self.assertNotEqual(d['intention'],'repair '+tid)
        self.assertEqual(rec['summary']['ticks'],117)

    def test_energy_deterioration_reconsiders_before_repair(self):
        sim=ExperimentSimulation(parse_experiment(dict(scenario='demo')))
        for _ in range(19):sim.step()
        team=sim.assignments['P-01'].team_id
        sim.bodies[team].battery=10
        sim.step()
        self.assertNotEqual(sim.agents[team].decision['action'],'REPAIR')
        self.assertTrue(any('Battery cannot cover' in x for x in sim.agents[team].decision['reconsideration']))
        self.assertIsNone(sim.assignment_for(team))

    def test_auction_correlates_stock_deadline_and_final_reports(self):
        msgs=[m for m in self.rec['messages'] if m['payload'].get('task_id')=='P-01']
        awards=[m for m in msgs if m['kind']=='AWARD']
        self.assertEqual(len(awards),2)
        first,second=[m['conversation_id'] for m in awards]
        self.assertNotEqual(first,second)
        for c,end in [(first,'FAILURE'),(second,'INFORM')]:
            period=[m for m in msgs if m['conversation_id']==c]
            self.assertTrue({'CFP','PROPOSE','ACCEPT_PROPOSAL',end}<={m['performative'] for m in period})
            self.assertTrue({'RESOURCE_REQUEST','RESOURCE_GRANTED'}<={m['kind'] for m in period})
            self.assertTrue(all(set(('sender','receiver','performative','conversation_id','protocol','ontology','reply_by','payload'))<=set(m) for m in period))
        self.assertTrue(any(m['kind']=='COMPLETED' and m['conversation_id']==second for m in msgs))
        self.assertTrue(any(m['kind']=='TIMEOUT_NOTICE' and m['conversation_id']==first for m in msgs))

    def test_network_fixture_rejects_late_and_only_consumes_duplicate_once(self):
        rec=create_recording(experiment=preset('protocol_faults'))
        msgs=rec['messages']
        late=next(m for m in msgs if m['payload'].get('reason')=='LATE_OR_CLOSED')
        bid=next(m for m in msgs if m['kind']=='BID' and m['sender']==late['receiver'] and m['conversation_id']==late['conversation_id'])
        cfp=next(m for m in msgs if m['kind']=='ANNOUNCEMENT' and m['conversation_id']==late['conversation_id'])
        self.assertGreater(bid['deliver_tick'],cfp['reply_by'])
        dup=next(m for m in msgs if m['kind']=='BID' and len(m['deliveries'])>1)
        self.assertEqual([v['ignored'] for v in dup['consumed']],[False,True])
        self.assertTrue(any(m['kind']=='REFUSE' for m in msgs))
        self.assertEqual(rec['summary']['invariant_violations'],0)


class PolicyStudyTests(unittest.TestCase):
    def test_paired_seeds_metrics_and_reproducible_runs(self):
        exp,n=validate_batch({'experiment':preset('charging_pressure'),'seeds':3})
        r=evaluate(exp,n)
        self.assertEqual(r['run_count'],18)
        self.assertEqual(r,evaluate(exp,n))
        self.assertEqual(len(r['policies']),6)
        self.assertTrue(any(p['pareto'] for p in r['policies']))
        for p in r['policies']:
            self.assertEqual([x['seed'] for x in p['runs']],r['seeds'])
            self.assertEqual(p['metrics']['violations']['mean'],0)
            for row in p['runs']:
                self.assertEqual(sum(v['completed'] for v in row['teams'].values()),row['tasks_completed'])
                self.assertEqual(sum(v['wait'] for v in row['teams'].values()),row['wait_team_ticks'])
                self.assertGreater(row['work_fairness'],0)
        self.assertTrue(dominant({'energy':6},{'energy':8}))
        self.assertFalse(dominant({'energy':8},{'energy':8}))

    def test_handoff_fixed_and_missing_services_kept_null(self):
        exp,n=validate_batch({'experiment':{'scenario':'recovery'},'seeds':1})
        r=evaluate(exp,n)
        ev=r['schedules'][0]['events'][0]
        self.assertEqual((ev['team_id'],ev['tick']),('team_1',21))
        q=evaluate(*validate_batch({'experiment':{'scenario':'shortage'},'seeds':1}))
        self.assertTrue(all(p['services']['water']['first_service_tick']['n']==0 for p in q['policies']))
        self.assertIsNone(q['policies'][0]['metrics']['energy']['sd'])
        with self.assertRaises(ValueError):validate_batch({'seeds':31})

    def test_zero_work_is_not_perfect_fairness(self):
        r=evaluate(*validate_batch({'experiment':{'tasks':[],'scenario':'demo'},'seeds':1}))
        self.assertNotIn('work_fairness',r['objectives'])
        self.assertEqual(r['policies'][0]['metrics']['work_fairness']['n'],0)


class BoardAndSafetyTests(unittest.TestCase):
    def test_scripted_perception_belongs_to_power_agent(self):
        rec=create_recording(experiment=preset('thermal_experiment'))
        power=[e for e in rec['events'] if e['actor']=='power_op']
        self.assertTrue(any(e['kind']=='COOLING_CONFIRMED' for e in power))
        self.assertTrue(any(e['data'].get('action')=='isolate' and e['data']['source']=='script' for e in power))
        self.assertTrue(any(e['data'].get('action')=='reconnect' for e in power))
        self.assertEqual(len(rec['teams'])+len(rec['operators'])+1,8)

    def test_dual_serial_split_replay_muting_ack_and_reset(self):
        c=SimulationController();esp=MockSerial();uno=MockSerial()
        c.bridge.serial_factory=lambda *args,**kwargs:esp
        c.uno.serial_factory=lambda *args,**kwargs:uno
        try:
            c.connect_board('esp32','sim-esp');c.connect_board('uno','sim-uno')
            with self.assertRaises(ValueError):c.connect_board('uno','sim-esp')
            uno.send(b'REPAIR-U/1,REA',b'DY\n')
            wait_for(lambda:c.uno.state()['ready'])
            c.reset({'scenario':'shortage'})
            while not c.sim.warehouse['active'] and c.sim.tick<240:c.step(10)
            self.assertTrue(c.sim.warehouse['active'])
            wait_for(lambda:any(v.startswith(b'REPAIR-U/1,A,1,1,') for v in uno.output))
            token=next(v for v in reversed(uno.output) if v.startswith(b'REPAIR-U/1,A,1,1,')).strip().split(b',')[-1]
            uno.send(b'REPAIR-U/1,ACK,1,'+token+b'\n')
            wait_for(lambda:c.uno.state()['ack'] is not None)
            self.assertEqual(c.uno.state()['ack']['token'],int(token))
            c.show_output(dict(mode='replay',services={'power':True,'water':False,'telecom':True},warehouse=True,revision=50))
            wait_for(lambda:b'REPAIR-U/1,A,1,0,1\n' in uno.output)
            with self.assertRaises(ValueError):c.acknowledge_warehouse()
            c.show_output(dict(mode='live',revision=51))
            c.acknowledge_warehouse()
            self.assertFalse(c.sim.warehouse['active'])
            wait_for(lambda:uno.output[-1]==b'REPAIR-U/1,A,0,0,0\n')
            self.assertTrue(all(v.startswith(b'REPAIR/1,') for v in esp.output))
            c.reset({'scenario':'demo'})
            self.assertEqual(c.sim.warehouse['denials'],0)
        finally:
            c.uno.disconnect();c.bridge.disconnect()

    def test_stale_and_bad_sensor_cannot_restore_power(self):
        from hardware_bridge import SerialBridge
        c=SimulationController();clock=[10.0];wire=MockSerial()
        c.bridge=SerialBridge(c.on_sensor_sample,serial_factory=lambda *a,**k:wire,
                              clock=lambda:clock[0],on_health=c.on_sensor_health)
        try:
            c.reset({'experiment':dict(tasks=[],manual_thermal=True,scenario='dependency')})
            c.connect_board('esp32','fake')
            wire.send(b'REPAIR/1,T,49,40\n');wait_for(lambda:c.bridge.state()['fresh'])
            c.arm_serial(True);self.assertEqual(c.sim.thermal.belief,'hot')
            clock[0]+=7
            wait_for(lambda:c.sim.thermal.belief=='unknown')
            with self.assertRaises(ValueError):c.reset_thermal()
            wire.send(b'REPAIR/1,T,32,45\n')
            wait_for(lambda:c.sim.thermal.belief=='cooled')
            self.assertTrue(c.sim.power_interlock)
            wire.send(b'REPAIR/1,SENSOR_ERROR\n')
            wait_for(lambda:c.bridge.state()['sensor_error'])
            with self.assertRaises(ValueError):c.reset_thermal()
            wire.send(b'REPAIR/1,T,33,45\n')
            wait_for(lambda:c.bridge.state()['fresh'])
            self.assertFalse(c.reset_thermal()['thermal']['active'])
        finally:c.bridge.disconnect()


class ApiTests(unittest.TestCase):
    def test_labs_are_isolated_from_live_hardware_and_tick(self):
        srv,w=start_dashboard(port=0,hardware=False)
        base=f'http://127.0.0.1:{srv.server_port}'
        def req(path,data=None):
            data=None if data is None else json.dumps(data).encode()
            with urllib.request.urlopen(urllib.request.Request(base+path,data=data,headers={'Content-Type':'application/json'}),timeout=15) as out:
                return json.load(out)
        try:
            mr=req('/api/lab/market',dict(slots=2,entries=[dict(team='team_1',value=9)]))
            self.assertEqual(mr['actual'][-1]['rows'][0]['payment'],0)
            for invalid in [{'seeds':True},{'seeds':0},{'experiment':{'charging_policy':'fake'}}]:
                with self.assertRaises(urllib.error.HTTPError) as e:req('/api/lab/study',invalid)
                self.assertEqual(e.exception.code,400)
            job=req('/api/lab/study',dict(experiment=preset('charging_pressure'),seeds=2))
            def final():
                return req('/api/lab/study/'+job['id'])['state']=='complete'
            wait_for(final,seconds=12)
            self.assertEqual(req('/api/lab/study/'+job['id'])['result']['run_count'],12)
            self.assertEqual(req('/api/state')['frame']['tick'],0)
            with self.assertRaises(urllib.error.HTTPError):req('/api/uno/connect',{'port':'nowhere'})
        finally:stop_dashboard(srv);w.join(2)


if __name__=='__main__':unittest.main()

