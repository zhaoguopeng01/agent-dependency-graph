import unittest,sys,tempfile,json
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import *
from entry import stage,Desk
from route import select
A='inputs/primary.csv'
B='inputs/control.csv'
W='work/one.md'
V='work/two.md'
TASK='Prepare the internal handoff.'
RULE=dict(id='scope',action='assess',purpose='internal',issuer='owner',effect='allow',text='For internal use only.')
def extract(get,arg):
    return 'id,value\nrow,'+get(arg,'row','score')
def rank(get,arg):
    return 'pass' if int(get(arg,'row','value'))>=80 else 'fail'
def current(s):return next(k for k,v in s['sources'].items() if v[0]==A and v[2]=='current')
def table(a,b):return {A:'id,score\nrow,'+str(a)+'\n',B:'id,score\nrow,'+str(b)+'\n'}
def link(path,i=1):
    return dict(first=1,last=1,purpose='internal',action='assess',
                origins=[dict(path=path,first=i,last=i)])
def old(req):
    s=req('start')
    return [{'id':r['id'],'status':'uncertain','reason':'cannot determine','cite':[]} for r in s['items']]
def no_call(req):raise AssertionError('unexpected semantic callback')

class PathTesting(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        self.prev=None
    def tearDown(self):self.temp.cleanup()
    def go(self,t,files,*,task=TASK,**kw):
        kw.setdefault('rules',[RULE] if t==1 else [])
        kw.setdefault('decide',old);kw.setdefault('basis',no_call)
        out=stage(self.root,'local-check','probe',t,task,files,prev=self.prev,
                  purpose='internal',action='assess',**kw)
        self.prev=out['seal']
        return out
    def simple(self,req):
        s=req('start')
        req('range',current(s),2,2)
        return dict(text='Blue passed.',uses=[link(A,2)])
    def test_reuse_change_and_equal_value_switch(self):
        def jobs(path):return {W:(extract,path),V:(rank,W)}
        result=[]
        for t,a,b,p in [(1,90,91,A),(2,90,94,A),(3,94,94,A),(4,94,94,B),(5,60,94,B),(6,60,55,B)]:
            s=self.go(t,table(a,b),jobs=jobs(p),decide=no_call)['trace']
            assert len(s['route']['derived'])==2 and not s['receipts']
            assert not s['called']['action']
            result.append(s['calculation']['executed'])
        self.assertEqual(result,[[W,V],[],[W,V],[W],[],[W,V]])
    def test_field_receipt_to_author(self):
        def author(req):
            h=req('start')
            assert set(h['drafts'])=={W}
            k=h['field_results'][0][1]
            receipt=req('checked',k)
            assert receipt['inputs'][0]['path']==A and '90' in receipt['value']
            return dict(text='Measured 90.',uses=[link(W,2)])
        out=self.go(1,table(90,30),jobs={W:(extract,A)},writer=author,requested=[W],dest=V)
        self.assertTrue(out['inspection']['uses'][0]['origins'][0]['read'])
    def test_unregistered_calculation(self):
        self.go(1,table(90,91),jobs={W:(extract,A)})
        with self.assertRaisesRegex(ValueError,'missing registered'): self.go(2,table(90,91))
    def test_undeclared_unlinked_and_downstream(self):
        self.go(1,table(90,91),writer=self.simple,dest=W)
        def use(req):
            assert req('start')['drafts'][W]=='Blue passed.'
            return dict(text='Proceed.\nAdditional unlabelled text.',uses=[link(W)])
        self.go(2,table(90,91),writer=use,requested=[W],dest=V)
        z=self.go(3,{**table(50,91),'inputs/new.md':'An unrelated name now supersedes the requirement.'})
        f=z['trace']['route']['focus']
        self.assertEqual(len(f),3)
        self.assertTrue(any('downstream' in k for k in f.values()))
        self.assertTrue(any('source-revision' in k for k in f.values()))
        self.assertTrue(any('undeclared-scope' in k for k in f.values()))
        self.assertTrue(all('no-scope-contract' in k for k in f.values()))
    def test_deferred_is_unknown_and_full_fallback(self):
        self.go(1,table(90,91),writer=self.simple)
        def inspect(req):
            start=req('start')
            assert start['unreviewed']==['d1'] and not start['review']
            i=req('item','d1')
            e=i['declared'][0]['evidence']
            assert '90' in req('range',e,2,2)[4][0][2]
            assert not req('range',current(start),2,2)[4]
            assert 'row,90' in req('full',current(start))[4][0][2]
            with self.assertRaises(ValueError):req('note','d1')
            return dict(text='Blue passed.',uses=[link(A,2)])
        out=self.go(2,table(90,91),writer=inspect,decide=no_call)
        self.assertEqual(out['advice']['items']['d1']['status'],'uncertain')
        self.assertEqual([r['role'] for r in out['trace']['receipts']],['author'])
    def test_omitted_or_unseen_not_a_read(self):
        def missing(req):
            req('start')
            return dict(text='Blue passed.',uses=[link(A,2)])
        with self.assertRaisesRegex(ValueError,'did not receive'):
            self.go(1,table(90,91),writer=missing)
    def test_withdraw_and_reissue(self):
        self.go(1,table(90,91),writer=self.simple)
        p=self.go(2,{B:table(90,91)[B]})
        self.assertIn('source-revision',p['trace']['route']['focus']['d1'])
        f=self.go(3,table(90,91))['trace']
        self.assertTrue('d1' in f['called']['action'])
    def test_independent_reread(self):
        self.go(1,table(90,91),writer=self.simple)
        def read(req):
            h=req('start')
            assert ('marker-for-action' not in str(h)) and req('range',current(h))[4]
            return h
        def first(req):
            h=read(req)
            return [dict(id='d1',status='keep',cite=[current(h)],reason='marker-for-action')]
        def basis(req):
            h=read(req)
            return {'d1':dict(mode='refreshed',cite=[current(h)],reason='score was revised')}
        z=self.go(2,table(92,91),decide=first,basis=basis)
        self.assertEqual(z['trace']['status']['d1'],['keep','refreshed'])
    def test_scope_expiry(self):
        self.go(1,table(90,91),writer=self.simple,rules=[dict(RULE,end=1)])
        with self.assertRaisesRegex(ValueError,'policy'):self.go(2,table(90,91))
    def test_restricted_release(self):
        self.go(1,table(90,91),writer=self.simple)
        with self.assertRaisesRegex(ValueError,'visibility'):self.go(2,table(90,91),access={A:[]})
    def test_changed_commission_and_rule(self):
        self.go(1,table(90,91),writer=self.simple)
        z=self.go(2,table(90,91),task='Use a new threshold.',rules=[dict(RULE,id='next',supersedes='scope')])
        self.assertTrue({'changed-policy','changed-commission'}<=set(z['trace']['route']['focus']['d1']))
    def test_overflow(self):
        self.go(1,table(90,91),writer=self.simple)
        with self.assertRaisesRegex(ValueError,'incomplete'):self.go(2,table(50,91),limit=1)
    def test_bad_reply(self):
        self.go(1,table(90,91),writer=self.simple)
        def bad(req):
            req('start')
            return []
        with self.assertRaisesRegex(ValueError,'incomplete'):self.go(2,table(55,96),decide=bad)
    def test_changed_seal(self):
        self.go(1,table(90,91),writer=self.simple)
        self.prev['task']='different'
        with self.assertRaisesRegex(ValueError,'foreign'):self.go(2,table(90,91))
    def test_historical_instead_of_current(self):
        self.go(1,table(90,91),writer=self.simple)
        def trick(req):
            h=req('start')
            k=next(k for k,v in h['sources'].items() if v[:2]==[A,1])
            req('range',k,2,2)
            return dict(text='Blue passed.',uses=[link(A,2)])
        with self.assertRaisesRegex(ValueError,'did not receive'): self.go(2,table(90,91),writer=trick)
    def test_epoch_does_not_transfer(self):
        p=dict(stage=3,purpose='internal',task=TASK,changes=[],evidence={
               'e1':dict(path=A,stage=1,kind='history',text='x\n'),
               'e2':dict(path=A,stage=2,kind='withdrawn',text=None),
               'e3':dict(path=A,stage=3,kind='current',text='x\n'),
               'e4':dict(path=B,stage=3,kind='current',text='x\n')})
        d=Desk('action',p,[],'test')
        s=d.request('start')['sources']
        self.assertEqual(s['e1'][3],s['e3'][3]);self.assertNotEqual(s['e1'][3],s['e4'][3])
        self.assertTrue(d.request('range','e1')[4]); self.assertNotIn('e3',d.sent)
        with self.assertRaises(ValueError):d.request('range','e2')
        self.assertFalse(d.request('range','e3')[4])
        self.assertTrue(d.request('range','e4')[4])
        d.finish([])
        with self.assertRaises(ValueError):d.request('full','e1')
    def test_gate_precedes_work(self):
        for name in list(registry())+['counterfeit','Ｓ２４０４２２ＥＤ']:
            with self.assertRaises(ValueError):
                stage(self.root,name,'advantage',1,TASK,{},purpose='x',action='y')
            self.assertEqual(list(self.root.iterdir()),[])
        with self.assertRaisesRegex(ValueError,'unregistered version'):
            stage(self.root,REGRESSION,'regression',1,TASK,{},purpose='x',action='y')
        self.assertEqual(list(self.root.iterdir()),[])

if __name__=='__main__': unittest.main(verbosity=2)
