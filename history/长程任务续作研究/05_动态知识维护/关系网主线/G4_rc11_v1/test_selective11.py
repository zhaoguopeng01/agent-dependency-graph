"""Offline checks on material only. No task writes, no inference."""
import unittest
from statistics import median
from selective11 import (Review,review_read,deferred_read,deferred_followup,retain,incremental_read,
    update_visible,_records,fmt,fp,OPEN,deepcopy,tokens,Path,json)
from integrated10 import sample
from packet10 import review_packet as previous
from refill10 import replenish
from state_s import anchors

HERE=Path(__file__).resolve().parent
FIELDS=['key','state','scope','text','use','evidence','requires']

def mapped(rows):
    d={r[0]:dict(zip(FIELDS,r,strict=True)) for r in rows}
    assert len(d)==len(rows)
    return d

def verify(n,s,p,answer):
    rc10=previous(n,s,p)
    assert not answer['over'] and not answer['unresolved'] and not answer['can_authorize']
    assert all(answer[x]==rc10[x] for x in ('current','prior','view','held'))
    assert answer['requested']==answer['held'] and answer['tokens']==tokens(answer['text'])
    rows,extras,old=_records(answer['text'],s.z)
    current=mapped([r for g in rows for r in g]+extras)
    proposed={r['key']:r for rs in p for r in rs}
    assert sorted(r[0] for g in rows for r in g)==rc10['held']
    assert current=={k:proposed[k] for k in rc10['current']}
    assert mapped(old)=={k:dict({f:n.g.table[k][f] for f in FIELDS[:-1]},requires=n.g.rules[k]) for k in rc10['prior']}
    assert all(s.z.render({i:ns}) in answer['text'] for i,ns in rc10['view'].items())
    assert s.z.words in answer['text'] and s.z.epoch in answer['text']
    assert '不利更正 '+fmt(answer['adverse']) in answer['text']
    assert all(answer['view'][i] is None for i in answer['adverse'])
    for k in answer['held']:
        assert k in answer['obligations']
    return rc10['tokens']

def measure(t):
    n,s,p=sample(t)
    snap=n.g.snapshot()
    ref=review_read(n,s,p)
    before=verify(n,s,p,ref)
    r=Review(n,s,p)
    full=n.prepare(s.z,1)
    known=set(r.job['substitutions'])
    for i,rs in enumerate(p,1):
        x=replenish(full,1,rs,peers=sum(p[:i],[]))
        assert not x['invalid'] and not x['over']
        known.update(x['pending'])
    # These two archives contain no forward peer use; compare same graph and
    # prove that the full-view calculation reproduces the per-page boundaries.
    merged=[sum(p,[])]
    control=review_read(n,full,merged)
    assert known==set(control['held']) and known<=r.held
    full_before=verify(n,full,merged,control)
    early=deferred_read(n,s,p)
    late=deferred_followup(n,s,p)
    assert not early['over'] and not late['over']
    assert set(early['held'])==set(early['requested'])|set(late['requested'])
    assert not set(early['requested'])&set(late['requested'])
    assert all(r.mapping[k]['state']=='pending' and k not in n.g.table for k in early['deferred'])
    portion=len(set(early['deferred']) & (r.held-known))
    # One counterexample at a time. Only the use field of a copy of a held
    # proposal changes. No archive or protected task is modified.
    cache=retain(n,s,p,ref,reader='cached')
    tests=[]
    for k in sorted(r.held):
        q=deepcopy(p)
        c=next(x for x in sum(q,[]) if x['key']==k)
        c['use']+='局部复核前暂缓引用。'
        new=review_read(n,s,q)
        coarse=incremental_read(n,s,q,cache,reader='cached',visible=ref)
        short=update_visible(n,s,q,cache,reader='cached',visible=ref)
        must={x for x,vals in r.reach.items() if k in vals}
        assert not short['over'] and short['mode']=='patch'
        assert short['reconstructed']==fp(new['text']) and c['use'] in short['text']
        assert must==set(short['requested']) and must<=set(coarse['requested'])
        assert set(short['held'])==set(new['held']) and not short['can_authorize']
        tests.append(dict(changed=k,recheck=short['requested'],full=new['tokens'],
                          group=coarse['tokens'],patch=short['tokens']))
    assert snap==n.g.snapshot()
    return dict(t=t,old_packet=before,new_packet=ref['tokens'],difference=before-ref['tokens'],
                saved_percent=round(100*(1-ref['tokens']/before),2),
                old_reads=1,new_reads=1,held=len(ref['held']),extra=sorted(r.held-known),
                groups=ref['groups'],prior=ref['prior'],current=ref['current'],view=ref['view'],
                adverse=ref['adverse'],matching_fields=True,hash=fp(ref['text']),
                full_view=dict(held=sorted(known),rc10=full_before,rc11=control['tokens']),
                optional_defer=dict(deferred=early['deferred'],extra_delayed=portion,
                    now=early['tokens'],later=late['tokens'],both=early['tokens']+late['tokens']),
                use_only=dict(median={f:median(x[f] for x in tests) for f in ('full','group','patch')},
                     edits=tests))
def report():
    return {str(i):measure(i) for i in (2,6)}

class Selective(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a={t:sample(t) for t in (2,6)}
    def test_all_held(self):
        for n,s,p in self.a.values():
            packet=review_read(n,s,p)
            verify(n,s,p,packet)
            lower=review_read(n,s,p,packet['tokens']-1)
            self.assertEqual(lower['unresolved'],packet['held'])
            self.assertEqual(lower['text'],'')
            self.assertFalse(lower['can_authorize'])
            self.assertEqual(packet,review_read(n,s,p,packet['tokens']))
            self.assertRaises(ValueError,review_read,n,s,p,True)
    def test_adverse(self):
        n,s,p=self.a[2];a=review_read(n,s,p)
        self.assertIn('36272',a['adverse'])
        self.assertIn(s.z.render({'36272':None}),a['text'])
        self.assertIn('36272',deferred_read(n,s,p)['adverse'])
    def test_context(self):
        n,s,p=self.a[2];a=review_read(n,s,p)
        c=retain(n,s,p,a,reader='A')
        for f in (incremental_read,update_visible):
            self.assertEqual(f(n,s,p,c,reader='A',visible=a)['tokens'],0)
            self.assertEqual(f(n,s,p,c,reader='B',visible=a)['text'],a['text'])
            self.assertEqual(f(n,s,p,c,reader='A',visible=None)['text'],a['text'])
            wrong=dict(a,text=a['text'][:-1])
            self.assertEqual(f(n,s,p,c,reader='A',visible=wrong)['text'],a['text'])
        self.assertRaises(ValueError,retain,n,s,p,wrong,reader='A')
        n2,s2,p2=self.a[6]
        other=update_visible(n2,s2,p2,c,reader='A',visible=a)
        self.assertEqual(other['mode'],'full')
        self.assertEqual(other['text'],review_read(n2,s2,p2)['text'])
    def test_pin_or_time(self):
        n,s,p=sample(6)
        i=next(iter(s.sources));s.z.db[i]['body']+=' unseen change'
        self.assertRaises(ValueError,review_read,n,s,p)
        n,s,p=sample(2);s.at='lower'
        self.assertRaises(ValueError,review_read,n,s,p)
    def test_no_forward_access(self):
        n,s,p=self.a[2]
        q=deepcopy(p)
        q[0][0]['requires']=[[q[-1][-1]['key']]]
        x=review_read(n,s,q)
        self.assertIn(q[0][0]['key'],x['unresolved'])
        self.assertFalse(x['can_authorize'])
        self.assertFalse(x['text'])
        self.assertRaises(ValueError,retain,n,s,q,x,reader='A')
    def test_deferred(self):
        for t in (2,6):
            n,s,p=sample(t);d=deferred_read(n,s,p)
            h=set(d['deferred'])
            self.assertTrue(h)
            self.assertFalse(h&set(d['requested']))
            self.assertIn('另存待核',d['text'])
            self.assertRaises(ValueError,retain,n,s,p,d,reader='A')
            k=next(iter(h))
            q=deepcopy(p)
            c=next(x for x in sum(q,[]) if x['key']==k)
            c['state']='valid'
            self.assertNotIn(k,deferred_read(n,s,q)['deferred'])
            trial=n.commit_pending(s,p)
            self.assertTrue(h<=set(trial['held']))
            self.assertTrue(all(n.g.table[k]['state']=='pending' and not n.g.resolve(k,'use')['use'] for k in h))
    def test_repeat(self):
        n,s,p=self.a[2];a=review_read(n,s,p);c=retain(n,s,p,a,reader='A')
        for f in ('scope','state','text','evidence'):
            q=deepcopy(p);r=q[0][0]
            if f=='evidence':r[f]=['bad']
            elif f=='state':r[f]='pending'
            else:r[f]+=' widened'
            x=update_visible(n,s,q,c,reader='A',visible=a)
            self.assertEqual(x['mode'],'full')
            if f=='evidence':self.assertIn(r['key'],x['unresolved'])
        q=deepcopy(p);q[0][0]['use']+=' local'
        x=update_visible(n,s,q,c,reader='A',visible=a,limit=1)
        self.assertTrue(x['over']);self.assertFalse(x['text'])
    def test_missing_peers(self):
        n,s,p=self.a[6]
        q=deepcopy(p);q[0][0]['requires']=[['absent']]
        x=deferred_read(n,s,q)
        self.assertTrue(x['unresolved'])
        self.assertFalse(x['deferred'])
        self.assertFalse(x['can_authorize'])
    def test_old_drift(self):
        n,s,p=sample(2)
        k=review_read(n,s,p)['prior'][0]
        n.g.table[k]['text']='changed outside guarded transaction'
        self.assertRaises(ValueError,review_read,n,s,p)
    def test_duplicate(self):
        n,s,p=self.a[2]
        q=deepcopy(p);q[0][0]['requires']=[['A','A']]
        self.assertRaises(ValueError,review_read,n,s,q)
        q=deepcopy(p);q[0][1]['key']=q[0][0]['key']
        self.assertRaises(ValueError,review_read,n,s,q)
    def test_no_holds(self):
        n,s,p=self.a[2];q=[[] for _ in p]
        a=review_read(n,s,q)
        self.assertEqual(a['tokens'],0)
        self.assertEqual(a['held'],[])
        self.assertFalse(a['can_authorize'])

if __name__=='__main__':unittest.main()
