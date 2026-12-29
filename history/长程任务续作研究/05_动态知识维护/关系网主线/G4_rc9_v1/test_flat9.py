"""Tests for the independent flat ledger. No submitted historical response is altered."""
import json
import unittest
from copy import deepcopy

from flat9 import Flat9, PAGE, OPEN, tokens
from retrieval_s import Desk
from query9 import Delivery9


def doc(name, t, text):
    return dict(id=name, utc=f'2025-03-{t:02d}T01:00:00Z', title='实验更新', body=text)


def desk(t, docs):
    day=f'2025-03-{t:02d}'
    return Desk(t,docs,[x['id'] for x in docs if x['utc'][:10]==day],day,{},'查证当前结果')


def row(key, source='10001', state='valid', **extra):
    return dict(key=key,scope='试验组',text='测量甲',use='按当前范围用',state=state,
                evidence=[source+':1'],**extra)


class Tests(unittest.TestCase):
    def setUp(self):
        self.f=Flat9()
        self.docs=[doc('10001',1,'北区 原值'),doc('10002',1,'南区 原值')]
        self.z=desk(1,self.docs)
        self.f.advance(self.z,dict(changes=[row('北区/测量'),row('南区/测量','10002')]),
                       {'10001':None,'10002':None})

    def test_slim_plan_by_object_and_source(self):
        for text in ('北区更正','更正原件 10001'):
            follow=desk(2,self.docs+[doc('10003',2,text)])
            p=self.f.plan(follow)
            self.assertEqual(p['keys'],['北区/测量'])
            self.assertNotIn('requires',str(p['schema']))
            self.assertEqual(p['sources']['10001'],[1])
            self.assertIn('10003',p['sources'])
            self.assertNotIn('10002',p['sources'])
            self.assertEqual(self.f.epoch,self.z.epoch)

    def test_revoke_one_not_all_no_aliasing(self):
        follow=desk(2,self.docs+[doc('10003',2,'北区撤回 10001')])
        before=deepcopy(self.f.table)
        update=row('北区/测量','10003','revoked')
        r=self.f.advance(follow,{'changes':[update]},{'10003':None})
        self.assertEqual(r['changed'],['北区/测量'])
        self.assertEqual(self.f.table['南区/测量'],before['南区/测量'])
        self.assertEqual(self.f.table['北区/测量']['state'],'revoked')
        self.assertEqual(self.f.versions['北区/测量'][0][1],before['北区/测量'])
        self.assertEqual(len(self.f.versions['北区/测量']),2)
        self.assertNotIn('北区/测量',self.f.by_source['10001'])
        update['evidence'].clear()
        self.assertTrue(self.f.table['北区/测量']['evidence'])

    def test_empty_idempotent_and_budget(self):
        empty=desk(2,self.docs)
        p=self.f.plan(empty)
        self.assertEqual(p['prompt'],'')
        self.assertEqual(self.f.extract(p,None),({'changes':[]},'',False))
        snapshot=deepcopy(self.f.table)
        self.assertEqual(self.f.advance(empty,dict(changes=[]),{})['changed'],[])
        self.assertEqual(self.f.table,snapshot)
        follow=desk(3,self.docs+[doc('10003',3,'北区复查')])
        q=self.f.plan(follow)
        too_small=type('Meter',(),{'left':48000})()
        self.assertEqual(self.f.extract(q,too_small),({'changes':[]},'',True))
        self.f.advance(follow,dict(changes=[row('北区/测量')]),{'10001':None})
        self.assertEqual(len(self.f.versions['北区/测量']),1)

    def test_current_conditions_discarded(self):
        follow=desk(2,self.docs+[doc('10003',2,'补记测量')])
        updates=[row('C','10003',requires=[['北区/测量']]),
                 row('D','10003',requires=[['missing']]),
                 row('E','10003',requires=[['missing'],['南区/测量']]),
                 row('loop','10003',requires=[['loop']])]
        self.f.advance(follow,dict(changes=updates),{'10003':None})
        self.assertEqual([self.f.table[k]['state'] for k in ('C','D','E','loop')],
                         ['valid','pending','valid','pending'])
        self.assertNotIn('requires',json.dumps(self.f.versions))
        self.assertFalse(hasattr(self.f,'rules'))
        later=desk(3,list(follow.db.values())+[doc('10004',3,'北区撤回')])
        self.f.advance(later,dict(changes=[row('北区/测量','10004','revoked')]),{'10004':None})
        self.assertEqual(self.f.table['C']['state'],'valid')  # no automatic persistent cascade

    def test_missing_invalid_and_future(self):
        follow=desk(2,self.docs+[doc('10003',2,'新增')])
        self.f.advance(follow,dict(changes=[row('new','10003'),row('北区/测量','10001')]),{})
        self.assertEqual(self.f.table['new']['state'],'pending')
        self.assertEqual(self.f.table['北区/测量']['state'],'valid')
        with self.assertRaises(ValueError):
            self.f.plan(self.z)
        with self.assertRaises(ValueError):
            self.f.plan(desk(3,list(follow.db.values())+[doc('10004',4,'未来')]))
        altered=deepcopy(list(follow.db.values()))
        altered[0]['body']='静默改写'
        with self.assertRaises(ValueError):
            self.f.plan(desk(3,altered))

    def test_six_frozen_responses(self):
        from lifecycle9 import desk as archived, accepted, tag, history
        f=Flat9()
        d=Delivery9()
        totals=[]
        for t in range(1,7):
            z,area,_=archived(t)
            p=f.plan(area)
            self.assertNotIn('requires',json.dumps(p['schema']))
            self.assertLessEqual(tokens(area.render(p['sources'])),OPEN)
            raw,access=accepted(t)
            result=f.advance(z,raw,access)
            packet=d.query(area,f.table,{},set(result['changed']),area.words)
            self.assertLessEqual(tokens(packet['packet']),OPEN)
            self.assertTrue(set(packet['shown'])<=z.db.keys())
            if t==2:
                self.assertFalse(result['changed'])
            d.bind(tag(t),history(t+1,'G')[tag(t)],f.table)
            totals.append(len(f.table))
        self.assertEqual(totals,[16,16,37,58,74,86])
        self.assertNotIn('requires',json.dumps(f.table))


if __name__=='__main__':
    unittest.main()
