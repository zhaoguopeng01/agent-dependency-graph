"""Only synthetic local fixtures. Assessors below are supplied decisions."""
from copy import deepcopy
import json
import unittest
from network13 import Network13
from network11 import candidate_receipt
from test_lookup10 import doc, row, window

ACT = dict(reviewer='independent', reason='synthetic history check')
EXTRA = {'10009': [3]}
PARTS = [(k, label, True) for k, label in zip('abcdefg', ['林', '山', '花', '树', '水', '果', '叶'])]
BINDINGS = {k: k for k, _, _ in PARTS}


def screen(g):
    f = g.frontier()
    g.screen_changes(f['ticket'], {i: {} for i in f['sources']}, **ACT)


def seed(*, rules=None, edges=(), overrides=None):
    n = Network13()
    docs = [doc(i) for i in range(10001, 10010)]
    z = window(1, docs)
    rows = {k:row(k, i) for i,k in enumerate(BINDINGS, 10001)}
    for k, change in (overrides or {}).items():
        rows[k].update(change)
    n.g.advance(z.epoch, docs, rows, rules or {})
    screen(n.g)
    n.extract('memo', z.epoch, PARTS, [candidate_receipt(PARTS, list(edges), 'old')],
              bindings=BINDINGS)
    return n, docs


def check(g, k='a', purpose='do', decision='yes'):
    q = g.request_use(k, purpose)
    return g.review_use(q, actor='outside', reason='synthetic review', decision=decision,
                        cited=q['pins'], groups=g.rules[k] or [[]])


def read(n, k='a', **args):
    return n.history_read('memo', k, 'do', **args)


def review(n, q, decision='relevant'):
    return n.review_history(q, decision=decision, **ACT)


def cold(n):
    before = json.loads(json.dumps(n.checkpoint()))
    b = Network13.restore(before)
    if before != b.checkpoint():
        raise AssertionError('cold drift')
    return b


class Demand(unittest.TestCase):
    def test_single_hop_and_reuse(self):
        e = dict(src='a', dst='b', kind='支撑', basis='first')
        f = dict(src='b', dst='c', kind='支撑', basis='second')
        n, _ = seed(edges=(e, f), rules={'d': [['a']], 'g': [['d']]})
        self.assertEqual(n.plan_history('do', ['a'])['visited'], list('abdg'))
        self.assertEqual(n.plan_history('do', requested=['c'])['visited'], ['c'])
        check(n.g, 'c')
        self.assertEqual(n.plan_history('do', requested=['c'])['reused'], ['c'])
        self.assertEqual(n.plan_history('do', requested=['c'])['check'], [])

    def test_only_hints(self):
        n, _ = seed()
        n.observe('free', n.g.epoch, PARTS)
        q = n.history_read('free', 'b', 'do')
        edge = dict(src='a', dst='b', kind='支撑', basis='candidate')
        saved = n.checkpoint()
        hit = n.history_hints(q, [edge])
        self.assertFalse(hit[0]['can_authorize'])
        for edges in ([edge, edge], [dict(edge, src='z')], [dict(edge, dst='c')],
                      [dict(edge, src='b')], [dict(edge, can_authorize=True)]):
            with self.assertRaises(ValueError):
                n.history_hints(q, edges)
        with self.assertRaises(ValueError):
            review(n, q, 'irrelevant')
        with self.assertRaises(ValueError):
            review(n, read(n))
        self.assertEqual(n.checkpoint(), saved)

    def test_local_extra_and_proof(self):
        n, docs = seed(rules={'b': [['a']]})
        for purpose in ('do', 'other'):
            for k in 'ab':
                check(n.g, k, purpose)
        facts = deepcopy(n.g.table)
        q = read(n, extra=EXTRA)
        self.assertIn('3|line 10009', q['text'])
        decision = review(n, q)
        self.assertFalse(decision['can_authorize'])
        self.assertEqual(decision['affected'], ['a','b'])
        self.assertEqual(n.g.table, facts)
        n = cold(n)
        g = n.g
        event = g.book['events'][decision['seq']-1]
        self.assertEqual(event['ticket'], q['ticket'])
        self.assertEqual(event['versions']['10009'][0], g.bank.docs['10009']['version'])
        self.assertIn('a', g.book['watch']['10009'])
        self.assertFalse(g.resolve('b','do')['can_authorize'])
        self.assertTrue(g.resolve('b','other')['can_authorize'])
        self.assertNotIn('10009', g.request_use('a','other')['pins'])
        req = g.request_use('a','do')
        with self.assertRaises(ValueError):
            g.review_use(req, actor='outside', reason='partial', decision='yes',
                         cited={'10001':[1,2,3]})
        check(g, decision='no')
        self.assertFalse(g.resolve('b','do')['can_authorize'])
        self.assertEqual(g.request_use('a','do')['pins']['10009'], [3])
        check(g)
        z = window(1, docs)
        visible = n.query(z, ['b'], 'do')
        self.assertEqual(visible['usable'], ['b'])
        self.assertEqual(visible['shown']['10009'], [3])
        self.assertEqual(n.query(z, ['b'], 'do', limit=visible['tokens']-1)['usable'], [])

    def test_ticket(self):
        n, _ = seed()
        q = read(n, extra=EXTRA)
        bad = read(n, extra=EXTRA, limit=q['needed']-1)
        self.assertEqual((bad['ticket'], bad['text'], bad['pins']), (None,'',{}))
        for faulty in (bad, dict(q, purpose='other'), dict(q, extra={'10009':[1]}),
                       dict(q, parents=['c']), dict(q, text=q['text']+'x'), dict(q, target='b')):
            with self.assertRaises(ValueError):
                review(n, faulty)
        for pins in ({'10009':[2]}, {'unused':[3]}, {'10009':[4]}, {'10009':[True]}):
            with self.assertRaises(ValueError):
                read(n, extra=pins)
        other = cold(n)
        other.g.challenge('b', 'verify', reviewer='outside')
        with self.assertRaises(ValueError):
            review(other, q)
        n = cold(n)
        review(n,q)
        with self.assertRaises(ValueError):
            review(n,q)

    def test_cross_branch_epoch_and_draft(self):
        n, _ = seed()
        a, b = cold(n), cold(n)
        a.g.challenge('d', 'verify', reviewer='outside')
        b.g.challenge('e', 'verify', reviewer='outside')
        with self.assertRaises(ValueError):
            review(b, read(a,extra=EXTRA))
        q = read(n, extra=EXTRA)
        for bindings in (BINDINGS, dict(BINDINGS,a='b')):
            a = cold(n)
            a.observe('memo', a.g.epoch, PARTS, bindings=bindings)
            with self.assertRaises(ValueError):
                review(a, q)
        n.g.advance(window(2,[]).epoch, [], {}, {})
        with self.assertRaises(ValueError):
            review(n,q)

    def test_missing_or_future(self):
        for field, value in (('at','9999'), ('body','x\ny\nnew')):
            n, _ = seed()
            q = read(n, extra=EXTRA)
            n.g.bank.docs['10009'][field] = value
            with self.assertRaises(ValueError):
                review(n,q)

    def test_unknown_persists(self):
        n, _ = seed()
        check(n.g)
        review(n, read(n, extra=EXTRA), 'unknown')
        n = cold(n)
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        self.assertTrue(check(n.g, 'a', 'other')['can_authorize'])
        with self.assertRaises(ValueError):
            n.g.request_use('a','do')
        q = read(n)
        self.assertEqual(q['extra'], EXTRA)
        review(n,q,'irrelevant')
        self.assertNotIn('10009', n.g.request_use('a','do')['pins'])
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])
        self.assertTrue(check(n.g)['can_authorize'])

    def test_detached_gap_explicit_carry(self):
        n, _ = seed()
        old = read(n, extra=EXTRA)
        review(n, old, 'unknown')
        with self.assertRaises(ValueError):
            read(n, carry=old['ticket'])
        n.observe('memo',n.g.epoch,[('new','改稿',True), ('b','山',True)],bindings={'new':'a','b':'b'})
        n = cold(n)
        gaps = n.plan_history('do',requested=['a'])['gaps']
        self.assertTrue(gaps[0]['detached'])
        ticket = gaps[0]['ticket']
        self.assertEqual(ticket,old['ticket'])
        review(n, read(n,'new'), 'irrelevant')
        with self.assertRaises(ValueError):
            check(n.g)
        with self.assertRaises(ValueError):
            read(n,'b',carry=ticket)
        with self.assertRaises(ValueError):
            n.history_read('memo','new','other',carry=ticket)
        q = read(n,'new',carry=ticket)
        self.assertEqual(q['extra'],EXTRA)
        self.assertEqual(q['prior']['original'],'林')
        review(n,q)
        n = cold(n)
        self.assertEqual(n.plan_history('do',requested=['a'])['gaps'], [])
        self.assertIn('10009',check(n.g)['use_lines']['a'])
        with self.assertRaises(ValueError):
            read(n,'new',carry=ticket)

    def test_open_history_not_offered_for_use(self):
        n, _ = seed(rules={'b': [['a']]})
        review(n, read(n, extra=EXTRA), 'unknown')
        n = cold(n)
        plan = n.g.plan_checks('do', ['a'])
        self.assertEqual(plan['check'], [])
        self.assertEqual(plan['waiting'], ['a','b'])
        self.assertIn('a', n.g.plan_checks('other', ['a'])['check'])
        review(n, read(n))
        self.assertEqual(n.g.plan_checks('do', ['a'])['check'], ['a'])
        self.assertEqual(n.plan_history('do', sources=['10009'])['visited'], ['a','b'])

    def test_old_withdrawal(self):
        n, docs = seed()
        check(n.g)
        withdrawal = doc(10100, day=2, title='10009 retracted', body='withdrawn')
        n.g.advance(window(2,docs+[withdrawal]).epoch, [withdrawal], {}, {})
        screen(n.g)
        n = cold(n)
        with self.assertRaises(ValueError):
            n.g.request_use('a', 'do', extra=EXTRA)
        r = review(n,read(n,extra=EXTRA))
        self.assertEqual(r['decision'], 'unknown')
        self.assertEqual(r['notices'], ['10100'])
        self.assertNotIn('10009', n.g.book['supplements']['a']['do'])
        n = cold(n)
        g = n.g
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        g.settle_scope(g.scope_read('a','10100'), verdict='unchanged', lines=[1], **ACT)
        with self.assertRaises(ValueError):
            g.request_use('a','do')
        g.clear_alert('a',g.alert_ticket('a'),{'10100':[1]}, **ACT)
        with self.assertRaises(ValueError):
            g.request_use('a','do')
        self.assertEqual(review(n,read(n))['decision'], 'relevant')
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        self.assertEqual(check(g)['use_lines']['a']['10100'], [1])

    def test_new_withdrawal(self):
        n, docs = seed()
        review(n,read(n,extra=EXTRA))
        n = cold(n)
        g = n.g
        check(g)
        check(g,'b')
        notice = doc(10100,day=2,title='10009 retracted',body='10009 withdrawn')
        g.advance(window(2,docs+[notice]).epoch,[notice],{},{})
        screen(g)
        self.assertEqual(set(g.unsettled()), {'a'})
        self.assertFalse(g.resolve('a','do')['can_authorize'])
        self.assertTrue(g.resolve('b','do')['can_authorize'])

    def test_late_alias(self):
        n, docs = seed()
        review(n, read(n,extra=EXTRA))
        check(n.g)
        notice = doc(10100,day=2,title='10500 retracted',body='withdrawn')
        n.g.advance(window(2,docs+[notice]).epoch,[notice],{},{})
        screen(n.g)
        n = cold(n)
        alias = dict(doc(10009,day=3), id='10500', origin='10009')
        n.g.advance(window(3,docs+[notice,alias]).epoch,[alias],{},{})
        screen(n.g)
        self.assertIn('a', n.g.unsettled())
        self.assertFalse(n.g.resolve('a','do')['can_authorize'])

    def test_required_fact_and_original_branches(self):
        n, docs = seed(rules={'d':[['a'],['b']], 'f':[['d']]})
        for k in 'abdf':
            check(n.g,k)
        q = read(n,'d',parents=['c'])
        result = review(n,q)
        self.assertTrue(result['fact_ticket'])
        n = cold(n)
        g = n.g
        self.assertEqual(g.rules['d'],[['a','c'],['b','c']])
        self.assertEqual(g.affected(keys=['c']),set('cdf'))
        self.assertFalse(g.resolve('f','do')['can_authorize'])
        self.assertFalse(g.resolve('c','do')['can_authorize'])
        for k in 'df':
            check(g,k)
        self.assertEqual(n.query(window(1,docs),['f'],'do')['usable'],['f'])
        g.challenge('a','changed action',reviewer='outside')
        self.assertEqual(g.resolve('d','do')['support'], ['b','c'])
        g.challenge('c','not for action',reviewer='outside')
        self.assertTrue(g.resolve('f','do')['can_authorize'])
        g.advance(window(2,docs).epoch, [], {'c':row('c',10003,state='revoked')},{})
        self.assertFalse(g.resolve('f','do')['can_authorize'])
        self.assertTrue(g.resolve('b','do')['can_authorize'])
        self.assertEqual(n.query(window(2,docs),['f'],'do')['usable'],[])

    def test_reject_invalid_parent(self):
        for rules, fields, parents in (({'a':[['b']]},{},['b']), ({'b':[['a']]},{},['b']),
                ({},{'b':{'state':'revoked'}},['b']), ({},{'a':{'reads':{'c':['text']}}},['b']),
                ({'a':[['c'], ['d']]},{'c':{'state':'revoked'}},['b'])):
            n, _ = seed(rules=rules, overrides=fields)
            q = read(n, parents=parents)
            prior = n.checkpoint()
            with self.assertRaises(ValueError):
                review(n,q)
            self.assertEqual(prior, n.checkpoint())

    def test_unresolved_source_scope(self):
        n, docs = seed()
        g = n.g
        d = doc(10700,day=2)
        g.advance(window(2,docs+[d]).epoch,[d],{},{})
        with self.assertRaises(ValueError):
            review(n, read(n, extra=EXTRA))
        g.bound_sources(g.frontier()['ticket'],{'10700':['b']},**ACT)
        with self.assertRaises(ValueError):
            review(n,read(n,'b',extra=EXTRA))
        with self.assertRaises(ValueError):
            review(n,read(n,parents=['c']))
        self.assertEqual(review(n,read(n,extra=EXTRA))['decision'],'relevant')
        self.assertTrue(check(g)['can_authorize'])
        self.assertFalse(g.resolve('b','do')['can_authorize'])


if __name__ == '__main__':
    unittest.main()
