import unittest
from itertools import combinations
from network13 import *
from test_gate12 import row,doc,decide
from probe13 import spec,decode,source,TARGETS
ACT=dict(reviewer='independent',reason='fixture')
def make():
    n=Network13();g=n.g
    rows={k:row(k) for k in 'abcdefg'}
    rows['b']['reads']={'a':['text']}
    rows['d']['reads']={'b':['text']}
    rows['g']['reads']={'a':['text'],'e':['text']}
    g.advance('01',[doc('d')],rows,{'b':[['a']],'c':[['a']],'d':[['b']],'f':[['a','b'],['e']],'g':[['a'],['e']]})
    g.screen_changes(g.frontier()['ticket'],{'d':{}},**ACT)
    for k in rows:decide(g,k,groups=g.rules[k] or [[]])
    return n
def park(g,keys):
    g.advance('02',[doc('new','02')],{},{})
    g.bound_sources(g.frontier()['ticket'],{'new':list(keys)},**ACT)
def ready(g):return ''.join(k for k,v in g.status('do').items() if v=='valid')
def rule(g,k,mode='unchanged'):
    g.settle_scope(g.scope_read(k,'new'),verdict=mode,lines=[1],**ACT)
def oracle():
    n=make();total=0;baseline=0;released=0
    for size in range(8):
        for subset in combinations('abcdefg',size):
            g=ScopeGraph.restore(n.g.snapshot())
            park(g,subset)
            # Independent Boolean expressions on seven claims, including
            # text-only paths, conjunctions, alternatives and disjoint claims.
            a,b,c,d,e,f,h=[k not in subset for k in 'abcdefg']
            ok=[a,b and a,c and a,d and b and a,e,f and (a and b or e),h and (a or e)]
            require(ready(g)==''.join(k for k,v in zip('abcdefg',ok) if v),'hold mismatch')
            total+=7;released+=sum(ok)
            for k in subset:rule(g,k)
            require(ready(g)=='abcdefg','cannot recover unchanged')
            baseline+=7
    return dict(bounds=128,queries=total,allowed= released,held=total-released,after_clear=baseline)

class Scope(unittest.TestCase):
    def test_all(self):self.assertEqual(oracle()['queries'],896)
    def test_open(self):
        n=Network13();g=n.g;g.advance('01',[doc('d')],{'a':row('a')},{})
        self.assertTrue(g.frontier()['sources'])
        with self.assertRaises(ValueError):decide(g)
        self.assertNotEqual(g.inspect_fact('a','do')['state'],'valid')
    def test_limits(self):
        n=make();g=n.g
        self.assertEqual(ready(g),'abcdefg')
        g.advance('02',[doc('x','02'),doc('y','02')],{},{})
        f=g.frontier()
        for bounds in ({'x':['a']},{'x':['a'],'y':None},{'x':['a'],'y':['q']},{'x':[],'y':['a','a']}):
            with self.assertRaises(ValueError):g.bound_sources(f['ticket'],bounds,**ACT)
            self.assertEqual(g.frontier(),f);self.assertEqual(ready(g),'')
        g.bound_sources(f['ticket'],{'x':['a'],'y':['e']},**ACT)
        self.assertEqual(ready(g),'')
        with self.assertRaises(ValueError):g.bound_sources(f['ticket'],{'x':[],'y':[]},**ACT)
        with self.assertRaises(ValueError):g.settle_scope(g.scope_read('a','x',limit=0),verdict='use',lines=[1],**ACT)
        self.assertFalse(g.scope_read('a','x')['can_authorize'])
        self.assertIsNone(g.scope_read('a','x',limit=0)['ticket'])
    def test_scope(self):
        n=make();g=n.g;park(g,'a')
        self.assertEqual(ready(g),'efg')
        self.assertEqual(g.inspect_fact('g','do')['support'],['e'])
        self.assertEqual(g.plan_checks('do',['a'])['check'],[])
        with self.assertRaises(ValueError):decide(g)
        q=g.scope_read('a','new');rule(g,'a','use')
        self.assertEqual(ready(g),'bdefg')
        self.assertIn('new',g.request_use('a','do')['pins'])
        with self.assertRaises(ValueError):g.settle_scope(q,verdict='unchanged',lines=[1],**ACT)
        decide(g);self.assertEqual(ready(g),'abdefg')
        decide(g,'c');self.assertEqual(ready(g),'abcdefg')
    def test_facts(self):
        n=make();g=n.g;park(g,'a')
        rule(g,'a','fact')
        self.assertEqual(ready(g),'efg')
        g=Network13.restore(n.checkpoint()).g
        for mode in ('unchanged','use','corrected'):
            with self.assertRaises(ValueError):rule(g,'a',mode)
        g.advance('03',[],{'a':row('a',source='new',text='amended',time='03')},{})
        rule(g,'a','corrected')
        self.assertNotIn('a',ready(g))
        self.assertNotIn('b',ready(g))
    def test_legacy_scope(self):
        g=make().g
        g.advance('02',[doc('new','02')],{},{})
        g.screen_changes(g.frontier()['ticket'],{'new':{'a':[1]}},**ACT)
        self.assertEqual(ready(g),'efg')
    def test_change(self):
        n=make();g=n.g;park(g,'a')
        q=g.scope_read('a','new')
        self.assertEqual(ready(Network13.restore(n.checkpoint()).g),'efg')
        g.advance('03',[],{'x':row('x')},{})
        self.assertIn('x',g.unsettled())
        with self.assertRaises(ValueError):g.settle_scope(q,verdict='unchanged',lines=[1],**ACT)
        with self.assertRaises(ValueError):decide(g,'x')
    def test_migration(self):
        g=UseGraph();g.advance('01',[doc('d')],{'a':row('a')},{})
        decide(g)
        n=Network13(g);self.assertEqual(ready(n.g),'')
        n.g.screen_changes(n.g.frontier()['ticket'],{'d':{}},**ACT)
        self.assertEqual(ready(n.g),'a')
    def test_probe(self):
        parts=source('9');ids=TARGETS['9']
        self.assertTrue(spec(parts,ids)[0])
        mock=dict(rows=[dict(target=j,premises=[dict(source=j,kind='范围',basis='self')]) for j in ids])
        self.assertEqual(len(decode(parts,ids,mock)[1]),2)
        with self.assertRaises(ValueError):decode(parts,ids,dict(rows=[]))
    def test_no_downgrade(self):
        n=make();park(n.g,'a')
        with self.assertRaises(ValueError):ScopeGraph.upgrade(n.g)
        with self.assertRaises(ValueError):UseGraph.restore(n.g.snapshot())
        with self.assertRaises(ValueError):Network12.restore(n.checkpoint()['data']['base'])
        self.assertEqual(ready(Network13.restore(n.checkpoint()).g),'efg')
    def test_late_fact_pins(self):
        from test_demand13 import seed,doc,row,screen,check,window
        for alias in (True,False):
            n,docs=seed();g=n.g
            notice=doc(10100,day=2,title=('10500' if alias else '10009')+' retracted',body='withdrawn')
            g.advance(window(2,docs+[notice]).epoch,[notice],{},{})
            screen(g)
            g.advance(g.epoch,[],{'x':row('x',10009),'y':dict(row('y',10008),reads={'x':['text']})},{'y':[['x']]})
            if alias:
                self.assertTrue(check(g,'y')['can_authorize'])
                d=dict(doc(10009,day=3),id='10500',origin='10009')
                g.advance(window(3,docs+[notice,d]).epoch,[d],{},{})
                screen(g)
            g=Network13.restore(n.checkpoint()).g
            self.assertIn('10100',g.unsettled()['x'])
            self.assertEqual(g.inspect_fact('x','do')['state'],'pending')
            self.assertFalse(g.resolve('y','do')['can_authorize'])
            with self.assertRaises(ValueError):check(g,'y')
    def test_same_notice_different_sources(self):
        from test_demand13 import seed,doc,window,screen,review,read,EXTRA
        n,docs=seed();g=n.g
        d=doc(10100,day=2,title='10001 and 10009 retracted',body='withdrawn for some purposes only\n\n10009 retracted')
        g.advance(window(2,docs+[d]).epoch,[d],{},{})
        screen(g)
        q=g.scope_read('a','10100')
        g.settle_scope(q,verdict='unchanged',lines=[1],**ACT)
        g.clear_alert('a',g.alert_ticket('a'),{'10100':[1]},**ACT)
        n=Network13.restore(n.checkpoint())
        self.assertEqual(n.g._prior_conflict('a',['10001']),[])
        self.assertEqual(n.g._prior_conflict('a',['10009']),['10100'])
        self.assertEqual(review(n,read(n,extra=EXTRA))['decision'],'unknown')
    def test_drift_text_path(self):
        from test_demand13 import seed,check
        n,_=seed(rules={'b':[['a']]},overrides={'b':{'reads':{'a':['text']}}})
        check(n.g,'b')
        n.g.bank.docs['10001']['body']='changed'
        with self.assertRaises(ValueError):n.g.resolve('b','do')
        g=make().g
        g.advance('02',[doc('new','02')],{},{})
        g.bank.docs['new']['at']='03'
        for method,decision in [(g.screen_changes,{}),(g.bound_sources,[])]:
            with self.assertRaises(ValueError):method(g.frontier()['ticket'],{'new':decision},**ACT)
    def test_fact_ticket(self):
        g=make().g
        args=('02',[],{'a':row('a',text='revised')},{})
        before=g.request(*args,'a')
        g.challenge('a','other information',reviewer='r')
        with self.assertRaises(ValueError):
            g.reviewed_advance(*args,[dict(key='a',ticket=before['ticket'],decision='supported',**ACT)])
    def test_mixed_chain(self):
        from test_demand13 import seed,check
        n,_=seed(rules={'b':[['a']],'c':[['b']]},overrides={'c':{'reads':{'b':['text']}}})
        for k in 'abc':self.assertTrue(check(n.g,k)['can_authorize'])
        self.assertEqual(set(n.g.resolve('c','do')['receipts']),set('abc'))
        n.g.challenge('a','use disputed',reviewer='r')
        self.assertFalse(n.g.resolve('c','do')['can_authorize'])
    def test_ambiguous_integer(self):
        from test_demand13 import seed,review,read,EXTRA
        n,_=seed();q=read(n,extra=EXTRA)
        q['pins']['10001'][0]=True
        with self.assertRaises(ValueError):review(n,q)
    def test_change_supplied_witness(self):
        from test_demand13 import seed,doc,row,window,screen,review,read,EXTRA,check
        n,docs=seed();g=n.g
        review(n,read(n,extra=EXTRA));check(g)
        d=doc(10100,day=2,title='10009 retracted',body='withdrawn')
        g.advance(window(2,docs+[d]).epoch,[d],{},{})
        screen(g)
        g.settle_scope(g.scope_read('a','10100'),verdict='use',lines=[1],**ACT)
        g.clear_alert('a',g.alert_ticket('a'),{'10100':[1]},**ACT)
        check(g)
        g.advance(window(3,docs+[d]).epoch,[],{'a':row('a',10008)},{})
        self.assertIn('10100',g.unsettled()['a'])
        self.assertIn('10100',g.book['alerts']['a'])
    def test_atomic(self):
        g=make().g;park(g,'ab')
        q=g.scope_bundle('new',['a','b'])
        votes={k:dict(reason='stable',lines=[1],verdict='use') for k in 'ab'}
        state=g.snapshot()
        for change in [dict(a=votes['a']),dict(votes,b=dict(votes['b'],lines=[8]))]:
            with self.assertRaises(ValueError):g.settle_bundle(q,change,reviewer='r')
            self.assertEqual(g.snapshot(),state)
        self.assertFalse(g.scope_bundle('new',['a','b'],limit=q['needed']-1)['ticket'])
        g.settle_bundle(q,votes,reviewer='r')
        self.assertNotIn('a',ready(g))
        self.assertIn('new',g.request_use('a','do')['pins'])
        with self.assertRaises(ValueError):g.settle_bundle(q,votes,reviewer='r')
