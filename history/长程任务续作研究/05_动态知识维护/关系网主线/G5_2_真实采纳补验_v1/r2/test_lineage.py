from pathlib import Path
import sys,unittest,tempfile
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'r2'),str(H)]
from lineage import Lineage,fp,key,deepcopy
from g52 import G52
from vault52 import Vault52

BASIS='本周仅可观测四小时。'
GOAL='复核本周观察时长与许可。'
def write(g,name,body,who,shared=True,q=GOAL,mode='set'):
    return g.record_draft(name,body,who=who,purpose='work product',question=q,share=shared,mode=mode)
def spec(g,p,claim,orig=('批准件.md',),parents=()):
    return dict(revision=g.x['actions'][key(p)]['head'],spans=[g.locate(x) for x in orig],
            groups=[[i] for i in range(len(orig))],actor='editor',reason='原句和用途核对',claim=claim,depends=parents)
class ReadTests(unittest.TestCase):
    def setUp(self):
        g=self.g=G52(scope='one')
        self.t=Lineage(g)
        self.first='简报.md';self.second='接班记录.md'
        g.publish('批准件.md',1,BASIS)
        g.publish('另证.md',1,'本周仅可观测四小时。')
        g.publish('登记.md',1,'接手工作需记入台账。')
        write(g,self.first,'结论。'+BASIS,'first')
        self.parent=g.owner_check(self.first,**spec(g,self.first,BASIS,('批准件.md','另证.md')))['key']
    def capture(self,who='next',question=GOAL):
        p=next(x for x in self.g.catalog52(question,who) if x['kind']=='draft' and x['path']==self.first)
        q=self.g.inspect_draft(self.first,question=question)
        return self.t.proposal(who,question,p,q,'check')
    def send(self,token=None,who='next',q=GOAL,turn='T'):
        return self.t.deliver(token or self.capture(),who=who,question=q,call='read-1',turn=turn,request='m-1')
    def write(self,text='接手。'+BASIS,q=GOAL,who='next',turn='T',mode='set'):
        prev=self.g.x['actions'].get(key(self.second))
        write(self.g,self.second,text,who,q=q,mode=mode)
        return self.t.link(self.second,turn,prev)
    def row(self):
        return self.g.x['actions'][key(self.second)]
    def sign(self,parents=None,reject=None):
        if parents is None:parents=[self.parent]
        return self.t.approve(self.second,reject=reject,**spec(self.g,self.second,BASIS,('登记.md',),parents))
    def test_guard_and_real_pointer(self):
        receipt=self.send();arr=self.write()
        self.assertEqual(arr[0]['binding'],'review')
        self.assertEqual(arr[0]['read_id'],receipt['read_id'])
        i,j=arr[0]['location']
        self.assertEqual(self.g._body14(key(self.second))[i:j],BASIS)
        self.assertEqual(self.row()['upstream'],[])
        self.assertNotEqual(self.g.draft_state(self.row()),'verified')
        with self.assertRaises(ValueError):self.sign([])
        with self.assertRaises(ValueError):self.g.owner_check(self.second,**spec(self.g,self.second,BASIS))
        self.assertNotEqual(self.g.draft_state(self.row()),'verified')
        self.sign()
        self.assertEqual(self.g.draft_state(self.row()),'verified')
        self.assertIn(key(self.first),self.row()['upstream'])
        with self.assertRaises(ValueError):self.sign([],{receipt['read_id']:'任意丢弃'})
    def test_unrelated_read_no_arrow(self):
        self.send()
        items=self.write('接班人员进入后请填写设备台账。')
        self.assertEqual(items[0]['binding'],'observed')
        self.assertFalse(self.row()['anchors'])
        self.assertNotIn(key(self.second),self.t.children[key(self.first)])
    def test_changed_modality_not_a_license(self):
        self.send();self.write('本周已经完成四小时观测。')
        self.assertEqual(self.row()['work'][0]['binding'],'observed')
        self.assertNotEqual(self.g.inspect_draft(self.second)['state'],'verified')
    def test_identical_negated_copy_does_not_issue(self):
        self.send()
        self.assertEqual(self.write('以下说法不适用。'+BASIS)[0]['binding'],'review')
        self.assertNotEqual(self.g.inspect_draft(self.second)['state'],'verified')
        self.assertFalse(self.g.inspect_draft(self.second)['can_authorize'])
    def test_explicit_exception_with_separate_owner_evidence(self):
        mark=self.send()['read_id']
        self.write('原句仅作反例。'+BASIS)
        for reject in [{mark:''},{'unknown':'no'},{mark:'另证'}]:
            with self.assertRaises(ValueError):self.sign(reject=reject)
        with self.assertRaises(ValueError):
            self.t.approve(self.second,reject={mark:'另证'},**{**spec(self.g,self.second,BASIS),'revision':'old'})
        self.assertTrue(self.row()['anchors'])
        self.t.approve(self.second,reject={mark:'引文仅用于归档，以本期批准件为准。'},**spec(self.g,self.second,'归档旧语句，不执行。'))
        self.assertEqual(self.row()['work'][0]['binding'],'dismissed')
        self.assertNotIn(key(self.second),self.t.children[key(self.first)])
    def test_access(self):
        self.g.x['actions'][key(self.first)]['shared']=False
        self.assertFalse([x for x in self.g.catalog52(GOAL,'next') if x['kind']=='draft'])
        p=next(x for x in self.g.catalog52(GOAL,'first') if x['kind']=='draft')
        with self.assertRaises(ValueError):
            self.t.proposal('next',GOAL,p,self.g.inspect_draft(self.first),'check')
    def test_scope(self):
        self.assertIsNone(self.capture(question='下周实际交付情况。'))
        t=self.capture()
        with self.assertRaises(ValueError):self.send(t,who='wrong')
        with self.assertRaises(ValueError):self.send(t,q='other')
        self.send(t)
        self.assertFalse(self.write(q='下月计划'))
    def test_different_reader(self):
        self.send()
        self.assertFalse(self.write(who='other'))
    def test_not_sent_no_trace(self):
        self.capture()
        self.assertFalse(self.write())
    def test_turn(self):
        self.send()
        self.assertFalse(self.write(turn='U'))
    def test_forgotten(self):
        self.send();self.t.forget('next')
        self.assertFalse(self.write())
    def test_tampered(self):
        a,b=self.capture()
        with self.assertRaises(ValueError):self.send((a,b+'extra'))
    def test_no_self_loop(self):
        self.send(self.capture(who='first'),who='first')
        write(self.g,self.first,'附注。'+BASIS,'first')
        self.assertFalse(self.t.link(self.first,'T'))
    def test_raw_requires_review(self):
        p=next(x for x in self.g.catalog52(GOAL,'next') if x['kind']=='draft')
        y=dict(id=p['id'],rev=p['rev'],kind_of_record='previous work',text=BASIS)
        token=self.t.proposal('next',GOAL,p,y,'open')
        self.send(token)
        self.assertEqual(self.write()[0]['mode'],'raw')
        with self.assertRaises(ValueError):self.sign([])
        self.sign()
        self.assertEqual(self.g.draft_state(self.row()),'verified')
    def test_raw_wrong(self):
        p=next(x for x in self.g.catalog52(GOAL,'next') if x['kind']=='draft')
        y=dict(id=p['id'],rev=p['rev'],kind_of_record='previous work',text='没有给过的原文')
        with self.assertRaises(ValueError):self.t.proposal('next',GOAL,p,y,'open')
    def test_retire_affected(self):
        self.send();self.write()
        self.g.retire_artifact(self.first)
        self.assertTrue(self.t.impact([key(self.first)]))
        self.assertFalse(self.t.impact([key(self.first)]))
        self.assertEqual(self.g.draft_state(self.row()),'changed')
        with self.assertRaises(ValueError):self.sign()
    def test_rewrite_before_delivery(self):
        t=self.capture()
        write(self.g,self.first,'已取消。','first')
        self.send(t);self.write()
        self.assertTrue(self.t.impact([key(self.first)]))
        with self.assertRaises(ValueError):self.sign()
    def test_append_and_clear(self):
        self.send();self.write()
        self.t.forget('next')
        item=self.write(' 新增未决项。',turn='U',mode='append')
        self.assertEqual(item[0]['binding'],'review')
        self.assertFalse(self.write('另一个内容。',turn='V'))
        self.assertFalse(self.t.children[key(self.first)])
    def test_alternative_and_recovery(self):
        self.send();self.write();self.sign()
        with Vault52() as v:
            root=v.commit(self.g)
            x=v.restore(root,audit=True);t=Lineage(x)
            x.publish('批准件.md',2,None,revoked=True)
            self.assertFalse(t.impact([key(self.first)]))
            self.assertEqual(x.draft_state(x.x['actions'][key(self.second)]),'verified')
            x.publish('另证.md',2,None,revoked=True)
            self.assertTrue(t.impact([key(self.first)]))
            self.assertNotEqual(x.draft_state(x.x['actions'][key(self.second)]),'verified')
    def test_move_and_omission(self):
        self.send();self.write();self.sign();self.t.forget('next')
        x=self.write('标题\n接手。'+BASIS,turn='U')
        self.assertEqual(x[0]['line'],2)
        with self.assertRaises(ValueError):self.sign([])
        self.sign()
        self.assertEqual(self.g.draft_state(self.row()),'verified')
        self.assertFalse(self.write('地点另行通知。',turn='V'))
    def test_line_number_without_moving_start(self):
        self.send();self.write();self.sign();self.t.forget('next')
        x=self.write('接\n。'+BASIS,turn='U')
        self.assertEqual((x[0]['location'][0],x[0]['line']),(3,2))
    def test_multiple_quotes(self):
        self.send();self.write();self.t.forget('next')
        x=self.write(BASIS+'\n注。'+BASIS,turn='U')[0]
        self.assertEqual([z[2] for z in x['locations']],[1,2])
        self.assertEqual(x['occurrences'],2)
        self.assertFalse(x['truncated'])
        with self.assertRaises(ValueError):self.sign([])
    def test_many_quotes(self):
        self.send()
        x=self.write((BASIS+'\n')*65)[0]
        self.assertEqual(len(x['locations']),32)
        self.assertEqual(x['occurrences'],65)
        self.assertTrue(x['truncated'])
        self.assertNotEqual(self.g.draft_state(self.row()),'verified')
    def test_content_precedes_reader(self):
        self.write(turn='U')
        self.send()
        v=self.write('无关的附注',mode='append')[0]
        self.assertEqual(v['binding'],'observed')
        self.assertTrue(v['pre_existing'])
        self.g.retire_artifact(self.first)
        self.assertFalse(self.t.impact([key(self.first)]))
    def test_existing_copy_and_new_copy(self):
        self.write(turn='U');self.send()
        v=self.write(BASIS,mode='append')[0]
        self.assertEqual(v['binding'],'review')
        self.assertEqual(v['occurrences'],2)
    def test_stable_not_overwritten(self):
        self.send();self.write();self.sign()
        self.g.publish('说明.md',1,'请交回图书。')
        self.assertFalse(self.t.impact([key(self.first)]))
        self.assertEqual(self.g.draft_state(self.row()),'verified')
if __name__=='__main__':unittest.main()
