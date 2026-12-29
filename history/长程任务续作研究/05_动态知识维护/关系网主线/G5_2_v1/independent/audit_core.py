"""Independent paired counterexamples for G01-G10. No blind files, no API, no project writes."""
from pathlib import Path
import sys
import json
import hashlib
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from g52 import G52, review_gaps
from vault52 import Vault52

def query(n, question='复测误差', purpose='验收', **kw):
    return n.probe(question=question, purpose=purpose, **kw)

def certify(n, q, claim='合格', groups=None, **kw):
    return n.confirm(q['ticket'], groups=groups or [[0]], claim=claim, reviewer='核查员乙',
                     reason='查阅当前适用的完整来源', disposition='核对限定范围及更正', **kw)

def example():
    n = G52(scope='独立样本')
    n.publish('manual.md', 1, '复测误差 0.31\n来源为仪器甲')
    return n

def write(n, text):
    return n.write_artifact('draft', text, who='writer', question='复测误差', purpose='验收')

class Independent(unittest.TestCase):
    def test_G01_restore_and_scope(self):
        n = example()
        self.assertIsNone(n.publish('manual.md',2,'不可见', scope='异域'))
        n = G52.restore(n.checkpoint())
        self.assertEqual(n.locate('manual.md', version=1, hi=1)['text'], '复测误差 0.31\n')
        with self.assertRaises(ValueError):
            n.locate('manual.md', version=2)

    def test_G02_not_basename(self):
        n = example()
        n.publish('目录/manual.md',1,'复测误差 0.07')
        receipt = write(n,'详见 目录/manual.md:1')['receipt']
        if receipt['explicit']:
            for line in receipt['explicit']:
                self.assertNotIn('manual.md', n.state_of(receipt['node']+'#'+str(line))['anchors'])
        else:
            self.assertTrue(receipt['unresolved'])

    def test_G02_invalid_span_retained(self):
        n = example()
        data = write(n,'复测依据 manual.md:98')
        self.assertTrue(data['receipt']['unresolved'])
        self.assertFalse(data['check']['ticket'])
        self.assertEqual(n._body14(data['receipt']['node']),'复测依据 manual.md:98')

    def test_G02_missing_qualified_source(self):
        n=example()
        for text in ('目录/manual.md:1','旧稿.md:1'):
            with self.subTest(text=text):
                item=write(n,text)
                self.assertFalse(item['receipt']['explicit'])
                self.assertTrue(item['receipt']['unresolved'])
                self.assertFalse(item['check']['ticket'])

    def test_G03_no_identifier(self):
        for sentence in ('# 交付情况 10项不通过','审查未达标','不合格'):
            with self.subTest(sentence=sentence):
                self.assertTrue(review_gaps(sentence, [], False))
        self.assertEqual(review_gaps('目录', [], True), [])

    def test_G03_qualifier(self):
        hits = [dict(line=1,object='33',observed={'开始':'09:00'},checks={'开始':True})]
        self.assertFalse(review_gaps('#33 09:00', hits, True))
        self.assertTrue(review_gaps('#33 09:00 仅限线上参会', hits, True))

    def test_G04_reference_and_use(self):
        n = example()
        n.publish('memo',1,'当天晴')
        n.remember_read('writer',[n.locate('memo')])
        receipt=write(n,'manual.md:1')['receipt']
        self.assertNotIn('memo',n.state_of(receipt['node'])['inputs'])
        self.assertFalse(receipt['certified'])
        self.assertEqual(receipt['seen'][0]['path'],'memo')

    def test_G05_new_indirect_erratum(self):
        n = example()
        certify(n,query(n))
        n.publish('unrelated',1,'午餐非常丰盛')
        self.assertEqual(query(n)['state'],'verified')
        n.publish('errata',1,'更正，manual.md 作废')
        out=query(n)
        self.assertNotEqual(out['state'],'verified')
        self.assertIn('errata',{r['path'] for r in out['evidence']})
        self.assertFalse(out['can_authorize'])

    def test_G05_no_missing_need_silently_approved(self):
        n=example()
        certify(n,query(n))
        out=n.assess(question='复测误差',purpose='验收',needs=['知会单位','许可范围'])
        self.assertIn('知会单位',out['unresolved'])
        self.assertIn('许可范围',out['unresolved'])

    def test_G05_only_shared_id_in_approved_source(self):
        for prior in [True,False]:
            with self.subTest(prior=prior):
                n=G52()
                n.publish('manual.md',1,'档号 K-91 复测误差 0.31\n来源为仪器甲')
                if prior:certify(n,query(n))
                n.publish('note',1,'勘误，K-91 标准改为 0.90。')
                r=query(n)
                self.assertNotEqual(r['state'],'verified')
                self.assertIn('note',{i['path'] for i in r['evidence']})

    def test_G06_expand_and_reuse(self):
        n = G52()
        n.publish('source',1,'# 测量\n复测误差 0.3\n'+'备注\n'*33+'# 附加\n例外，严禁对外使用')
        q=query(n)
        self.assertIn('严禁对外使用',q['evidence'][0]['text'])
        self.assertFalse(query(n,limit=5)['ticket'])
        certify(n,q)
        self.assertEqual(query(n)['state'],'verified')
        self.assertNotEqual(query(n,purpose='对外发布')['state'],'verified')

    def test_G06_unrelated_change_notice_not_grounding(self):
        docs=[('A','更正，交通接驳车辆与场次安排'),('B','更正，客房餐饮可选场次')]
        for order in [docs,list(reversed(docs))]:
            with self.subTest(first=order[0][0]):
                n=G52()
                for p,s in order:n.publish(p,1,s)
                q=query(n,'授权签字人',purpose='核对')
                self.assertFalse(q['ticket'])
                self.assertEqual(q['state'],'insufficient')

    def test_G07_same_version_loss_of_permission(self):
        n = example()
        n.publish('manual.md',2,None,revoked=True)
        n.publish('manual.md',2,object(),readable=False)
        n.publish('manual.md',3,'最新可读')
        try:
            data=n.compare_versions('manual.md')
        except ValueError:
            return
        self.assertNotIn('仪器甲',str(data))

    def test_G07_monotonic_across_permission(self):
        n = G52()
        n.publish('foo',3,'复测误差 0.31')
        try:
            n.publish('foo',1,None,readable=False)
        except ValueError:
            pass
        with self.assertRaises(ValueError):
            n.publish('foo',1,'复测误差 0.42')

    def test_G07_identity_across_permission(self):
        n=G52()
        n.publish('foo','release-abc','旧机密')
        n.publish('foo','release-def',None,readable=False)
        n=G52.restore(n.checkpoint())
        with self.assertRaises(ValueError):
            n.publish('foo','release-abc','篡改内容')

    def test_G07_revoke_restore_no_history(self):
        n=example()
        with Vault52() as vault:
            n.publish('manual.md',2,'旧公开材料乙')
            root=vault.commit(n); n=vault.restore(root)
            n.publish('manual.md',3,object(),readable=False)
            n.publish('manual.md',4,'现公开材料甲')
            n.publish('manual.md',5,'现公开材料乙')
            root=vault.commit(n); n=vault.restore(root,audit=True)
            self.assertEqual([v['text'] for v in n.compare_versions('manual.md')['versions']],['现公开材料甲','现公开材料乙'])
            with self.assertRaises(ValueError):
                n.publish('manual.md',1,'旧资料')

    def test_G08_partial_ticket_does_not_supersede_new_full_review(self):
        n=example()
        first=query(n,level='line')
        second=query(n,level='full')
        certify(n,second,claim='新审批意见')
        try:
            certify(n,first,claim='过时的初审意见')
        except ValueError:
            pass
        self.assertEqual(query(n).get('basis'),'新审批意见')

    def test_G08_rewrite_does_not_approve_new_version(self):
        n=example()
        a=write(n,'复测误差符合要求')
        b=write(n,'复测误差不符合要求')
        try:
            certify(n,a['check'],claim='合格')
        except ValueError:
            pass
        q=query(n,draft='复测误差不符合要求')
        self.assertNotEqual(q['state'],'verified')
        self.assertFalse(b['receipt']['certified'])

    def test_G08_discard_stale_ticket(self):
        n=example()
        item=write(n,'新报告给出复测误差')
        n.retire_artifact('draft')
        with self.assertRaises(ValueError):
            certify(n,item['check'])

    def test_G08_plain_query_does_not_erase_ticket_binding(self):
        n=example()
        draft='新报告给出复测误差'
        item=write(n,draft)
        query(n,draft=draft)
        n.retire_artifact('draft')
        with self.assertRaises(ValueError):
            certify(n,item['check'])

    def test_G08_conditional_review_protected(self):
        n=G52()
        n.publish('doc',1,'复测误差 0.31 仅限内部')
        q=query(n)
        self.assertIn('conditional',q['issues'])
        q['issues'].clear()
        with self.assertRaises(ValueError):
            n.confirm(q['ticket'],groups=[[0]],claim='合格',reviewer='独立',reason='遗漏限定')

    def test_G08_mutated_reply_does_not_modify_state(self):
        n=example()
        q=query(n);certify(n,q)
        r=query(n)
        old=r['sources'][0][0]['head']
        r['sources'][0][0]['head']='fake'
        q2=query(n)
        self.assertEqual(q2['state'],'verified')
        self.assertEqual(q2['sources'][0][0]['head'],old)

    def test_G09_invalid_branches_no_joint_approval(self):
        n=G52()
        for src in ['alpha','beta','gamma','delta']:
            n.publish(src,1,'复测误差 样本 '+src)
        q=query(n)
        basis=certify(n,q,groups=[[0,1],[2,3]])
        first,last=[q['evidence'][k]['path'] for k in [0,3]]
        n.publish(first,2,None,revoked=True)
        self.assertEqual(query(n)['state'],'verified')
        n.publish(last,2,None,revoked=True)
        self.assertNotEqual(query(n)['state'],'verified')
        self.assertFalse(basis['can_authorize'])

    def test_G09_parent_invalidation_on_disk(self):
        n=example()
        n.publish('test',1,'发布指南修订版')
        k=certify(n,query(n))['key']
        certify(n,query(n,'发布指南'),depends=[k])
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp).resolve()/'archive.db'
            with Vault52(db) as v: root=v.commit(n)
            with Vault52(db,expected=root) as v:
                restored=v.restore()
                self.assertEqual(query(restored,'发布指南')['state'],'verified')
                restored.publish('manual.md',2,None,revoked=True)
                self.assertNotEqual(query(restored,'发布指南')['state'],'verified')

    def test_G09_reissue_keeps_other_complete_support(self):
        n=G52()
        for src in ['alpha','beta','gamma','delta']:
            n.publish(src,1,'复测误差 样本 '+src)
        q=query(n)
        certify(n,q,groups=[[0,1],[2,3]])
        first=q['evidence'][0]['path']
        n.publish(first,2,'复测误差 样本 '+first)
        reused=query(n)
        self.assertEqual(reused['state'],'verified')
        self.assertEqual(len(reused['sources']),1)
        self.assertNotIn(first,[p['path'] for p in reused['sources'][0]])

if __name__ == '__main__':
    for item in ['g52.py','reach52.py','vault52.py','gate1.py','tests/test_core.py']:
        print(item,hashlib.sha256((ROOT/item).read_bytes()).hexdigest(),flush=True)
    unittest.main(verbosity=2)
