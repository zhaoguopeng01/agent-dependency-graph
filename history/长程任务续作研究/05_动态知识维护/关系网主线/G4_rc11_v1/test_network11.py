from network11 import *
from checklayout11 import fixture,answers
from test_graph9 import row,doc
from copy import deepcopy
import unittest

def setup(t=2):
    n,z=fixture(t)
    graph=Network11(n.g,n.d)
    return graph,z,graph.prepare(z,3),answers(t)

def text():
    n=Network11()
    n.g.advance('01',[doc('d')],{k:row(k) for k in ('a','b')},{})
    p=[('a','前一项依据。',True),('b','第二项建议。',True)]
    return n,p
def direction(a='a',b='b',kind='支撑'):
    return dict(src=a,dst=b,kind=kind,basis='原文')
def extract(n,p,pairs,label='one'):
    return n.extract('doc','01',p,[candidate_receipt(p,pairs,label)],bindings={'a':'a','b':'b'})

class Verify(unittest.TestCase):
    def test_dropped_evidence(self):
        for t in (2,6):
            n,z,s,p=setup(t);r=n.review_read(s,p)
            i=next(iter(r['view']));loc=(r['view'][i] or [1])[0]-1
            z.s._lines[i][loc]='unreliable display'
            for method in [lambda:n.review_read(s,p),lambda:n.prepare(z,3),lambda:n.commit_pending(s,p)]:
                with self.assertRaises(ValueError):method()
    def test_index_drift(self):
        n,z,s,p=setup();z.ids[z.new[0]].add('drift')
        with self.assertRaises(ValueError):n.review(s,p)
    def test_over_budget(self):
        n,z,s,p=setup();q=n.review_read(s,p)
        blocked=n.review_read(s,p,q['needed']-1)
        self.assertTrue(blocked['over'] and set(blocked['held'])<=set(blocked['unresolved']))
        self.assertEqual(blocked['text'],'')
        self.assertFalse(n.apply(s,p)['applied'])
    def test_retraction_and_return(self):
        n,p=text();before=n.g.snapshot()
        extract(n,p,[direction()])
        self.assertEqual(n.discrepancy_read('doc')['count'],0)
        extract(n,p,[],'two')
        d=n.discrepancy_read('doc')
        self.assertEqual(d['count'],1)
        self.assertFalse(d['can_authorize'])
        self.assertEqual(n.discrepancy_read('doc',0)['text'],'')
        prior=n.impacts(['a'])[0]
        self.assertEqual(prior['tier'],'review')
        self.assertFalse(prior['can_authorize'])
        n=Network11.restore(n.checkpoint())
        self.assertEqual(prior,n.impacts(['a'])[0])
        extract(n,p,[direction()],'three')
        with self.assertRaises(ValueError):n.record_review('doc',prior['disagreement'],'unit','prior obsolete')
        n.record_review('doc',n.impacts(['a'])[0]['disagreement'],'unit','receipt check')
        self.assertFalse(n.discrepancy_read('doc')['count'])
        self.assertEqual(before,n.g.snapshot())
    def test_changed_source(self):
        n,p=text()
        extract(n,p,[direction()]);extract(n,p,[],'two')
        old=n.impacts(['a'])[0]
        x=[p[0],('b','更新后另有说法。',True)]
        bad=candidate_receipt(p,[direction()],'a')
        with self.assertRaises(ValueError):n.extract('doc','01',x,[bad])
        extract(n,x,[],'new')
        self.assertTrue(n.backlog)
        self.assertNotIn(old,n.impacts(['a']))
        self.assertFalse(n.discrepancy_read('doc')['count'])
    def test_distinct_votes(self):
        n,p=text();a=candidate_receipt(p,[direction()],'a')
        b=candidate_receipt(p,[direction('b','a')],'b')
        with self.assertRaises(ValueError):n.extract('doc','01',p,[a,a],threshold=2)
        r=n.extract('doc','01',p,[a,b],threshold=2)
        self.assertEqual(len(r['diagnostic']['disputed']),2)
        self.assertTrue(all(not x['can_authorize'] for x in r['diagnostic']['disputed']))
        a['edges'][0]['basis']='drift'
        with self.assertRaises(ValueError):n.extract('doc','01',p,[a])
    def test_invalid_direction(self):
        n,p=text()
        for edges in ([direction('a','a')],[direction('a','x')],[direction(),direction()]):
            with self.assertRaises(ValueError):extract(n,p,edges)
    def test_same_source_replay(self):
        n,p=text();x=extract(n,p,[direction()]);y=extract(n,p,[direction()])
        self.assertTrue(y['cache_hit'])
        self.assertEqual(x['version'],y['version'])
        self.assertEqual(n.discrepancy_read('doc')['count'],0)
    def test_typed_dispute(self):
        n,p=text();extract(n,p,[direction()]);extract(n,p,[direction(kind='范围')],'b')
        self.assertEqual(n.discrepancy_read('doc')['count'],1)
        self.assertTrue(n.impacts(['a'])[0]['disagreement'])
    def test_no_vote_alias_or_type_tiebreak(self):
        n,p=text()
        a=candidate_receipt(p,[direction()],'sol')
        for label in ['sol ','SOL','Ｓｏｌ','  ']:
            with self.assertRaises(ValueError):n.extract('q','01',p,[a,candidate_receipt(p,[direction()],label)],threshold=2)
        b=candidate_receipt(p,[direction(kind='范围')],'different')
        eligible,d=merge(p,[a,b],2)
        self.assertFalse(eligible)
        self.assertEqual(d[0]['reason'],'type conflict')
        self.assertFalse(d[0]['can_authorize'])
        c=candidate_receipt(p,[direction()],'third')
        self.assertEqual(merge(p,[c,b,a],2)[0],[direction()])
    def test_reopen_ticket_and_iterator(self):
        n,p=text()
        extract(n,p,[direction()]);extract(n,p,[],'two')
        alerts=n.impacts(iter(['a']))
        self.assertEqual(alerts,n.impacts(['a']))
        first=alerts[0]['disagreement']
        n.record_review('doc',first,'unit','reviewed')
        extract(n,p,[direction()])
        n.record_review('doc',n.discrepancy_read('doc')['items'][0]['ticket'],'unit','reviewed')
        extract(n,p,[],'two')
        n=Network11.restore(n.checkpoint())
        ticket=n.discrepancy_read('doc')['items'][0]['ticket']
        self.assertNotEqual(first,ticket)
        with self.assertRaises(ValueError):n.record_review('doc',first,'unit','old')
        n.record_review('doc',ticket,'unit','reviewed again')
        self.assertEqual(len(n.closed),3)
    def test_ticket_expiry_without_bindings(self):
        n,p=text()
        a=candidate_receipt(p,[direction()],'one')
        b=candidate_receipt(p,[],'two')
        n.extract('f','01',p,[a]);n.extract('f','01',p,[b])
        first=n.discrepancy_read('f')['items'][0]['ticket']
        n.g.advance('02',[],{},{})
        n.extract('f','02',p,[b])
        self.assertFalse(n.discrepancy_read('f',1)['items'])
        with self.assertRaises(ValueError):n.record_review('f',first,'unit','prior')
        current=n.discrepancy_read('f')['items'][0]['ticket']
        n.record_review('f',current,'unit','reviewed')
        self.assertFalse(n.discrepancy_read('f')['items'])
    def test_source_cache_after_previous_read(self):
        for t in (2,6):
            n,z,s,p=setup(t)
            original=n.review_read(s,p)
            self.assertEqual(original,n.review_read(s,p))
            i=next(iter(original['view']))
            z.s._header[i]+='altered'
            with self.assertRaises(ValueError):n.review_read(s,p)
    def test_frozen_projections(self):
        from local11 import read,ROOT
        for t in (2,6):
            n,z,s,p=setup(t)
            for mode,r in read(ROOT/'layouts.lock.json')['evidence'][str(t)].items():
                self.assertEqual(n.prepare(z,3,mode=mode).identity,r['sha'])
