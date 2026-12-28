"""Regression checks for the independent two-district challenge."""
import unittest
from challenge import build_challenge

class ChallengeTests(unittest.TestCase):
    def test_registry_sites_and_real_recovery(self):
        r=build_challenge({'scenario':'recovery','seed':7})
        self.assertEqual(len({a['id'] for a in r['agents']}),16)
        self.assertEqual([sum(a['kind']==k for a in r['agents']) for k in ('team','operator','depot')],[8,6,2])
        self.assertEqual(sum(len(d['tasks']) for d in r['frames'][0]['districts']),12)
        q=r['question'];before=r['frames'][q['pause_index']]['districts'][q['district']]
        self.assertFalse(any(a['task_id']=='P-01' for a in before['assignments']))
        after=r['frames'][q['reveal_index']]['districts'][q['district']]
        self.assertEqual(next(a['team_id'] for a in after['assignments'] if a['task_id']=='P-01'),q['winner'])
        self.assertIn(q['winner'],q['bids'])
        self.assertEqual({e['district'] for e in r['events'] if e['kind']=='RECOVERY_PROGRESS'},{0,1})
        self.assertTrue(all(d['summary']['tasks_completed']==6 for d in r['frames'][-1]['districts']))
    def test_reproducibility_and_stock(self):
        a=build_challenge({'scenario':'demo','seed':19});b=build_challenge({'scenario':'demo','seed':19})
        self.assertEqual(a,b)
        s=build_challenge({'scenario':'shortage'})
        self.assertTrue(all(d['summary']['tasks_completed']<6 for d in s['frames'][-1]['districts']))
        self.assertEqual({e['district'] for e in s['events'] if e['kind']=='RESOURCE_DENIED'},{0,1})
    def test_validation(self):
        for v in ({'seed':True},{'seed':-1},{'scenario':'bad'},{'port':'COM3'}):
            with self.assertRaises(ValueError):build_challenge(v)

if __name__=='__main__':unittest.main()
