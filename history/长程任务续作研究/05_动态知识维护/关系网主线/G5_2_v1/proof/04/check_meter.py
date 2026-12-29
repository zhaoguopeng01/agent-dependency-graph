"""Metering failure checks against a local stub. No key, HTTP call, or real ledger."""
import unittest,sys,tempfile,hashlib,json
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'lab'))
import fee
class Meter(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'dummy'
        for variable,replace in [('LOG',self.path),('send',self.send)]:
            fake=patch.object(fee,variable,replace)
            fake.start();self.addCleanup(fake.stop)
        self.data=dict(model=fee.MODEL,max_output_tokens=3072,reasoning=dict(effort='medium'),
                       service_tier='default',store=False,stream=False,tools=[])
        self.billed=0
    def records(self):
        return [json.loads(v) for v in self.path.read_text().splitlines()] if self.path.exists() else []
    def packet(self,**args):return json.dumps(self.data|args).encode()
    def send(self,path,buf):
        # Record already persisted before the attempted transfer.
        rows=self.records()
        assert path is None and rows[-1]['event']=='reserve'
        assert rows[-1]['sha']==hashlib.sha256(buf).hexdigest()
        assert rows[-1]['max']==fee.amount(buf)
        self.billed+=1
        return {},dict(id=str(self.billed),status='completed',model=fee.MODEL,
                 service_tier='default',usage=dict(input_tokens=10000,output_tokens=500,
                      input_tokens_details=dict(cached_tokens=2000)))
    def test_standard(self):
        fee.run(None,'A',0,self.packet())
        s=fee.tally(self.records())
        self.assertEqual((s['unresolved'],s['total']),(0,8400000))
        with self.assertRaises(RuntimeError):fee.run(None,'A',0,self.packet())
        self.assertEqual(self.billed,1)
    def test_unknown_and_caps(self):
        buf=self.packet(test_data='x'*175000)
        with patch.object(fee,'send',side_effect=TimeoutError) as stub:
            for arm in ('A','D'):
                for i in range(24):
                    with self.assertRaises(RuntimeError):fee.run(None,arm,i,buf)
        costs=fee.tally(self.records())
        self.assertGreater(costs['total'],2600000000)
        self.assertLessEqual(costs['total'],3000000000)
        for n in costs['arms'].values():
            self.assertLessEqual(n,1500000000);self.assertGreater(n+fee.amount(buf),1500000000)
        self.assertEqual(costs['attempts'],costs['unresolved'])
        self.assertEqual(stub.call_count,costs['attempts'])
    def test_unsettled_reservation(self):
        self.path.write_text(json.dumps(dict(id=1,event='reserve',arm='A',index=0,max=fee.ARM))+'\n')
        with self.assertRaises(RuntimeError):fee.run(None,'A',1,self.packet())
        self.assertEqual(self.billed,0)
        fee.run(None,'D',1,self.packet())
        self.assertEqual(self.billed,1)
    def test_profiles_and_privacy(self):
        for change in [dict(model='different'),dict(stream=True),dict(store=True),
                dict(max_output_tokens=5000),dict(reasoning={'effort':'low'}),dict(note='/Users/'),
                dict(note='OPENAI_API_KEY'),dict(note='x'*191000),dict(tools=[{'type':'web_search'}])]:
            with self.assertRaises(RuntimeError):fee.run(None,'A',0,self.packet(**change))
        with self.assertRaises(RuntimeError):fee.run(None,'D',24,self.packet())
        self.assertFalse(self.path.exists());self.assertEqual(self.billed,0)
    def test_count(self):
        for i in range(24):fee.run(None,'A',i,self.packet())
        with self.assertRaises(RuntimeError):fee.run(None,'A',24,self.packet())
        self.assertEqual(self.billed,24)
if __name__=='__main__':
    assert __debug__
    unittest.main(verbosity=2)
