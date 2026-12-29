"""Local counterexamples and read-only migrations. No delivery run or model."""
from copy import deepcopy
from itertools import product
import json
import unittest
from guard10 import Guard10, GuardedGraph9
from test_graph9 import row,doc
from lifecycle9 import historical


def init(keys='abc',groups=None,cls=Guard10):
    g=cls()
    g.advance('01',[doc('d')],{k:row(k) for k in keys},{'c':[['a','b']]} if groups is None else groups)
    return g


def judgment(g,spec,key):
    ref=g.request(*spec,key)
    return dict(key=key,ticket=ref['ticket'],reviewer='fixture',reason='local state transition',
                decision='supported',notices=ref['notices'])


def notice():
    return dict(id='10002',title='10001 retracted',body='Recommendation in 10001 withdrawn.',utc='02')


def action_example():
    g=Guard10()
    rows={k:row(k) for k in 'abcdf'}
    rows['a']=row('a',source='10001')
    rows['c']['reads']={'a':['text']}
    g.advance('01',[doc('10001'),doc('d')],rows,
              {'b':[['a']],'c':[['a']],'d':[['a'],['f']]})
    return g


def legacy_examples(cls):
    def result(g,k):
        return g.resolve(k,'work')['state']
    g=init(cls=cls)
    g.advance('02',[],{'c':row('c',prior_requires=[['a','b']],rule_review='I agree')},{'c':[['a']]})
    changed=result(g,'c')
    g=init(cls=cls)
    g.advance('02',[],{'a':row('a',scope='all')},{})
    expanded=result(g,'a')
    g=init(cls=cls)
    g.advance('02',[doc('e','02')],{'a':row('a',source='e',text='new'),'c':row('c')},
              {'c':[['a','b']]})
    rebound=result(g,'c')
    g=init(cls=cls)
    g.advance('02',[],{'a':row('a','revoked')},{})
    g.advance('03',[],{'a':row('a')},{})
    return dict(self_authorized_alternative=changed,scope=expanded,
                rebound=rebound,unreviewed_reactivation=result(g,'a'))


def migration():
    records=[]
    for t in range(1,7):
        legacy,_=historical(t+1)
        before=legacy.snapshot()
        g=Guard10.restore(before)
        cold=Guard10.restore(g.snapshot())
        matched=sum(g.table[k]['state']==r['state'] for k,r in legacy.table.items())
        actions=[k for k,v in g.due().items() if v['action']]
        active=[k for k in actions if g.table[k]['state']=='valid']
        suppressed=[k for k,r in legacy.table.items() if r['use']!=g.table[k]['use']]
        records.append(dict(t=t,count=len(g.table),same_fact_state=matched,actions=actions,
            held_active=active,only_target_suppressed=sorted(suppressed)==actions,
            retained_pins_rules_scope=all(legacy.rules[k]==g.rules[k] and
                all(r[field]==g.table[k][field] for field in ('scope','text','pins'))
                for k,r in legacy.table.items()),
            original_unchanged=before==legacy.snapshot(),
            cold_equivalent=g.snapshot()==cold.snapshot() and g.due()==cold.due() and
            all(cold.resolve(k,'audit')==g.resolve(k,'audit') for k in g.table)))
    return records


def report():
    return dict(scope='offline only',rc9r1=legacy_examples(GuardedGraph9),
                rc10=legacy_examples(Guard10),snapshots=migration())


class GuardTests(unittest.TestCase):
    def test_regressions(self):
        self.assertEqual(set(legacy_examples(GuardedGraph9).values()),{'valid'})
        self.assertEqual(set(legacy_examples(Guard10).values()),{'pending'})

    def test_sticky_premise_and_rebinding(self):
        g=init()
        g.advance('02',[],{'c':row('c')},{'c':[['a']]})
        self.assertEqual(g.rules['c'],[['a','b']])
        g.advance('03',[],{'c':row('c')},{'c':[['a','b']]})
        self.assertIn('c',g.due())
        spec=('04',[],{'c':row('c')},{'c':[['a']]})
        resp=g.reviewed_advance(*spec,[judgment(g,spec,'c')])
        self.assertEqual(resp['due_closed'],['c'])
        self.assertEqual(g.resolve('c','work')['support'],['a'])
        g.advance('05',[],{'b':row('b','revoked')},{})
        self.assertEqual(g.resolve('c','work')['state'],'valid')

    def test_missing_until_reviewed(self):
        g=init('c',{'c':[['a']]})
        self.assertIn('c',g.due())
        spec=('02',[],{'c':row('c'),'a':row('a')},{'c':[['a']]})
        g.advance(*spec)
        self.assertIn('c',g.pending)
        spec=('03',[],{'c':row('c')},{'c':[['a']]})
        g.reviewed_advance(*spec,[judgment(g,spec,'c')])
        self.assertFalse(g.due())

    def test_late_evidence(self):
        g=Guard10()
        g.advance('01',[doc('d')],{'a':row('a',pins={})},{})
        spec=('02',[],{'a':row('a')},{})
        g.advance(*spec)
        self.assertIn('a',g.due())
        self.assertEqual(g.request(*spec,'a')['excerpts']['d']['lines'],[[1,'value d']])
        g.reviewed_advance(*spec,[judgment(g,spec,'a')])
        self.assertFalse(g.due())

    def test_scope_change_then_restore(self):
        g=init()
        g.advance('02',[],{'a':row('a',scope='all')},{})
        g.advance('03',[],{'a':row('a',scope='all')},{})
        self.assertEqual(set(g.due()),{'a','c'})
        spec=('04',[],{'a':row('a')},{})
        result=g.reviewed_advance(*spec,[judgment(g,spec,'a')])
        self.assertEqual(result['due_closed'],['a','c'])

    def test_unknown_or_weak_read(self):
        g=init()
        g.advance('02',[],{'c':row('c',reads={'a':['pins']})},{'c':[['a','b']]})
        self.assertIn('c',g.pending)
        for bad in ([[]],[['a','a']],[['']]):
            self.assertRaises(ValueError,g.advance,'03',[],{'c':row('c')},{'c':bad})

    def test_binding_and_rollback(self):
        g=init()
        spec=('03',[doc('s','02')],{'c':row('c',source='s'),'a':row('a')},{'c':[['a','b']]})
        receipt=judgment(g,spec,'c')
        before=g.snapshot()
        for bad in [('04',*spec[1:]),
                ('03',[dict(spec[1][0],body='other')],*spec[2:]),
                ('03',[dict(spec[1][0],origin='other')],*spec[2:]),
                (*spec[:2],dict(spec[2],a=row('a',text='changed')),spec[3]),
                (*spec[:2],dict(spec[2],c=row('c',source='s',pins={'s':[2]})),spec[3]),
                (*spec[:3],{'c':[['a'],['b']]})]:
            self.assertRaises(ValueError,g.reviewed_advance,*bad,[receipt])
            self.assertEqual(g.snapshot(),before)
        self.assertRaises(ValueError,g.reviewed_advance,*spec,[dict(receipt,decision='unknown')])
        self.assertRaises(ValueError,g.reviewed_advance,*spec,[dict(receipt,reviewer='')])
        self.assertRaises(ValueError,g.advance,'03',[doc('e','03')],{'x':row('x',source='e',pins={'e':[99]})},{})
        self.assertEqual(g.snapshot(),before)
        g.reviewed_advance(*spec,[receipt])
        self.assertRaises(ValueError,g.reviewed_advance,*spec,[receipt])

    def test_actions_facts_and_cache(self):
        g=action_example()
        for _ in range(2):g.resolve('d','work')
        self.assertTrue(g.resolve('d','work')['hit'])
        change=g.advance('02',[notice()],{},{})
        self.assertEqual(change['due_opened'],['a','b'])
        result=g.resolve('a','work')
        self.assertEqual((result['fact_state'],result['use'],result['action_review']),('valid','',['10002']))
        self.assertEqual(g.resolve('b','work')['state'],'pending')
        self.assertEqual(g.resolve('c','work')['state'],'valid')
        result=g.resolve('d','work')
        self.assertEqual((result['hit'],result['support']),(False,['f']))
        g=Guard10.restore(g.snapshot())
        spec=('03',[],{'a':row('a',source='10001')},{})
        g.advance(*spec)
        self.assertEqual(g.resolve('a','work')['use'],'')
        receipt=judgment(g,spec,'a')
        self.assertRaises(ValueError,g.reviewed_advance,*spec,[dict(receipt,notices={})])
        outcome=g.reviewed_advance(*spec,[receipt])
        self.assertEqual(outcome['due_closed'],['a','b'])
        self.assertEqual(Guard10.restore(g.snapshot()).resolve('a','work')['use'],'act')

    def test_background_only(self):
        g=action_example()
        g.advance('02',[dict(notice(),title='10001 observation; follow-up')],{},{})
        self.assertEqual(g.due(),{})
        self.assertEqual(g.resolve('a','work')['use'],'act')

    def test_notice_alias_and_negation(self):
        g=action_example()
        negative=dict(notice(),title='10001 not retracted',body='10001 has not been withdrawn')
        g.advance('02',[negative],{},{})
        self.assertFalse(g.due())
        alias=dict(doc('10001','03'),id='10003',origin='10001')
        adverse=dict(id='10004',title='10003 is withdrawn',utc='03',
                     body='10003 withdrawn.')
        g.advance('03',[alias,adverse],{'x':row('x',source='10003')},{})
        self.assertEqual(g.bank.alias['10003'],'10001')
        self.assertEqual(g.resolve('a','work')['action_review'],['10004'])
        self.assertEqual(g.resolve('x','work')['action_review'],['10004'])
        self.assertEqual(Guard10.restore(g.snapshot()).due(),g.due())

    def test_holds_expire_and_approved_text_must_match(self):
        g=Guard10()
        g.advance('01',[doc('10001')],{'a':row('a',source='10001',until='03')},{})
        g.advance('02',[notice()],{},{})
        self.assertIn('a',g.due())
        g.advance('03',[],{},{})
        self.assertFalse(g.due())
        self.assertFalse(g.resolve('a','work')['use'])
        g=action_example()
        g.advance('02',[notice()],{},{})
        spec=('03',[],{'a':row('a',source='10001')},{})
        g.reviewed_advance(*spec,[judgment(g,spec,'a')])
        g.advance('04',[],{'a':row('a',source='10001',text='different',pins={'10001':[2]})},{})
        self.assertEqual(g.resolve('a','work')['action_review'],['10002'])

    def test_time_permission_and_cycles(self):
        g=Guard10()
        g.advance('01',[doc('d')],{'a':row('a',until='03',purposes=['paper']),
                                   'b':row('b'),'c':row('c')},{'b':[['c']],'c':[['b']]})
        self.assertFalse(g.resolve('a','ops')['use'])
        self.assertEqual(g.resolve('a','paper')['use'],'act')
        self.assertEqual(set(g.due()),{'b','c'})
        with self.assertRaises((ValueError,AssertionError)):
            g.advance('02',[],{'a':row('a',purposes=['paper','ops'])},{})
        g.advance('03',[],{'a':row('a')},{})
        self.assertEqual(g.resolve('a','paper')['state'],'revoked')
        self.assertRaises(ValueError,g.advance,'04',[doc('c','05')],{},{})

    def test_ambiguous_alternatives(self):
        for vals in product(('valid','revoked','pending'),repeat=4):
            g=init('abcde',{'e':[['a','b'],['c','d']]})
            g.advance('02',[],{k:row(k,v) for k,v in zip('abcd',vals)},{})
            got=g.resolve('e','x')
            choices=[list(gr) for gr,vs in zip(('ab','cd'),(vals[:2],vals[2:])) if set(vs)=={'valid'}]
            self.assertEqual(got['state']=='valid',bool(choices))
            if choices:self.assertIn(got['support'],choices)

    def test_six_snapshots(self):
        logs=migration()
        self.assertEqual([x['count'] for x in logs],[16,16,37,58,74,86])
        self.assertEqual([len(x['held_active']) for x in logs],[0,3,3,3,3,3])
        for x in logs:
            self.assertEqual(x['count'],x['same_fact_state'])
            self.assertTrue(all(x[k] for k in ('original_unchanged','cold_equivalent',
                                               'retained_pins_rules_scope','only_target_suppressed')))


if __name__=='__main__':
    print(json.dumps(report(),ensure_ascii=False,sort_keys=True,indent=2))
