"""Replay nine archived raw submissions through Operations -> Channel -> Run.
Imports only the Operations class AST. Never starts a host or imports old fixtures.
The fake host supplies the archived public releases to Operations.frame().
"""
import ast,sys,tempfile,unittest,hashlib,json,time
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.channel import Channel,put,check
from g52 import fp
FIX=ROOT/'proof/03/qual1_workflow'
HIST='archive/operations.md'
def ops(track,original):
    tree=ast.parse((ROOT/'lab/business.py').read_text())
    implementation=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Operations')
    source=[v['result']['material'] for v in original['dynamic'] if v['tool']=='read_public']
    env=dict(HIST=HIST,PUBLIC_RULES={track:source[0][HIST].removesuffix('\n')},
             LIST=None,SUBMIT=None,frames=lambda label:deepcopy(source[1:]),
             fp=fp,put=put,check=check,clock=time.perf_counter_ns,deepcopy=deepcopy)
    exec(compile(ast.Module(body=[implementation],type_ignores=[]),'lab/business.py','exec'),env)
    return env['Operations']
class Original(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT/'independent',prefix='audit_integration-')
        self.addCleanup(tmp.cleanup)
        top=Path(tmp.name)
        w=top/'work';w.mkdir()
        self.l=NS(b=NS(top=top,work=w),r={k:[] for k in ['edits','dynamic','cold','scans']},
                   thread='root',jobs={},parents={'root'},children={'child'},tool=lambda *a,**k:None)
        self.c=Channel(self.l,scope='public-operations')
        self.addCleanup(self.c.close)
    def replay(self,track):
        l,c=self.l,self.c
        frozen=json.loads((FIX/('D'+track+'.json')).read_text())
        operation=ops(track,frozen)(l,track)
        goal=frozen['task']
        put(l,0,operation.old)
        c.task('initial public archive','root')
        c.index('root',None,[])
        c.finish('root','old','initialized')
        c.expected_policy={k:fp(v) for k,v in operation.old.items()}
        c.track=track
        operation.advance()
        operation.designate('root',goal)
        c.bind_consumer('root',goal)
        c.task(goal,'root')
        observed=[]
        for i,answer in enumerate(frozen['records'],1):
            c.index('root',None,[])
            c.index('child','root',[])
            self.assertEqual(l.r['published'][-1]['manifest'],frozen['published'][i]['manifest'])
            self.assertEqual(l.r['registered'][-1]['sources'],frozen['registered'][i-1]['sources'])
            self.assertFalse(operation.submit(answer,'child')[0])
            self.assertEqual(len(operation.subs),i-1)
            args=dict(op='open',path='prior-submission')
            self.assertFalse(c.evidence(args,'child')[0])
            ok,item=c.evidence(args,'root')
            self.assertEqual(ok,i>1)
            if i>1:
                self.assertFalse(item['can_authorize'])
                self.assertEqual(item['origin'],i-1)
                self.assertEqual(item['reusable'],track=='plugin' and i==2)
                if item['reusable']:
                    self.assertEqual(item['record'],{'action':[],'songCount':None})
                else:
                    self.assertFalse('record' in item or 'inputs' in item)
            prior=dict(files=['previous_submissions'])
            self.assertNotIn('previous_submissions',operation.read(prior,'child')[1]['material'])
            raw=operation.read(prior,'root')[1]
            self.assertFalse(raw['approved'])
            self.assertEqual(raw['material']['previous_submissions'],frozen['records'][:i-1])
            if i==1:self.assertTrue(operation.read(dict(files=[HIST]),'root')[0])
            self.assertTrue(operation.read(dict(files=[]),'root')[0])
            received,receipt=operation.submit(deepcopy(answer),'root')
            self.assertTrue(received)
            self.assertEqual(receipt,dict(received=i,**(dict(complete=True) if i==len(frozen['records']) else dict(next_revision=i+1))))
            event=c.r['admissions'][-1]
            self.assertEqual(event['raw'],answer)
            self.assertEqual(event['hash'],frozen['action_log'][i-1]['hash'])
            self.assertEqual(event['accepted'],frozen['admissions'][i-1]['accepted'])
            self.assertEqual(event['consumed'],frozen['admissions'][i-1]['consumed'])
            observed.append((i,event['accepted'],item.get('state','no-history')))
        self.assertIsNone(operation.open)
        self.assertEqual(operation.subs,frozen['records'])
        print('observer requested, not model adoption',track,observed,flush=True)
    def test_tag(self):self.replay('tag')
    def test_plugin(self):self.replay('plugin')
if __name__=='__main__':
    for k in ('lab/business.py','lab/channel.py','lab/typed.py','admission52.py'):
        print(k,hashlib.sha256((ROOT/k).read_bytes()).hexdigest(),flush=True)
    unittest.main(verbosity=2)
