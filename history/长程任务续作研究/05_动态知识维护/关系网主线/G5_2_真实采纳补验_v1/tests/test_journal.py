import unittest,tempfile,sys,json
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[1]/'lab')]
from g52 import G52,fp
from vault52 import Vault52
from host import Lab
from channel import attach,put
from business import Operations
import fee
from funded import payload,read_command
class Tests(unittest.TestCase):
    def setUp(self):
        self.g=G52(scope='research')
        self.raw={'值班通知.md':'东站允许观测八小时。','审批单.md':'当前时段获批。','书面复核记录.md':'东站本期允许观测八小时。'}
        for p,v in self.raw.items():self.g.publish(p,1,v)
        self.issue='东站观测时段';self.file='实验记录.md'
    def register(self):
        out=self.g.record_draft(self.file,'东站本期允许观测八小时。',who='person',purpose='计划',question=self.issue)
        self.head=out['receipt']['version']
        self.spans=[{k:v for k,v in self.g.locate(p).items() if k in ('lo','hi','head','text','path')} for p in self.raw]
        self.key=out['receipt']['node']
    def attest(self):
        return self.g.owner_check(self.file,revision=self.head,spans=self.spans,actor='reviewer',reason='核对有效期和两种完整依据',claim='本期八小时',groups=[[0,1],[2]])
    def test_validity_not_authority(self):
        self.register();self.attest()
        self.assertEqual(self.g.inspect_draft(self.file)['state'],'verified')
        self.assertEqual(self.g.inspect_draft(self.file)['meter']['reads'],0)
        self.assertFalse(self.g.inspect_draft(self.file)['can_authorize'])
        self.assertNotEqual(self.g.inspect_draft(self.file,purpose='下一期对外发布')['state'],'verified')
        self.assertNotEqual(self.g.inspect_draft(self.file,question='下月')['state'],'verified')
        self.assertNotIn('verified',[o['state'] for o in self.g.catalog52('另一行动','person')])
    def test_alternatives_cannot_cross(self):
        self.register();self.attest()
        self.g.publish('值班通知.md',2,None,revoked=True)
        self.assertEqual(self.g.inspect_draft(self.file)['state'],'verified')
        self.g.publish('书面复核记录.md',2,None,revoked=True)
        self.assertNotEqual(self.g.inspect_draft(self.file)['state'],'verified')
        self.g.publish('值班通知.md',3,self.raw['值班通知.md'])
        self.assertNotEqual(self.g.inspect_draft(self.file)['state'],'verified')
    def test_wrong_pin_and_obsolete(self):
        self.register();self.spans[0]['text']='别的词。'
        with self.assertRaises(ValueError):self.attest()
        self.spans[0]['text']=self.raw['值班通知.md']
        self.g.publish('值班通知.md',2,'延迟至下月。')
        with self.assertRaises(ValueError):self.attest()
        self.assertNotEqual(self.g.inspect_draft(self.file)['state'],'verified')
    def test_other_task_cannot_attest_original(self):
        self.register()
        q=self.g.inspect_draft(self.file,purpose='其他用途')
        with self.assertRaises(ValueError):
            self.g.accept_draft(self.file,q['ticket'],claim='不适用',groups=[[0]],reviewer='reviewer',reason='错批',disposition='不适用')
    def test_unlinked_explicit_mention(self):
        self.register();self.attest()
        self.g.publish('更正公告.md',1,'撤回《值班通知.md》并更正原始记录。')
        self.assertEqual(self.g.draft_state(self.g.x['actions'][self.key]),'changed')
        with Vault52() as v:
            n=v.restore(v.commit(self.g),audit=True)
            self.assertNotEqual(n.inspect_draft(self.file)['state'],'verified')
    def test_chat_scope(self):
        self.register()
        hidden=self.g.record_exchange('parent','one','东站观测','仅本会话')
        visible=self.g.record_exchange('parent','two','东站观测','可共享',share=True)
        f=lambda name,child=False:{i.get('node') for i in self.g.catalog52(self.issue,name,child=child)}
        self.assertIn(hidden,f('parent'));self.assertNotIn(hidden,f('second'))
        self.assertIn(visible,f('second'));self.assertNotIn(visible,f('worker',True))
        self.assertNotIn(self.key,f('second'))
        with self.assertRaises(ValueError):self.g.record_exchange('parent','one','东站观测','改写')
    def prepare(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name).resolve()
        l=Lab(root,'D',label='local')
        (root/'work').mkdir()
        l.b=type('TestBox',(),dict(top=root,work=root/'work'))()
        lane=attach(l)
        self.addCleanup(lane.close)
        l.parents.add('p');l.thread='p';lane.task(self.issue,'p')
        return l,lane
    def test_large_paging_without_promotion(self):
        l,c=self.prepare();put(l,1,self.raw)
        txt='无编号观测结果仍需核验。\n'*1200
        (c.target/self.file).write_text(txt)
        c.index('p',None,[])
        a,b=c.evidence(dict(op='open',path=self.file),'p')
        self.assertTrue(a and b['over']);self.assertEqual(b['state'],'review')
        ok,z=c.evidence(dict(op='open',path=self.file,offset=b['next_offset'],rev=b['rev']),'p')
        self.assertTrue(ok);self.assertEqual(b['text']+z['text'],txt)
        self.assertFalse(c.evidence(dict(op='open',path='../hidden'),'p')[0])
        (c.target/self.file).write_text('下一期。')
        c.index('p',None,[])
        self.assertFalse(c.evidence(dict(op='open',path=self.file,rev=b['rev']),'p')[0])
    def test_long_source_pages(self):
        l,c=self.prepare();p='说明.md'
        line='甲😀"\\\t乙'*6300+'最后一页是例外。'
        put(l,1,{p:line});c.index('p',None,[])
        args=dict(op='open',path=p)
        ok,r=c.evidence(args,'p')
        self.assertTrue(ok and r['partial'] and r['over'])
        self.assertNotIn('ticket',r)
        self.assertLess(l.r['readbacks'][-1]['meter']['range_bytes'],len(line.encode())//2)
        self.assertFalse(c.evidence({**args,'offset':r['next_offset']},'p')[0])
        text=r['text'];revision=r['rev']
        while r['over']:
            ok,r=c.evidence({**args,'offset':r['next_offset'],'rev':revision},'p')
            self.assertTrue(ok);text+=r['text']
        self.assertEqual(text,line)
        put(l,2,{p:'新版'})
        self.assertFalse(c.evidence({**args,'offset':1,'rev':revision},'p')[0])
    def test_unknown_contract_cannot_validate(self):
        l,c=self.prepare();op=Operations(l,'tag')
        c.expected_policy={k:fp(z) for k,z in op.old.items()};c.track=op.track
        op.advance();c.index('p',None,[])
        original=dict(l.jobs['visible'])
        put(l,2,{**original,'archive/operations.md':'unknown policy'})
        with self.assertRaises(ValueError):c.index('p',None,[])
        with self.assertRaises(ValueError):c.admission({},'p')
    def test_unresolved_spend_and_privacy(self):
        self.assertEqual(fee.tally([dict(id=1,event='reserve',max=125000,arm='D'),dict(id=1,event='finish',charge=None,arm='D')])['total'],125000)
        self.assertEqual(fee.charge(dict(input_tokens=1000,input_tokens_details=dict(cached_tokens=200),output_tokens=100)),1065000)
        l,c=self.prepare()
        self.assertTrue(read_command(l,dict(cmd='cat evidence/archive/operations.md && ls -la evidence/')))
        for command in ['cat ../file','touch local','sed -i x','echo $HOME','cat /Users/current','cat evidence/test; exit']:
            with self.assertRaises(RuntimeError):read_command(l,dict(cmd=command))
if __name__=='__main__':unittest.main(verbosity=2)
