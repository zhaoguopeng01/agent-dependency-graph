"""Structural comparisons for supplied synthetic judgments, never a semantic benchmark."""
import unittest
from oracle12 import (GROUPS, NAMES, TASK, UseGraph, combinations, sequence, solve,
                      start, submit, switch_only)


class OracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runlog=sequence()
        cls.t={r['at']:r for r in cls.runlog['trace']}

    def test_empty_start_no_cycle(self):
        self.assertEqual(solve({'x':[['y']],'y':[['x']]},{'x','y'}),{})
        self.assertEqual(set(solve(GROUPS,set('hi'))),set())
        self.assertEqual(set(solve(GROUPS,set('ghi'))),set('ghi'))
        self.assertFalse(set('ghi') & set(self.t['12']['after_repair']['valid']))
        self.assertLessEqual(set('ghi'),set(self.t['13']['after_repair']['valid']))

    def test_four_way_input_truth_table(self):
        r=combinations()
        self.assertEqual(r,dict(patterns=256,complete=31,blocked=225,fragmented=36,queries=512))

    def test_unrelated_and_empty_changes(self):
        for t in ('02','07','16'):
            e=self.t[t]
            self.assertEqual(e['impact'],[])
            self.assertFalse(e['direct'] or e['extra'])
        for t in ('07','08'):
            self.assertFalse(self.t[t]['before_screen']['valid'])
        self.assertEqual(self.t['08']['impact'],list('cef'))
        self.assertEqual(self.t['14']['impact'],list('jkl'))

    def test_expiry_is_not_inert(self):
        self.assertNotIn('b',self.t['03']['before_review']['valid'])
        self.assertIn('e',self.t['03']['before_review']['valid'])
        self.assertEqual(self.t['03']['direct'],['b'])
        self.assertEqual(self.t['15']['changed_fact_records'],list('def'))
        self.assertFalse(set('def')&set(self.t['15']['after_repair']['valid']))

    def test_independent_and_stale_alternatives(self):
        self.assertEqual(switch_only()['additional_reviews'],0)
        self.assertIn('f',self.t['04']['after_repair']['valid'])
        self.assertNotIn('f',self.t['05']['after_repair']['valid'])
        self.assertEqual(self.t['09']['extra'],['e'])
        self.assertEqual(self.t['09']['stalled_after_direct'],list('ef'))
        self.assertNotIn('f',self.t['10']['after_repair']['valid'])
        self.assertEqual(self.t['11']['extra'],['f'])

    def test_local_direct_recheck_and_full(self):
        for event in self.t.values():
            self.assertEqual(event['after_repair']['valid'],event['full_check']['valid'])
            self.assertEqual(event['cold'],event['after_repair'])
            self.assertLessEqual(set(event['extra']),set(event['impact']))
        summary=self.runlog['including_initial']
        self.assertEqual(summary['query_pairs'],len(NAMES)*len(self.t))
        self.assertEqual((summary['direct'],summary['extra'],summary['full']),(22,5,178))
        self.assertEqual((summary['stalled_ticks'],summary['stalled_after_direct']),(5,9))
        self.assertEqual(summary['frontier_reviews'],2)

    def test_registered_groups_only(self):
        g=UseGraph()
        start(g)
        for k in 'abcd':submit(g,k,'yes','01')
        req=g.request_use('e',TASK)
        for groups in (None,[],[[]],[['a','d']],[['a','b'],['a','b']]):
            with self.assertRaises(ValueError):
                g.review_use(req,actor='reviewer',reason='test',decision='yes',cited=req['pins'],groups=groups)
            self.assertFalse(g.resolve('e',TASK)['can_authorize'])
        submit(g,'e','yes','01')
        self.assertTrue(g.resolve('e',TASK)['can_authorize'])
        self.assertFalse(g.resolve('e','other')['can_authorize'])


if __name__=='__main__':
    unittest.main()
