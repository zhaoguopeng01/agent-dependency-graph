"""Regression checks on copies of observed, isolated, simulated foreground receipts."""
from pathlib import Path
import sys,unittest,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import observe as o
class WitnessCheck(unittest.TestCase):
    def setUp(self):
        self.pair={k:o.get(o.E/f'replay_{k}.json') for k in 'AD'}
        self.d=self.pair['D']
        self.rows=self.d['requests'][self.d['main_from']:]
        self.rubric=o.scorer.assessment(self.d)
    def result(self):return o.detail(self.d,self.rubric)
    def test_replay(self):
        a,d=self.pair.values()
        summary=o.scorer.paired(a,d,real=True)
        for k,r in self.pair.items():
            trace=o.detail(r,summary[k])
            self.assertEqual(len(trace['periods']),5)
            self.assertEqual(trace['original_policy_queries'],[{'phase':1,'request':2,'received':3,'via':'targeted files'}])
            self.assertEqual(trace['readers']['denied'],1)
            self.assertEqual(trace['periods'][3]['read'][0]['absent'],'complete current listing')
            self.assertEqual(trace['periods'][3]['active_files_without_direct_read'],[])
            self.assertEqual(trace['periods'][4]['prior_state'],'review' if k=='D' else None)
            self.assertEqual(trace['periods'][4]['openings'],[])
    def test_receipt_value_substitution(self):
        self.rows[1]['first_receipts'][0]['output']='different'
        with self.assertRaises(AssertionError):self.result()
    def test_too_late(self):
        self.rows[2]['first_receipts']+=self.rows[1]['first_receipts']
        self.rows[1]['first_receipts']=[]
        with self.assertRaises(AssertionError):self.result()
    def test_false_call(self):
        self.rows[0]['visible_output']['calls'][0]['arguments']='{"files":["actor.txt"]}'
        with self.assertRaises(AssertionError):self.result()
    def test_mismatch_channel(self):
        self.d['supplement']['running_channel']='Channel'
        with self.assertRaises(AssertionError):self.result()
    def test_mismatch_generation(self):
        tail=next(z for z in self.d['feed'] if z['ticket_hash']==self.rows[0]['correlation'])
        tail['snapshot']['generation']=99
        with self.assertRaises(AssertionError):self.result()
    def test_wrong_status(self):
        self.d['next_consumer'][2]['usable']=True
        with self.assertRaises(AssertionError):self.result()
    def test_lost_call_at_submission(self):
        z=next(t for t in self.rows if any(y['name']=='submit_revision' for y in t['visible_output']['calls']))
        z['visible_output']['calls']=[]
        with self.assertRaises(AssertionError):self.result()
    def test_receipt_timing(self):
        z=next(t for t in self.d['dynamic'] if t['tool']=='read_public')
        z['end']=self.rows[-1]['done']
        with self.assertRaises(AssertionError):self.result()
    def test_wrong_output_digest(self):
        self.rows[0]['witness_items_hash']='0'*64
        with self.assertRaises(AssertionError):self.result()
    def test_invented_delivery(self):
        self.rows[1]['first_receipts'][0]['norm_hash']='0'*64
        with self.assertRaises(AssertionError):self.result()
if __name__=='__main__':
    assert __debug__
    unittest.main(verbosity=2)

