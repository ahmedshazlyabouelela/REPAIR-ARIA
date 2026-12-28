import unittest

from arena import evaluate


class ArenaTests(unittest.TestCase):
    def test_cost_and_speed_favor_different_offers(self):
        low = evaluate({})
        fast = evaluate({'objective': 'time'})
        self.assertEqual((low['winner']['mix'], low['winner']['cost'], low['winner']['eta']), ('1/2', 209, 138))
        self.assertEqual((fast['winner']['mix'], fast['winner']['cost'], fast['winner']['eta']), ('0/3', 261, 91))
        self.assertTrue(all(r['remaining'] >= low['options']['reserve'] for r in low['winner']['robots']))
        self.assertEqual(len(low['world']['fleet']), 18)

    def test_road_closure_changes_path(self):
        near = evaluate({'closed': ['suez:cairo'], 'deadline': 250})
        self.assertEqual(near['routes']['agenticcore']['nodes'], ('suez','ismailia','zagazig','banha','cairo'))
        self.assertEqual(near['routes']['agenticcore']['minutes'], 193)

    def test_stock_is_shared_and_battery_excludes_robots(self):
        r = evaluate({'task':'equipment-fit','count':3,
                      'parts':{'modabbir':{'bearing':1},'agenticcore':{'bearing':1}}})
        self.assertIsNone(r['winner'])
        r = evaluate({'robots':{'M-01':{'battery':0}}})
        robot = next(robot for robot in r['world']['fleet'] if robot['id']=='M-01')
        self.assertIn('Insufficient battery after return', robot['reasons'])
        self.assertNotIn('M-01', {robot['id'] for robot in r['winner']['robots']})

    def test_negotiation_and_no_offer(self):
        r = evaluate({'budget':200})
        self.assertEqual((r['rounds'], r['winner']['cost']), (2,173))
        self.assertEqual(r['initial_offers'][0]['cost'],209)
        self.assertTrue(any(e['round']==2 and e['act']=='PROPOSE' for e in r['timeline']))
        r = evaluate({'budget':100})
        self.assertIsNone(r['winner'])
        self.assertIn('budget',r['reason'])
        self.assertEqual(evaluate({'split':False})['winner']['mix'],'0/3')

    def test_invalid_edit_and_impossible_deadline(self):
        for values in ({'closed':['missing']},{'count':0},{'split':'yes'},{'robots':{'M-01':{'battery':300}}}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                evaluate(values)
        self.assertIsNone(evaluate({'deadline':20})['winner'])


if __name__ == '__main__':
    unittest.main()
