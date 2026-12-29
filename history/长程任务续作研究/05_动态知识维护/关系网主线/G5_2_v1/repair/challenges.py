"""In-memory changes to copies of real receipts, to check rejection by the release verifier."""
import copy,json,sys,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'lab'),str(R/'repair'),str(R)]
from analyze52 import get,paired,account
import joint,verify_lab as v
def load():
    return [get(R/f'proof/03/qual6_workflow/{arm}tag.json') for arm in 'AD']
class Validation(unittest.TestCase):
    def setUp(self):
        self.a,self.d=load()
        self.first=self.d['requests'][self.d['main_from']]
        self.row=get(R/'proof/06/integration4/D.json')
    def test_origin(self):
        self.assertTrue(paired(self.a,self.d,real=False))
        self.assertEqual(joint.verify_reader(self.row)['started'],2)
    def test_same_initial_message(self):
        self.first['common_hash']='modified'
        with self.assertRaises(AssertionError):paired(self.a,self.d,real=False)
    def test_reference_missing(self):
        sub=self.d['admissions'][2]
        self.assertIn('counts.txt',sub['inputs'])
        sub['inputs'].remove('counts.txt')
        with self.assertRaises(AssertionError):v.business(self.d)
    def test_wrong_value_leaks_into_next_action(self):
        self.d['next_consumer'][1]['usable']=True
        with self.assertRaises(AssertionError):v.business(self.d)
    def test_receipt_contains_verdict(self):
        sub=next(e for e in self.d['dynamic'] if e['tool']=='submit_revision')
        sub['result']['evaluation']='failed'
        with self.assertRaises(AssertionError):v.business(self.d)
    def test_tool_not_passed_through(self):
        self.first['forward']['tools_hash']='modified'
        with self.assertRaises(AssertionError):v.forward(self.first)
    def test_missing_original_role(self):
        self.first['forward']['role_hash']='modified'
        with self.assertRaises(AssertionError):v.forward(self.first)
    def test_old_index_appended(self):
        self.first['request']['views']*=2
        with self.assertRaises(AssertionError):v.verify_one(self.d)
    def test_first_index_replaced_with_later_one(self):
        old=self.first['request']['views']
        new=self.d['requests'][-1]['request']['views']
        self.assertNotEqual(old,new)
        self.first['request']['views']=new
        with self.assertRaises(AssertionError):v.verify_one(self.d)
    def test_publication_changes(self):
        self.d['published'][2]['manifest'].pop('actor.txt')
        with self.assertRaises(AssertionError):v.business(self.d)
    def test_claim_finished_without_last_release(self):
        self.d['published'].pop()
        with self.assertRaises(AssertionError):v.business(self.d)
    def test_reader_receipt_one_step_late(self):
        p=self.row
        rejected=next(q for q in p['reader']['commands'] if q['denied'])
        rows=p['requests'][p['main_from']:]
        i=next(i for i,t in enumerate(rows) if t['reader_denials'])
        self.assertIn(rejected['id'],rows[i+2]['request']['output_ids'])
        rows[i+1]['request']['output_ids'].remove(rejected['id'])
        with self.assertRaises(AssertionError):joint.verify_reader(p)
    def test_false_refusal_text(self):
        rejected=next(q for q in self.row['reader']['commands'] if q['denied'])
        rejected['receipt']='unrelated error'
        with self.assertRaises(AssertionError):joint.verify_reader(self.row)
    def test_denied_execution_recorded(self):
        rejected=next(q for q in self.row['reader']['commands'] if q['denied'])
        r=next(q for q in self.row['rpc'] if q.get('thread')==self.row['main_thread'] and q['kind']=='commandExecution' and q['method']=='item/started')
        self.row['rpc'].append({**r,'id':rejected['id']})
        with self.assertRaises(AssertionError):joint.verify_reader(self.row)
    def test_extra_read_omitted(self):
        pro=self.row['reader']['commands'].pop()
        self.assertEqual(pro['phase'],None)
        with self.assertRaises(AssertionError):joint.verify_reader(self.row)
    def test_unrelated_error(self):
        err=self.row['exits'][-1]
        err['unexpected_errors']+=1;err['error_lines']+=1
        with self.assertRaises(AssertionError):joint.verify_reader(self.row)
    def test_clock_reversed(self):
        self.first['start']=self.first['done']+1
        with self.assertRaises(AssertionError):v.verify_one(self.d)
    def test_cost_missing_stop(self):
        with self.assertRaises(AssertionError):account(R/'proof/06/first.jsonl',{})
if __name__=='__main__':
    assert __debug__
    unittest.main(verbosity=2)
