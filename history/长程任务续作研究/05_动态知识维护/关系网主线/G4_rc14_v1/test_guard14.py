"""Paired rc13/rc14 counterexamples and offline checks with explicit decisions."""
import json
import unittest

from network14 import Network14
from guard14 import Graph14, Reader14
from network13 import Network13
from test_demand13 import check, doc, row, window, screen, review, read

ACT = dict(reviewer='outside', reason='synthetic disposition')
SRC, ALIAS, NOTICE, NEXT = '10200', '10500', '10300', '10400'


def start(cls=Network14, rules=None):
    n = cls()
    docs = [doc(i) for i in range(10001, 10006)]
    rows = {k: row(k, i) for i, k in enumerate('abcde', 10001)}
    n.g.advance(window(1, docs).epoch, docs, rows, rules or {})
    screen(n.g)
    n.observe('memo', n.g.epoch, [(k, k, True) for k in rows], bindings={k:k for k in rows})
    return n, docs


def arrive(g, docs, item, keys=(), *, legacy=None):
    docs.append(item)
    g.advance(window(int(item['utc'][8:10]), docs).epoch, [item], {}, {})
    ticket = g.frontier()['ticket']
    if legacy is None:
        g.bound_sources(ticket, {item['id']: list(keys)}, **ACT)
    else:
        g.screen_changes(ticket, {item['id']: legacy}, **ACT)


def notice(day, target=SRC, sid=NOTICE):
    return doc(sid, day=day, title=target+' retracted', body='withdrawn')


def settle(g, sid, mode, lines=(1,), key='a'):
    g.settle_scope(g.scope_read(key, sid), verdict=mode, lines=list(lines), **ACT)


def register(n, docs, mode='use', day=2):
    arrive(n.g, docs, doc(SRC, day=day), 'a')
    settle(n.g, SRC, mode, [3])


def revoke(n, pins=None):
    r = row('a', 10001, state='revoked')
    if pins is not None:
        r['pins'] = pins
    n.g.advance(n.g.epoch, [], {'a':r}, {})


class Guard14Tests(unittest.TestCase):
    def cold(self, n):
        state = json.loads(json.dumps(n.checkpoint()))
        other = Network14.restore(state)
        self.assertEqual(other.checkpoint(), state)
        self.assertIs(type(other.g), Graph14)
        self.assertIs(type(other.reader), Reader14)
        self.assertIs(other.reader.g, other.g)
        return other

    def clear(self, g, sid=NOTICE):
        self.assertIn(sid, g.unsettled()['a'])
        self.assertEqual(g.book['alerts']['a'], [sid])
        with self.assertRaises(ValueError):
            g.request_use('a', 'do')
        old = g.alert_ticket('a')
        settle(g, sid, 'unchanged')
        with self.assertRaises(ValueError):
            g.clear_alert('a', old, {sid:[1]}, **ACT)
        g.clear_alert('a', g.alert_ticket('a'), {sid:[1]}, **ACT)
        self.assertIn('a', g.book['watch'][sid])
        self.assertFalse(g.resolve('a', 'do')['can_authorize'])

    def test_late_withdrawal_before_approval_and_repair_rc13(self):
        for cls in (Network13, Network14):
            with self.subTest(version=cls.__name__):
                n, docs = start(cls)
                register(n, docs)
                plan = n.plan_history('do', sources=[SRC])
                self.assertEqual(plan['visited'], [] if cls is Network13 else ['a'])
                old = n.g.request_use('a', 'do')
                arrive(n.g, docs, notice(3))
                self.assertEqual(n.g.plan_checks('do', ['a'])['waiting'], ['a'])
                if cls is Network13:
                    self.assertFalse(n.g.unsettled())
                    with self.assertRaisesRegex(ValueError, 'earlier withdrawal'):
                        n.g.request_use('a', 'do')
                    with self.assertRaisesRegex(ValueError, 'no notice'):
                        n.g.alert_ticket('a')
                    n = Network14(n.g, n.d)
                g = self.cold(n).g
                self.clear(g)
                self.assertEqual(g.plan_checks('do', ['a'])['check'], ['a'])
                with self.assertRaises(ValueError):
                    g.review_use(old, actor='r', reason='old', decision='yes', cited=old['pins'])
                q = g.request_use('a', 'do')
                self.assertEqual((q['pins'][SRC], q['pins'][NOTICE]), ([3], [1]))
                with self.assertRaises(ValueError):
                    g.review_use(q, actor='r', reason='missing', decision='yes', cited={SRC:[3]})
                self.assertTrue(check(g)['can_authorize'])

    def test_order_alias_and_unrelated_claim(self):
        for order in ('wn', 'nw', 'wan', 'wna', 'nwa'):
            with self.subTest(order=order):
                n, docs = start()
                self.assertTrue(check(n.g, 'b')['can_authorize'])
                for day, letter in enumerate(order, 2):
                    if letter == 'w':
                        register(n, docs, day=day)
                    if letter == 'n':
                        arrive(n.g, docs, notice(day, ALIAS if 'a' in order else SRC))
                    if letter == 'a':
                        arrive(n.g, docs, dict(doc(SRC, day=day), id=ALIAS, origin=SRC))
                    n = self.cold(n)
                for sid in [SRC] + ([ALIAS] if 'a' in order else []):
                    self.assertEqual(n.plan_history('do', sources=[sid])['visited'], ['a'])
                self.assertEqual(set(n.g.unsettled()), {'a'})
                self.assertTrue(n.g.resolve('b','do')['can_authorize'])
                self.clear(n.g)
                g = self.cold(n).g
                self.assertEqual(g.book['watch'][SRC], ['a'])
                self.assertTrue(check(g)['can_authorize'])

    def test_reprint_of_cleared_notice_only(self):
        n, docs = start()
        register(n, docs)
        arrive(n.g, docs, notice(3))
        self.clear(n.g)
        receipts = check(n.g)['receipts']
        n = self.cold(n)
        # A new arrival still requires screening. Once screened, an exact
        # reprint of this already examined notice preserves the original vote.
        reprint = dict(notice(4), id=ALIAS, origin=NOTICE)
        docs.append(reprint)
        n.g.advance(window(4, docs).epoch, [reprint], {}, {})
        self.assertFalse(n.g.resolve('a', 'do')['can_authorize'])
        screen(n.g)
        n = self.cold(n)
        self.assertEqual(n.g.bank.alias[ALIAS], NOTICE)
        self.assertFalse(n.g.unsettled())
        self.assertFalse(n.g.book['alerts'])
        self.assertEqual(n.g.resolve('a', 'do')['receipts'], receipts)
        # Equal text alone cannot inherit a disposition for another original.
        arrive(n.g, docs, notice(5, sid=NEXT))
        self.assertFalse(n.g.resolve('a', 'do')['can_authorize'])
        self.clear(n.g, NEXT)
        self.assertTrue(check(n.g)['can_authorize'])

    def test_screen_then_withdrawal_and_withdrawal_of_notice(self):
        n, docs = start()
        arrive(n.g, docs, doc(SRC, day=2), legacy={'a':[3]})
        self.assertEqual(n.plan_history('do', sources=[SRC])['visited'], ['a'])
        settle(n.g, SRC, 'unchanged')
        arrive(n.g, docs, notice(3, NOTICE, NEXT))
        arrive(n.g, docs, notice(4))
        self.clear(n.g)
        self.assertEqual(n.plan_history('do', sources=[NOTICE])['visited'], ['a'])
        g = self.cold(n).g
        self.clear(g, NEXT)
        self.assertTrue({SRC, NOTICE, NEXT} <= check(g)['use_lines']['a'].keys())

    def test_bundle_failure_rolls_back_reverse_links_and_prior_notices(self):
        n, docs = start()
        arrive(n.g, docs, notice(2))
        arrive(n.g, docs, doc(SRC, day=3), 'ab')
        g = n.g
        item = g.scope_bundle(SRC, ['a', 'b'])
        votes = {k:dict(reason='required line', lines=[3], verdict='use') for k in 'ab'}
        prior = g.snapshot()
        with self.assertRaises(ValueError):
            g.settle_bundle(item, dict(votes, b=dict(votes['b'], lines=[22])), reviewer='r')
        self.assertEqual(g.snapshot(), prior)
        g.settle_bundle(item, votes, reviewer='r')
        self.assertEqual(g.book['watch'][SRC], ['a', 'b'])
        self.assertEqual(g.book['alerts'], {'a':[NOTICE], 'b':[NOTICE]})
        settle(g, NOTICE, 'unchanged')
        g = self.cold(n).g
        self.assertEqual(set(g.unsettled()), {'b'})
        g.clear_alert('a', g.alert_ticket('a'), {NOTICE:[1]}, **ACT)
        self.assertTrue(check(g)['can_authorize'])
        self.assertFalse(g.resolve('b', 'do')['can_authorize'])

    def test_alternative_survives_joint_branch_waits(self):
        n, docs = start(rules={'c':[['a','b']], 'd':[['a'], ['b']]})
        for key in 'abcde':
            self.assertTrue(check(n.g, key)['can_authorize'])
        register(n, docs)
        arrive(n.g, docs, notice(3))
        g = self.cold(n).g
        self.assertEqual(g.resolve('d', 'do')['support'], ['b'])
        self.assertFalse(g.resolve('c', 'do')['can_authorize'])
        self.assertTrue(g.resolve('e', 'do')['can_authorize'])
        self.clear(g)
        self.assertTrue(check(g)['can_authorize'])
        self.assertFalse(g.resolve('c', 'do')['can_authorize'])
        self.assertTrue(check(g, 'c')['can_authorize'])

    def test_fact_withdrawal_counterexample_and_retry(self):
        for cls in (Network13, Network14):
            with self.subTest(version=cls.__name__):
                n, docs = start(cls)
                register(n, docs, 'fact')
                revoke(n)
                z = window(2, docs)
                if cls is Network13:
                    settle(n.g, SRC, 'corrected')
                    self.assertFalse(n.g.unsettled())
                    self.assertNotIn(SRC, n.query(z, ['a'], 'do')['shown'])
                    # An already settled parent snapshot must still show the lines.
                    restored = Network14(n.g, n.d)
                    self.assertEqual(restored.query(z, ['a'], 'do')['shown'][SRC], [1, 3])
                    continue
                n = self.cold(n)
                before = n.g.snapshot()
                for lines in ([1], [3]):
                    with self.assertRaises(ValueError):
                        settle(n.g, SRC, 'corrected', lines)
                    self.assertEqual(n.g.snapshot(), before)
                self.assertEqual(n.g.unsettled()['a'][SRC]['stage'], 'fact')
                q = n.query(z, ['a'], 'do')
                self.assertEqual(q['shown'][SRC], [3])
                self.assertIn('3|line '+SRC, q['text'])
                self.assertEqual(q['held'], {'a':'revoked'})
                self.assertEqual(q['usable'], [])
                revoke(n, {SRC:[3]})
                with self.assertRaises(ValueError):
                    settle(n.g, SRC, 'corrected', [1])
                settle(n.g, SRC, 'corrected', [3])
                n = self.cold(n)
                self.assertFalse(n.g.unsettled())
                self.assertEqual(n.query(z, ['a'], 'do')['shown'][SRC], [3])
                self.assertFalse(n.g.resolve('a', 'do')['can_authorize'])

    def test_corrected_valid_requires_receipt_and_new_vote(self):
        n, docs = start()
        register(n, docs, 'fact')
        n.g.advance(n.g.epoch, [], {'a':row('a', SRC, text='amended')}, {})
        with self.assertRaises(ValueError):
            settle(n.g, SRC, 'corrected', [1])
        settle(n.g, SRC, 'corrected', [3])
        self.assertFalse(n.g.resolve('a', 'do')['can_authorize'])
        self.assertTrue(check(n.g)['can_authorize'])

    def test_withdrawn_packet_budget_supplements_and_version(self):
        n, docs = start()
        review(n, read(n, extra={'10005':[3]}))
        check(n.g, 'b')
        register(n, docs, 'fact')
        revoke(n)
        n = self.cold(n)
        z = window(2, docs)
        q = n.query(z, ['a'], 'do')
        self.assertEqual(q['shown'], {'10001':[1,3], '10005':[3], SRC:[3]})
        self.assertNotIn('10005', n.query(z, ['a'], 'other')['shown'])
        self.assertEqual(n.query(z, ['a'], 'do', limit=q['tokens']), q)
        short = n.query(z, ['a'], 'do', limit=q['tokens']-1)
        self.assertEqual(short['required_with_previous'], {'a':q['tokens']})
        self.assertEqual(short['pending'], {'a':'budget'})
        self.assertEqual((short['shown'], short['covered'], short['usable']), ({}, [], []))
        both = n.query(z, ['b', 'a'], 'do')
        short = n.query(z, ['b', 'a'], 'do', limit=both['tokens']-1)
        self.assertEqual(short['covered'], ['b'])
        self.assertEqual(short['pending'], {'a':'budget'})
        self.assertNotIn(SRC, short['shown'])
        self.assertNotIn('3|line '+SRC, short['text'])
        altered = [dict(d, body='changed') if d['id']==SRC else d for d in docs]
        with self.assertRaises(ValueError):
            n.query(window(2, altered), ['a'], 'do')


if __name__ == '__main__':
    unittest.main()
