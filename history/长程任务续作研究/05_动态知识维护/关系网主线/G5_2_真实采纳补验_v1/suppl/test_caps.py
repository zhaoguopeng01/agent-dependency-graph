"""New profile only. No credentials, calls or changes to an experiment ledger."""
from pathlib import Path
import sys,unittest,tempfile,json
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_profile as rp
class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger=Path(tmp.name)/'zero'
        self.ledger.touch()
        self.buf=b'{}'
        self.calls=[]
    def fill(self,arm,n,t=12000):
        for i in range(n):
            k=1+len(self.calls)//2
            u={'input_tokens':t,'output_tokens':0}
            c=rp.fee.charge(u)
            self.calls.append(dict(event='reserve',id=k,arm=arm,max=c))
            self.calls.append(dict(event='finish',id=k,arm=arm,usage=u,charge=c))
        self.ledger.write_text(''.join(json.dumps(x)+'\n' for x in self.calls))
    def test_can_start(self):
        self.assertEqual(rp.BALANCE,1439073450)
        self.assertEqual(rp.initial()['report']['A']['common'],rp.initial()['report']['D']['common'])
        rp.cap('A',0,self.ledger,self.buf)
    def test_maximum_count(self):
        for k in 'AD':
            self.fill(k,20)
            rp.cap(k,20,self.ledger,self.buf)
            self.fill(k,1)
            with self.assertRaises(RuntimeError):rp.cap(k,21,self.ledger,self.buf)
    def test_repeated_index(self):
        self.fill('A',3)
        with self.assertRaises(RuntimeError):rp.cap('A',1,self.ledger,self.buf)
    def test_unknown_cost(self):
        self.ledger.write_text(json.dumps(dict(event='reserve',id=1,arm='A',max=90000000))+'\n')
        with self.assertRaises(RuntimeError):rp.cap('D',0,self.ledger,self.buf)
    def test_both_get_same_smaller_cap(self):
        for k in 'AD':
            self.fill(k,12,t=158000)
            self.assertTrue(12*158000*750<rp.BALANCE)
            with self.assertRaises(RuntimeError):rp.cap(k,12,self.ledger,self.buf)
    def test_earlier_charge_check(self):
        with patch.object(rp,'INITIAL','changed'):
            with self.assertRaises(RuntimeError):rp.cap('A',0,self.ledger,self.buf)
    def test_no_restart_A(self):
        self.fill('D',1)
        with self.assertRaises(RuntimeError):rp.cap('A',0,self.ledger,self.buf)
    def test_position_label_uses_whole_namespace(self):
        out=rp.pp.tools(dict(tools=[dict(type='namespace',name='goals',tools=[dict(name='get_goal'),dict(name='create_goal')])]))
        self.assertEqual(out,['goals.get_goal','goals.create_goal'])
if __name__=='__main__':
    assert __debug__
    unittest.main(verbosity=2)

