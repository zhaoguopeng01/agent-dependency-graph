from pathlib import Path
import unittest,tempfile,sys,os,json,datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from g52 import G52,fp,G51
from vault52 import Vault52
from text51 import memo
class Core(unittest.TestCase):
    def setUp(self):self.n=G52(scope='P')
    def ask(self,question='压测时延',purpose='审查',**kw):
        return self.n.probe(question=question,purpose=purpose,**kw)
    def certify(self,q,groups=None,**kw):
        return self.n.confirm(q['ticket'],groups=groups or [[0]],claim='已核查 A',reason='已核对本期原始记录',
                reviewer='review-lab',disposition='限定当前项目',**kw)
    def test_empty_partial_and_covered(self):
        n=self.n;n.file('sheet','ID\t开始\n33\t09:00')
        n.publish_table('M',1,'sheet',key='ID',fields=['开始'],complete=True)
        def run(s):
            n.record_edit('bulletin',dict(file='bulletin',mode='set',text=s),scope='M',decoder=memo)
            return n.next_checks('派单')
        self.assertIn('bulletin',run('今日的活动仅限线上报名人员。')['object_pending'])
        self.assertIn('bulletin',run('#33 09:00 仅限线上报名')['coverage_gaps'])
        self.assertFalse(run('#33 09:00')['coverage_gaps'])
        self.assertFalse(run('目录')['coverage_gaps'])
        self.assertIn('bulletin',run('#33 09:00\n须先完成备案。')['coverage_gaps'])
        def crash(line):raise TypeError('parse failure')
        with self.assertRaises(TypeError):
            n.record_edit('bulletin',dict(file='bulletin',mode='set',text='#33 09:00'),scope='M',decoder=crash)
        self.assertTrue(n.next_checks('派单')['object_pending'])
    def test_no_edge(self):
        n=self.n;n.publish('旧档',1,'压测时延为10秒。')
        q=self.ask();self.certify(q)
        self.assertEqual(self.ask()['state'],'verified')
        n.publish('另一个对象',1,'下次活动确认为下午5点。')
        self.assertEqual(self.ask()['meter']['reads'],0)
        n.publish('异名附件',1,'更正，压测的时延改为20秒，仅供本次使用。')
        q=self.ask()
        self.assertIn('potential-conflict',q['issues'])
        self.assertEqual({x['path'] for x in q['evidence']},{'旧档','异名附件'})
        self.assertFalse(q['can_authorize'])
        n.publish('异名附件',2,'现在压测时延固定为3秒。')
        with self.assertRaises(ValueError):self.certify(q)
        self.assertTrue(n.compare_versions('异名附件')['versions'][0]['historical'])
        self.assertTrue(n.compare_versions('异名附件',limit=2)['over'])
    def test_alternatives_and_scope(self):
        n=self.n
        for p in 'abcd':n.publish(p,1,'压测时延 '+p)
        q=self.ask();self.certify(q,[[0,1],[2,3]])
        a,c=(q['evidence'][i]['path'] for i in [0,2])
        self.assertNotEqual(self.ask(purpose='发布')['state'],'verified')
        self.assertEqual(self.ask()['state'],'verified')
        n.publish(a,2,None,revoked=True)
        self.assertEqual(len(self.ask()['sources']),1)
        n.publish(c,2,None,revoked=True)
        self.assertNotEqual(self.ask()['state'],'verified')
        n.publish(a,3,'压测时延 '+a)
        self.assertNotEqual(self.ask()['state'],'verified')
    def test_qualified_and_budget(self):
        self.n.publish('notice',1,'# 范围\n压测时延 3 ms\n# 附注\n'+('...\n'*16)+'例外，仅限内部。\n')
        q=self.ask()
        self.assertEqual(q['evidence'][0]['mode'],'full')
        self.assertIn('例外',q['evidence'][0]['text'])
        self.assertFalse(self.ask(level='line')['ticket'])
        small=self.ask(limit=6)
        self.assertFalse(small['ticket']);self.assertEqual(small['meter']['range_bytes'],0)
        self.assertFalse(self.ask(required=['missing'])['ticket'])
        with self.assertRaises(ValueError):
            self.n.confirm(q['ticket'],groups=[[0]],claim='ok',reviewer='x',reason='ignored exception')
    def test_scope_permission_and_ticket(self):
        n=self.n
        self.assertIsNone(n.publish('公开',1,'私密',scope='Q'))
        self.assertIsNone(n.publish('公开',1,object(),readable=False))
        self.assertEqual(self.ask()['state'],'insufficient')
        n.publish('公开',1,'压测时延')
        q=self.ask()
        n.publish('公开',2,object(),readable=False)
        self.assertEqual(self.ask()['evidence'],[])
        with self.assertRaises(ValueError):self.certify(q)
        with self.assertRaises(ValueError):n.locate('公开')
        n.publish('公开',3,'压测时延补充')
        with self.assertRaises(ValueError):n.compare_versions('公开')
        with self.assertRaises(ValueError):n.publish('公开',1,'压测时延')
        with self.assertRaises(ValueError):n.publish('../escape',1,'x')
    def test_review_renewal(self):
        n=self.n;n.publish('A.txt',1,'压测时延')
        q=self.ask();self.certify(q)
        self.assertEqual(self.ask()['state'],'verified')
        n.publish('A.txt',2,'压测时延')
        self.assertNotEqual(self.ask()['state'],'verified')
        self.certify(self.ask())
        self.assertEqual(self.ask()['state'],'verified')
        self.assertFalse(self.ask()['can_authorize'])
    def test_coverage_without_edges(self):
        n=self.n;n.publish('first',1,'压测时延')
        a=n.assess(purpose='审批',question='压测时延',needs=['授权签字人'])
        self.assertEqual(a['checks'][1]['result']['state'],'insufficient')
        self.assertIn('授权签字人',a['unresolved'])
    def test_edits_reads(self):
        n=self.n;n.publish('s.md',1,'压测时延\n失败为20秒。\n');n.publish('side',1,'背景说明')
        n.remember_read('a',[n.locate('side')])
        def write(s,mode='set',**kw):return n.write_artifact('R',s,who='a',question='压测时延',purpose='内部',mode=mode,**kw)['receipt']
        one=write('依据 s.md:1\n')
        self.assertTrue(one['explicit'])
        self.assertNotIn('side',n.state_of(one['node'])['inputs'])
        self.assertEqual(one['seen'][0]['path'],'side')
        two=write('第二行\n','append')
        self.assertEqual(two['base'],one['version'])
        three=write('第一行\n')
        self.assertIsNone(three['base'])
        self.assertEqual(len(n.x['trail']),3)
        n.retire_artifact('R')
        self.assertNotIn(three['node'],n._current14)
    def test_stale_ancestry(self):
        n=self.n;n.publish('first',1,'压测时延');n.publish('second',1,'场地名称')
        k=self.certify(self.ask())['key']
        q=self.ask('场地名称')
        self.certify(q,depends=[k])
        self.assertEqual(self.ask('场地名称')['state'],'verified')
        n.publish('errata',1,'更正压测时延')
        self.assertNotEqual(self.ask('场地名称')['state'],'verified')
    def test_file_cold(self):
        n=self.n;body='甲😋\r\n报价 "abc"\n压测时延接近零\n'+'逐段\n'*300
        n.publish('α.txt',1,body)
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp).resolve()/'state.sqlite'
            with Vault52(db) as v:root=v.commit(n)
            with self.assertRaises(ValueError):Vault52(db,expected='bad')
            with Vault52(db,expected=root) as v:
                n=v.restore()
                q=n.probe(question='压测时延',purpose='对照')
                self.assertLess(q['meter']['range_bytes'],len(body.encode())//10)
                self.assertEqual(q['evidence'][0]['text'],'压测时延接近零\n')
                self.assertEqual(n.locate('α.txt',lo=1,hi=1)['text'],'甲😋\r\n')
                self.assertEqual(n.locate('α.txt',lo=2,hi=2)['text'],'报价 "abc"\n')
                stale=v.restore()
                n.publish('α.txt',2,'时延降为零');new=v.commit(n)
                with self.assertRaises(ValueError):v.commit(stale)
                self.assertEqual(v.restore(new,audit=True).checkpoint(),n.checkpoint())
                v.db.execute('UPDATE blobs SET body=? WHERE h=?',(b'"corrupt"',fp('时延降为零')))
                with self.assertRaises(ValueError):v.restore(new).locate('α.txt')
                with self.assertRaises(ValueError):v.restore(new,audit=True)
    def test_open_prose(self):
        n=self.n
        n.publish('study1',1,'# 试验\n采用旧流程。\n第一期的检索数量为12。')
        n.publish('change',1,'# 事件\n修订：检索数量仅限后续任务，前提为试用期内。')
        q=self.ask('检索数量',draft='后续继续用检索数量12。')
        self.assertIn('potential-conflict',q['issues'])
        self.assertFalse(q['can_authorize'])
        self.assertIn('change',{e['path'] for e in q['evidence']})
if __name__=='__main__':unittest.main(verbosity=2)

