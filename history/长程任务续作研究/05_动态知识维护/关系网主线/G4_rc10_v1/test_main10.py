import unittest
from graph10 import *
from integrated10 import sample,desk,historical
from test_graph9 import row,doc
from retrieval_s import Desk
from route10 import Index
from test_edges10 import sem
from packet10 import review_packet

class Main(unittest.TestCase):
    def test_original_and_stale(self):
        n,s,p=sample(2)
        self.assertEqual(s.rebuild(),s.plan['tasks'][0])
        u=n.prepare(s.z,2)
        with self.assertRaises(ValueError):u.read_page(1,s.page_id(1))
        with self.assertRaises(ValueError):u.read_page(2,u.page_id(1))
        self.assertTrue(s.read_page(1,s.page_id(1),s.ids,limit=1)['pending'])
        s.views[0]['text']+='.'
        with self.assertRaises(ValueError):n.review(s,p)
        s.z.db[s.z.new[0]]['body']+=' changed'
        with self.assertRaises(ValueError):n.prepare(s.z)
        with self.assertRaises(ValueError):s.rebuild()
    def test_missing_original(self):
        n,s,p=sample(6)
        s.z.db.pop(next(iter(s.z.old)))
        with self.assertRaises(ValueError):n.prepare(s.z)
    def test_unseen(self):
        n,s,p=sample(6)
        k=next(k for k in n.g.table if k not in s.rows and n.g.table[k]['state']=='valid')
        r=next(i for i in sum(p,[]) if i['state']=='valid' and not i['requires'])
        s=n.prepare(s.z)
        changed=dict(r,key=k,scope=n.g.table[k]['scope'])
        self.assertIn(k,n.review(s,[[changed]])['unseen_or_invalid'])
        self.assertFalse(n.apply(s,[[changed]])['applied'])
        with self.assertRaises(ValueError):n.commit_pending(s,[[changed]])
        for a in [dict(changed,reads={}),dict(changed,requires=[['a','a']])]:
            with self.assertRaises(ValueError):n.review(s,[[a]])
    def test_hidden_peer(self):
        n,s,p=sample(2)
        r=dict(p[0][0],requires=[['peer']])
        bad=dict(r,key='peer',evidence=['nope'],requires=[['other']])
        self.assertIn(r['key'],n.review(s,[[r,bad],[],[]])['unseen_or_invalid'])
        peer=dict(p[0][0],key='peer',requires=[])
        for pages in [[[r],[peer],[]],[[r,dict(peer,requires=[[r['key']]])],[],[]]]:
            self.assertIn(r['key'],n.review(s,pages)['unseen_or_invalid'])
        self.assertTrue(n.review(s,p,limit=1)['unseen_or_invalid'])
    def test_review_and_expiry(self):
        n,s,p=sample(2);s=n.prepare(s.z)
        r=next(a for a in sum(p,[]) if a['state']=='valid' and a['key'] in n.g.table)
        j=n.apply(s,[[r]])
        self.assertFalse(j['applied'])
        q=j['requests'][r['key']]
        ruling=dict(key=q['key'],decision='supported',reviewer='fixture only',reason='binding unit check',
                    batch=j['review']['ticket'],ticket=q['ticket'],notices=q['notices'])
        with self.assertRaises(ValueError):n.apply(s,[[dict(r,text=r['text']+'#')]],reviewed=[ruling])
        self.assertTrue(n.apply(s,[[r]],reviewed=[ruling])['applied'])
        with self.assertRaises(ValueError):n.apply(s,[[r]],reviewed=[ruling])
    def test_isolated(self):
        for t,want in [(2,21),(6,5)]:
            n,s,p=sample(t);prior=deepcopy(n.g.table)
            res=n.commit_pending(s,p)
            self.assertEqual(len(res['held']),want)
            for k in res['held']:
                self.assertEqual('pending',n.g.table[k]['state'])
                self.assertFalse(n.g.resolve(k,'local')['use'])
                if k in prior:self.assertEqual(prior[k]['text'],n.g.table[k]['text'])
            self.assertEqual(n.g.table,Guard10.restore(n.g.snapshot()).table)
            diff={k for k in prior if k not in res['held'] and n.g.table[k]!=prior[k]}
            self.assertEqual(diff,{'Mag075741/首夜i','Mag080604/首夜i','Magellan/首夜初查'} if t==2 else set())
            for k in diff:
                self.assertEqual(n.g.resolve(k,'local')['action_review'],['36272'])
                self.assertEqual(n.g.table[k],dict(prior[k],use=''))
    def test_empty_tick(self):
        n=Network10()
        d=dict(doc('d'),utc='2024-01-01')
        n.g.advance('2024-01-01',[d],{'a':row('a',until='2024-01-02')},{})
        z=Desk(2,[d],[],'2024-01-02',{},'')
        self.assertIsNone(n.prepare(z))
        n.tick(z)
        self.assertEqual(n.g.table['a']['state'],'revoked')
        with self.assertRaises(ValueError):n.tick(z)
    def test_index_incremental(self):
        n=Network10()
        n.g.advance('01',[doc('d')],{k:row(k) for k in 'abc'},{})
        i=Index();i.sync(n.g)
        n.g.advance('02',[],{'a':row('a','revoked')},{})
        i.sync(n.g);self.assertEqual(i.counts['indexed'],4)
        with self.assertRaises(ValueError):n.g.advance('03',[],{'b':row('b',pins={'d':[55]})},{})
        i.sync(n.g);self.assertEqual(i.counts['indexed'],4)
        n.g=Guard10.restore(n.g.snapshot());i.sync(n.g)
        self.assertEqual(i.counts['indexed'],3)
    def test_named(self):
        n=Network10();n.g.advance('01',[doc('d')],{'A':row('A',text='早期结果。'),'B':row('B',text='本轮数据。')},{})
        x=n.observe_raw('file','01','A：早期结果。B：本轮数据。C：依据A和B执行。',epoch='1')
        self.assertTrue(n.impacts(['A']))
        self.assertTrue(all(not h['can_authorize'] for h in n.impacts(['A'])))
        n.observe_raw('file','01','A：早期结果。B：本轮数据。C：C基于A而非B。',epoch='2')
        self.assertFalse(n.impacts(['B']))
        self.assertNotIn('C',n.g.table)
    def test_no_transitive_activation(self):
        n=Network10();n.g.advance('01',[doc('d')],{k:row(k) for k in 'ABC'},{})
        x=[('A','前期样本。',True),('B','依据A执行。',True),('C','依据B执行。',True)]
        n.observe('file','01',x,bindings={k:k for k in 'ABC'})
        self.assertEqual({r['target'] for r in n.impacts(['A'])},{'B'})
        self.assertEqual(n.g.affected(keys=['A']),{'A'})
    def test_alert_unresolved(self):
        n=Network10();n.g.advance('01',[],{},{})
        x=[('A','有效样本。',True),('C','完成输出。',True)]
        n.observe('report','01',x,bound_receipt([('A',x[0][1],0),('C',x[1][1],1)],[sem()]),'r')
        y=n.observe('report','01',x+[('B','另有地址。',True)])
        self.assertTrue(y['history'])
        n.observe('report','01',[x[1]])
        self.assertTrue(n.backlog)
        last=n.observe('report','01',[x[1],('D','第三次更新。',True)])
        key=next(iter(n.backlog))
        with self.assertRaises(ValueError):n.close_alert(key,y['stamp'],'fixture','fixture')
        n.close_alert(key,last['stamp'],'fixture','fixture')
        self.assertIn(key,n.closed)
    def test_recovery(self):
        n,s,p=sample(6)
        k=next(iter(n.g.table))
        parts=[('A','样本有变。',True),('C','暂存结果。',True)]
        sem0=bound_receipt([('A',parts[0][1],0),('C',parts[1][1],1)],[sem()])
        n.observe('work',n.g.epoch,parts,sem0,'r',{'A':k})
        n.observe('file',n.g.epoch,parts,sem0,'r',{'A':k})
        n.observe('file',n.g.epoch,[parts[0]])
        snap=n.checkpoint()
        h=Network10.restore(snap)
        self.assertTrue(h.backlog)
        self.assertEqual(n.impacts([k]),h.impacts([k]))
        self.assertEqual(n.g.due(),h.g.due())
        self.assertEqual(n.d.posts,h.d.posts)
        self.assertEqual(n.checkpoint(),h.checkpoint())
        snap['data']['active']['work']['parts'][0][1]='replaced'
        with self.assertRaises(ValueError):Network10.restore(snap)
