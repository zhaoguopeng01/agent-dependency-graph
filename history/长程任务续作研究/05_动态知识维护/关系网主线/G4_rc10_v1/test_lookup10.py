"""Offline component tests only. No model, task generation or delivery."""
from itertools import permutations
import json
import sys
import unittest

from lookup10 import Evidence10, Guard10, tokens, sha, fmt
from revision9 import historical, desk, Pipeline, GuardedGraph9, read, HERE, purpose_guard
from retrieval_s import Desk

HFR = 'AT2024hfr/JD2460426.590-Swope-i'


def point6():
    z = desk(6)[0]
    base, d = historical(6)
    f = Pipeline(GuardedGraph9.restore(base.snapshot()), d)
    p = f.prepare(z)
    ext = read(HERE/'sol/T6/extract.json')
    info, start = f.apply(z, ext['changes'], p, ext['partial'])
    return z, f.g, d, start, info['change']['changed']


def visible(z, shown, sid, n):
    return sid in shown and (shown[sid] is None or n in shown[sid])


def inspect(z,g,keys,r,notices):
    covered, safe, missing = [], [], {}
    listed = r.get('keys', r.get('covered'))
    for k in keys:
        lost = [f'{i}:{n}' for i,ns in g.table[k]['pins'].items()
                for n in ns if z.db[i]['body'].splitlines()[n-1].strip() and not visible(z,r['shown'],i,n)]
        if k not in listed:
            lost.append('entry')
        if not lost:
            covered.append(k)
        if k in notices and not visible(z,r['shown'],'36272',3):
            lost.append('36272:3')
        if not lost:
            safe.append(k)
        else:
            missing[k]=lost
    text = r.get('text',r.get('packet'))
    assert tokens(text)==r['tokens']
    for sid,ns in r['shown'].items():
        if sid not in dict(r.get('added', [])):
            assert z.render({sid:ns}) in text
        else:
            # rc9.r1 appends a final table supplement after the initial excerpts.
            tail = dict(r['added'])[sid]
            assert z.render({sid:sorted(set(ns)-set(tail))}) in text
            assert all(f"{n}|{z.db[sid]['body'].splitlines()[n-1]}" in text for n in tail)
    return dict(tokens=r['tokens'], all_pinned_lines=covered, with_notice=safe,
                missing=missing, shown=r['shown'], text_sha=sha(text))


def measure():
    z,g,d,v,delta=point6()
    flags, guard = purpose_guard(z,g)
    h=Guard10.restore(g.snapshot())
    idx=Evidence10(h,d)
    keys=v['coverage_risk']
    q=' '.join(keys)
    assert len(keys)==3 and sorted(set(keys)&set(flags))==['Mag075741/首夜i','Magellan/首夜初查']
    assert all(flags[k]==['36272'] for k in keys if k in flags)
    rows=[]
    for limit in (128,512,1024,2048,4096):
        x=d.lookup(z,g.table,g.rules,delta,q,limit=limit,resolve=guard)
        y=idx.query(z,keys,q,limit)
        a=inspect(z,g,keys,x,flags)
        b=inspect(z,g,keys,y,flags)
        assert b['with_notice']==y['covered'] and y['tokens']<=limit
        rows.append(dict(limit=limit,rc9r1=a,rc10=b,held=y['held'],pending=y['pending'],
                         rc9r1_declared=x['exact_source_coverage']))
    alt={}
    for lim in (1024,2048,4096):
        a=[idx.query(z,list(raw),q,lim) for raw in permutations(keys)]
        alt[lim]=dict(complete_counts=[len(x['covered']) for x in a],
                      costs=[x['tokens'] for x in a])
    known = {}
    for lim in (2048,4096):
        r=d.lookup(z,g.table,g.rules,delta,q+' 36272',limit=lim,resolve=guard)
        known[lim]=inspect(z,g,keys,r,flags)
    r=idx.query(z,keys,q,2048)
    hfr=idx.query(z,[HFR],q,1024)
    traced=idx.historical_line(z,HFR,q,hfr['history'][HFR][0],1024)
    return dict(scope='T6 offline explicit-key lookup only, no new handover',
                keys=keys, graph9r1=g.snapshot()['sha'],graph10=h.snapshot()['sha'],
                old_opening=inspect(z,g,keys,v,flags),
                budget_sweep=rows, manual_id_added_to_old_query=known,
                rc10_permutations=alt, rc10_versions=r['versions'], rc10_pointers=r['history'],
                full_sources_only=tokens(z.render(dict.fromkeys(r['shown']))),
                rc10_index=dict(idx.counters),
                prior_line=dict(key=HFR,location=traced['location'], sha=traced['stamp'],
                                pins=hfr['shown'],held=hfr['held'],cost=traced['tokens'],
                                authorized=traced['authorized']))


def doc(n,day=1,title='sample',body=None):
    return dict(id=str(n),utc=f'2024-01-{day:02}T10:00:00Z',
                title=title,body=body or f'item {n}\n\nline {n}')


def row(k,n,**fields):
    return dict(dict(key=k,pins={str(n):[1,2,3]},scope='area 1',text='observed '+k,
        state='valid',time='2024-01-01',use='action '+k),**fields)


def window(day,docs):
    return Desk(day,docs,[x['id'] for x in docs if x['utc'].startswith(f'2024-01-{day:02}')],
                f'2024-01-{day:02}',{},'task')


def sample(cls=Guard10):
    docs=[doc(i) for i in range(10001,10008)]
    z=window(1,docs)
    g=cls()
    g.advance(z.epoch,docs,{k:row(k,i) for i,k in enumerate('abcdefg',10001)},
              {'c':[['a','b']], 'f':[['d','e']], 'g':[['c'],['f']]})
    return g,z,docs,Evidence10(g)


class LocalTest(unittest.TestCase):
    def test_and_alternatives_cache_and_change(self):
        g,z,docs,idx=sample()
        q=lambda z: idx.query(z,['c','f','g'],'P')
        self.assertEqual(q(z)['hits'],[])
        self.assertEqual(q(z)['hits'],[])
        self.assertEqual(q(z)['hits'],['c','f','g'])
        self.assertEqual(idx.query(z,['c'],'other')['hits'],[])
        z2=window(2,docs)
        g.advance(z2.epoch,[],{'a':row('a',10001,state='revoked')},{})
        y=q(z2)
        self.assertEqual(y['hits'],['f'])
        self.assertEqual(y['pending'],{'c':'pending'})
        self.assertEqual(y['usable'],['f','g'])
        self.assertEqual(set(y['shown']),{'10004','10005','10006','10007'})
        self.assertEqual(idx.counters['sources_indexed'],7)
        self.assertEqual(idx.counters['legacy_notice_reads'],0)
        self.assertEqual(g.stats['invalidated'],2)
        with self.assertRaisesRegex(ValueError,'snapshot'):
            q(z)
        # The second dependency pair loses its other member. a OR e is insufficient.
        z3=window(3,docs)
        g.advance(z3.epoch,[],{'e':row('e',10005,state='revoked')},{})
        self.assertEqual(q(z3)['usable'],[])

    def test_scope_purpose_and_missing(self):
        g,z,_,idx=sample()
        y=idx.query(z,['b','c','?'],'P',scopes={'b':'area 2'})
        self.assertEqual(y['pending'],{'b':'scope','c':'scope','?':'unknown'})
        self.assertFalse(y['shown'])
        g.advance(z.epoch,[],{'f':row('f',10006,purposes=['P'])},{'f':[['d','e']]})
        self.assertEqual(idx.query(z,['f'],'other')['pending'],{'f':'purpose'})
        self.assertFalse(idx.query(z,['f'],'other')['shown'])

    def test_no_partial_support_or_cache_bypass(self):
        g,z,docs,idx=sample()
        full=idx.query(z,['c'],'P')
        self.assertEqual(full['shown'],{str(i):[1,3] for i in (10001,10002,10003)})
        self.assertEqual(full,idx.query(z,['c','c'],'P',full['tokens']))
        for n in (1,64,full['tokens']-1):
            x=idx.query(z,['c'],'P',n)
            self.assertEqual(x['pending'],{'c':'budget'})
            self.assertLessEqual(tokens(x['text']),n)
            self.assertFalse(x['shown'])
            self.assertFalse(x['covered'])
        z.db['10001']['body']='other'
        with self.assertRaisesRegex(ValueError,'source version'):
            idx.query(z,['c'],'P')

    def test_old_cache_new_notice(self):
        for cls in (Guard10,GuardedGraph9):
            g,z,docs,idx=sample(cls)
            for _ in range(3):
                old=idx.query(z,['c'],'P')
            self.assertEqual(old['hits'],['c'])
            n=doc(10008,2,'10003 retracted','10003 is retracted.')
            z2=window(2,docs+[n])
            g.advance(z2.epoch,[n],{},{})
            r=idx.query(z2,['c'],'P')
            self.assertEqual(r['held'],{'c':'review'})
            self.assertNotIn('c',r['usable'])
            self.assertIn('10003 is retracted.',r['text'])
            self.assertEqual(idx.counters['sources_indexed'],8)

    def test_self_cycle_and_time(self):
        g,z,docs,idx=sample()
        g.advance(z.epoch,[],{'x':row('x',10001),'y':row('y',10002),
            'later':row('later',10003,**{'from':'2024-01-02','until':'2024-01-03'})},
            {'x':[['y']],'y':[['x']]})
        self.assertEqual(idx.query(z,['x','y','later'],'P')['pending'],
                         {'x':'pending','y':'pending','later':'future'})
        z2=window(2,docs)
        g.advance(z2.epoch,[],{},{})
        self.assertEqual(idx.query(z2,['later'],'P')['usable'],['later'])
        z3=window(3,docs)
        g.advance(z3.epoch,[],{},{})
        self.assertEqual(idx.query(z3,['later'],'P')['held'],{'later':'revoked'})

    def test_restored(self):
        g,z,docs,idx=sample()
        for _ in range(3):
            a=idx.query(z,['g'],'P')
        r=Evidence10(Guard10.restore(g.snapshot())).query(z,['g'],'P')
        self.assertEqual(r['text'],a['text'])
        self.assertFalse(r['hits'])

    def test_stale_reference(self):
        g,z,_,idx=sample()
        g.table['a']['scope']='other'
        with self.assertRaisesRegex(ValueError,'graph view'):
            idx.query(z,['c'],'P')
        z.history['T2']={'record.md':'oops'}
        with self.assertRaisesRegex(ValueError,'future history'):
            idx.query(z,['f'],'P')

    def test_original_line(self):
        z,g,d,v,_=point6()
        h=Guard10.restore(g.snapshot())
        idx=Evidence10(h,d)
        line='T4/record.md#7'
        correct=idx.historical_line(z,HFR,'check',line,1024)
        self.assertIn(z.history['T4']['record.md'].splitlines()[6],correct['text'])
        self.assertEqual(correct['current'],'revoked')
        self.assertFalse(correct['authorized'])
        self.assertIn('[36402]',correct['text'])
        self.assertIn('[36328]',correct['text'])
        self.assertEqual(idx.historical_line(z,HFR,'check',line,correct['tokens']-1)['text'],'')
        self.assertEqual(idx.historical_line(z,HFR,'check','T4/record.md#1')['text'],'')
        z.history['T4']['record.md']+='x'
        with self.assertRaisesRegex(ValueError,'history changed'):
            idx.query(z,[HFR],'check')

    def test_real_coverage(self):
        v=measure()
        self.assertEqual(len(v['old_opening']['with_notice']),0)
        self.assertEqual([len(x['rc10']['with_notice']) for x in v['budget_sweep']],[0,0,1,3,3])
        self.assertEqual(v['rc10_permutations'][2048]['complete_counts'],[3]*6)
        self.assertEqual(len(v['budget_sweep'][3]['held']),2)


if __name__=='__main__':
    if sys.argv[1:]==['--measure']:
        print(json.dumps(measure(),ensure_ascii=False,sort_keys=True,indent=2))
    else:
        unittest.main()
