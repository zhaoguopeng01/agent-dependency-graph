"""Offline tests for the actual rc13 entry, including archived counterexamples."""
import unittest
from itertools import product

from local13 import *
from inheritance13 import archive, synthetic, historical, planner, screen_fixture, approve
from network13 import Network13
from network12 import Network12
from network11 import candidate_receipt
from test_graph9 import row, doc


def fixture(keys='abc', groups=None, **changes):
    n = Network13()
    rows = {k: row(k, **changes.get(k, {})) for k in keys}
    n.g.advance('01', [doc('d')], rows, groups or {})
    screen_fixture(n.g)
    return n


class Inheritance(unittest.TestCase):
    def test_legacy_record_seals(self):
        saved = archive()
        self.assertEqual((saved['prior_records'], saved['G4_records']), (9361, 2907))
        self.assertEqual(saved['G3_saved_packet_failures'], 3)
        self.assertEqual(len(saved['design_checks']), 14)

    def test_actual_functions_and_live_reader(self):
        checked = synthetic()
        self.assertGreaterEqual(checked['verified_functions'], 20)
        self.assertEqual(checked['after_challenge'], [])

    def test_real_snapshots_and_no_action_without_review(self):
        tests = historical()
        self.assertEqual([tests[t]['pending_scope'] for t in ('2', '6')], [44, 90])
        self.assertTrue(all(t['reconstructed'] and not t['reviewed_actions'] for t in tests.values()))

    def test_legacy_planner_and_full_oracle(self):
        r = planner()
        self.assertEqual((r['queries'], r['uses']), (192, 27))
        self.assertEqual((r['scope_batches_including_initial'], r['scope_items']), (3, 1))

    def test_all_two_pair_alternatives(self):
        groups = {'e': [['a', 'b'], ['c', 'd']], 'f': [['e']]}
        n = fixture('abcdef', groups)
        for k in 'abcdef':
            self.assertTrue(approve(n.g, k, groups=groups.get(k, [[]]))['can_authorize'])
        state = n.checkpoint()
        for case in product(('valid', 'pending', 'revoked'), repeat=4):
            g = Network13.restore(state).g
            g.advance('02', [], {k: row(k, status) for k, status in zip('abcd', case)}, {})
            valid = {k for k, status in zip('abcd', case) if status == 'valid'}
            expected = {'a','b'} <= valid or {'c','d'} <= valid
            for k in 'ef':
                self.assertEqual(g.resolve(k, 'check')['can_authorize'], expected, case)

    def test_cycle_loses_only_grounded_support(self):
        n = fixture(groups={'b': [['a'], ['c']], 'c': [['b']]})
        for k in 'abc':
            self.assertTrue(approve(n.g, k, groups=n.g.rules[k] or [[]])['can_authorize'])
        n.g.advance('02', [], {'a': row('a', 'revoked')}, {})
        g = Network13.restore(n.checkpoint()).g
        self.assertEqual(g.status('check'), dict(a='revoked', b='pending', c='pending'))
        self.assertFalse(g.plan_checks('check', ['a'])['check'])

    def test_reprint_does_not_supply_independent_support(self):
        claims = [dict(id=k, rank=1, scope='experiment', decision='a', **{'from': '01'})
                  for k in ('d', 'e')]
        for other, expected in ((doc('e'), 'valid'), (doc('e', origin='d'), 'pending')):
            n = Network13()
            r = row('a', authority=dict(claims=claims, groups=[['d','e']]),
                    evidence=['d:1','e:1'], pins={'d':[1], 'e':[1]})
            n.g.advance('01', [doc('d'), other], {'a': r}, {})
            screen_fixture(n.g)
            self.assertEqual(n.g.inspect_fact('a', 'check')['state'], expected)

    def test_no_permission_escalation_or_premise_replacement(self):
        n = fixture(groups={'c': [['a','b']]})
        for k in 'abc':
            approve(n.g, k)
        fake = row('c', prior_requires=[['a','b']], rule_review='I approve')
        n.g.advance('02', [], {'c': fake, 'a': row('a', scope='other')}, {'c': [['a']]})
        self.assertEqual(n.g.rules['c'], [['a','b']])
        self.assertEqual(n.g.status('check'), dict(a='pending', b='valid', c='pending'))

    def test_clock_is_enforced_without_new_documents(self):
        n = fixture(groups={'b': [['a']]}, a={'from':'02', 'until':'04'})
        self.assertEqual(n.g.status('check')['a'], 'future')
        n.g.advance('02', [], {}, {})
        for k in 'abc':
            approve(n.g, k)
        n.g.advance('04', [], {}, {})
        self.assertEqual(n.g.status('check'), dict(a='revoked', b='pending', c='valid'))

    def test_abort_and_replay(self):
        n = fixture()
        approve(n.g, 'a')
        before = n.checkpoint()
        for src, changes in ((doc('e', '03'), {}), (dict(doc('d'), body='other'), {}),
                             (doc('e','02'), {'a': row('a', pins={'e':[9]})})):
            with self.assertRaises(ValueError):
                n.g.advance('02', [src], changes, {})
            self.assertEqual(n.checkpoint(), before)
            self.assertTrue(n.g.resolve('a','check')['can_authorize'])
        with self.assertRaises(ValueError):
            Network13.restore(dict(before, sha='broken'))

    def test_legacy_use_migration_retains_extra_lines_and_challenge(self):
        old = Network12()
        old.g.advance('01', [doc('d')], {'a': row('a')}, {})
        q = old.g.request_use('a', 'check', extra={'d':[2]})
        old.g.review_use(q, actor='fixture', reason='requires both', decision='yes', cited=q['pins'])
        old.g.challenge('a', 'scope uncertain', reviewer='fixture')
        start = old.checkpoint()
        n = Network13(old.g)
        screen_fixture(n.g)
        g = Network13.restore(n.checkpoint()).g
        self.assertFalse(g.resolve('a','check')['can_authorize'])
        req = g.request_use('a','check')
        self.assertIn('scope uncertain', req['text'])
        self.assertEqual(req['pins'], {'d':[1,2]})
        self.assertEqual(start, old.checkpoint())
        with self.assertRaises(ValueError):
            g.review_use(q, actor='fixture', reason='reused', decision='yes', cited=q['pins'])

    def test_section_is_not_an_automatic_dependency(self):
        n = fixture()
        parts = [('a','# 仅供内部使用',True), ('b','记录。',True), ('c','继续观测。',True)]
        n.extract('draft', '01', parts, [candidate_receipt(parts, [], 'fixture')])
        self.assertTrue(n.section_read('draft')['items'])
        self.assertFalse(n.section_read('draft')['can_authorize'])
        self.assertFalse(n.g.rules['b'])
        self.assertFalse(n.g.resolve('b','check')['can_authorize'])

    def test_stale_panel_ticket_cannot_close_a_fresh_disagreement(self):
        n = fixture()
        parts = [('a', '情况。', True), ('b', '安排。', True)]
        pair = [candidate_receipt(parts, [dict(src='a', dst='b', kind=k, basis='x')], str(i))
                for i, k in enumerate(('范围', '支撑'))]
        n.extract('draft','01',parts,pair,threshold=2)
        item, = n.discrepancy_read('draft')['items']
        n.extract('draft','01',parts,pair,threshold=2)
        cold = Network13.restore(n.checkpoint())
        with self.assertRaises(ValueError):
            cold.record_review('draft', item['ticket'], 'fixture', 'stale')
        fresh, = cold.discrepancy_read('draft')['items']
        self.assertEqual(len(fresh['changes']), 2)
        cold.record_review('draft', fresh['ticket'], 'fixture', 'current')
        self.assertFalse(cold.g.resolve('b','check')['can_authorize'])


if __name__ == '__main__':
    unittest.main()
