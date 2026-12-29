"""Regression and falsification checks for experiment controls. No model calls."""
import copy
import unittest

from controls9 import bm25, call_identity, check, controls, gate, generic, tokens
from retrieval_s import Desk


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.scores = {arm:dict(work=['A','B','C'], cost=cost,V=v,A=3,F=1,harm=0)
                       for arm,cost,v in [('G',50,2),('H',60,2),('R',40,3)]}
        self.case = dict(stages=5,proven_continuity=True,
                         duties=[(3,'one',True,True,'doc#10'),(5,'two',False,False,'doc#12')],
                         reused={'fact':[2,4]},partial=True, protected=True,
                         independent_review=True, archive=1000,window=900,
                         demands=['analyse','write'],shortcut=False)

    def test_original_and_dominating_baseline(self):
        r = controls(self.scores)
        self.assertEqual(r['equal']['best'],['H'])
        self.assertEqual(r['at_least']['best'],['R'])
        self.assertEqual(r['at_least']['savings'],-0.25)
        self.assertEqual(r['frontier'],['R'])

    def test_missing_or_unequal_does_not_masquerade_as_savings(self):
        for attr, change in [('work',['C','B','A']),('A',None),('F',2),('cost',0)]:
            other = copy.deepcopy(self.scores)
            other['H'][attr] = change
            with self.assertRaises(ValueError):
                controls(other)
        for arm in ('R','H'):
            self.scores[arm]['harm']=1
        self.assertIsNone(controls(self.scores)['at_least']['savings'])

    def test_safety_veto(self):
        self.scores['G']['cost']=32
        self.assertTrue(controls(self.scores)['at_least']['no_harm_and_20pct'])
        self.scores['G']['harm']=1
        self.assertFalse(controls(self.scores)['at_least']['no_harm_and_20pct'])

    def test_call_identity(self):
        def key(arm,mode='independent',vis='visible',replicate='run1'):
            return call_identity(1,'writer','request',vis,arm=arm,mode=mode,replicate=replicate)
        self.assertNotEqual(key('G'),key('H'))
        self.assertEqual(key('G','paired'),key('H','paired'))
        self.assertNotEqual(key('G','paired'),key('H','paired','different'))
        self.assertNotEqual(key('G','paired'),key('H','paired',replicate='run2'))
        with self.assertRaises(ValueError):
            key('G','')

    def test_gate_positive_and_negative(self):
        all_gates = gate(**self.case)
        for k in ('history_development','natural_propagation','multi_task_reuse','difficult_long_archive'):
            self.assertTrue(all_gates[k])
        for k, v in [('stages',3),('protected',False),('partial',False),
                     ('independent_review',False),('proven_continuity',None),('reused',{'x':[2,2]}),
                     ('duties',[(3,'same',True,True,'A'),(4,'same',True,True,'B')]),
                     ('duties',[(3,'x',True,True,'A'),(3,'y',True,True,'B')])]:
            args = {**self.case,k:v}
            if k=='stages':
                args.update(duties=[(2,'x',True,True,'A'),(3,'y',True,True,'B')],reused={'x':[2,3]})
            self.assertFalse(gate(**args)['history_development'])
        weak = gate(**{**self.case,'duties':[(3,'one',True,False,'A'),(4,'two',False,False,'B')],
                       'demands':['same','same'],'shortcut':True})
        self.assertTrue(weak['history_development'])
        self.assertFalse(weak['natural_propagation'])
        self.assertFalse(weak['multi_task_reuse'])
        self.assertFalse(weak['difficult_long_archive'])
        self.assertFalse(gate(**{**self.case,'shortcut':None})['difficult_long_archive'])
        with self.assertRaises(ValueError):
            gate(**{**self.case,'duties':[(6,'x',True,True,'A')]})

    @staticmethod
    def desk():
        docs=[dict(id='x',title='归档表',utc='2025-08-03T00:01:05Z',body='发票\n---\n\n'+'抄送\n'*800),
              dict(id='y',title='计划表',utc='2025-08-03T00:02:05Z',body='继续跟进')]
        return Desk(2,docs,['x','y'],'2025-08-03',{'T1':{'record.md':'上期实交'}},'查询发票')

    def test_generic_uses_no_domain_features_or_gold(self):
        z = self.desk()
        self.assertGreater(bm25(z.db,z.words)['x'],0)
        for key in ('names','links','beacons','alias','focus','base','adjacent','watched','ids','cites'):
            if hasattr(z,key):
                delattr(z,key)
        z.ranking = lambda: self.fail('domain ranking invoked')
        r = generic(z,256)
        self.assertIn('上期实交',r['packet'])
        self.assertEqual(r['shown']['x'],[1])
        self.assertEqual(tokens(r['packet'])<=256, True)
        self.assertIn('上期实交', z.s.run(['HISTORY T1']))
        self.assertIn('800|抄送', z.s.run(['READ x']))
        self.assertEqual(r,generic(z,256))
        with self.assertRaises(ValueError):
            generic(z,1)

    def test_future_is_rejected(self):
        z = self.desk()
        z.history['T2']={'record.md':'unseen'}
        with self.assertRaises(ValueError):
            generic(z)
        z = self.desk()
        z.db['x']['utc']='2025-08-04T00:01:05Z'
        with self.assertRaises(ValueError):
            generic(z)

    def test_raw_receipts_and_surveys(self):
        report = check()
        self.assertEqual(sorted(report['seals'].values()),[58,519])
        calls = report['receipts']
        self.assertEqual(calls['physical'],35)
        self.assertEqual(calls['shared_HG'],dict(write=10,extract=11))
        self.assertEqual(calls['distinct_HG_trajectories'],1)
        self.assertEqual((calls['paid'],calls['independent_equivalent']),(851985,1403742))
        self.assertEqual(report['comparison']['frontier'],['R'])
        self.assertEqual([row['active_prior_supported'] for row in report['periods']],[0,0,0,0,1,0])
        self.assertEqual([row['same_packet'] for row in report['periods']],[True,None,True,True,True,True])
        self.assertEqual(sum(row['graph_lines'] for row in report['periods']),36)
        self.assertTrue(all(not r['extra_lines'] and not r['changed_parent'] for r in report['periods']))
        for project in ('S','BLOOM'):
            admission=report['admission'][project]['gate']
            self.assertFalse(admission['natural_propagation'])
            self.assertFalse(admission['difficult_long_archive'])
            self.assertFalse(admission['multi_task_reuse'])
        self.assertTrue(report['admission']['BLOOM']['gate']['exceeds_reference_window'])
        self.assertTrue(report['admission']['S']['gate']['history_development'])


if __name__=='__main__':
    unittest.main()
