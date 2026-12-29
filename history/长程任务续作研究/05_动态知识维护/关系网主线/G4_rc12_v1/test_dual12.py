"""Offline score calibration, directional boundaries and accounting."""
import unittest
from unittest.mock import patch, call
import audit_dual12 as audit


class DualReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(audit.trials12, 'one', wraps=audit.trials12.one) as replay:
            cls.result = audit.report()
            cls.calls = replay.call_args_list

    def test_offline_only(self):
        self.assertEqual(self.calls, [call(k, j, False, 'live')
                         for j in (1, 2, 3) for k in audit.DOCS])
        self.assertEqual(self.result, audit.read(audit.HERE/'dual_result.json'))

    def test_legacy_calibration(self):
        old = self.result['old']
        self.assertEqual(old['stability'], audit.read(audit.P11/'compare_result.json')['old']['stability'])
        self.assertEqual(old['total'], 23117)
        self.assertEqual(old['stability']['lanes']['reviewable']['confirmed_all'], 58)
        self.assertEqual(old['stability']['events']['confirmed_all'], 39)
        self.assertEqual(len(self.result['changes']['legacy_false']['old_all']), 3)
        self.assertEqual(len(self.result['changes']['first_reference_miss']['old_all']), 3)

    def test_document_and_budget_partitions(self):
        for name in audit.METHODS:
            r = self.result[name]
            self.assertEqual(r['total'], sum(c['input']+c['output'] for c in r['cost']))
            docs = r['by_doc']
            self.assertEqual(r['total'], sum(d['total'] for d in docs.values()))
            for stage in ('semantic', 'reviewable', 'events'):
                reference = (r['stability']['events'] if stage == 'events'
                             else r['stability']['lanes'][stage])
                for metric in ('reference', 'confirmed_all', 'confirmed_any', 'intersection', 'union'):
                    self.assertEqual(reference[metric], sum(q[stage][metric] for q in docs.values()))
                for i in range(3):
                    self.assertEqual(reference['confirmed_each'][i],
                                     sum(q[stage]['confirmed_each'][i] for q in docs.values()))
            # Two times share the same document. Keep the events distinct.
            self.assertEqual(docs['wrong2']['events']['reference'], 30)
            self.assertEqual(docs['wrong2']['reviewable']['reference'], 16)

    def test_votes_and_unknowns_remain_separate(self):
        for name in audit.METHODS:
            result = self.result[name]
            for r in [result['stable'], result['union'], *(x['reviewable'] for x in result['rounds'])]:
                self.assertEqual(sum(r['checked'].values()), r['directions'])
                self.assertEqual(sum(r['additional'].values()), r['covered'])
                self.assertEqual(r['checked']['未判'], r['covered'] + len(r['uncovered']))
                self.assertEqual(len(r['rejected']), r['checked']['不成立'])
                self.assertEqual(len(r['additional_rejected']), r['additional'].get('不成立', 0))
        a = ('9', 'a', 'b')
        b = ('9', 'b', 'a')
        c = ('13', 'a', 'b')
        r = audit.coverage({a, b, c}, {a: '明确'}, {a: '不成立', b: '分歧'})
        self.assertEqual(r['checked']['未判'], 2)
        self.assertEqual(r['additional'], {'分歧': 1})
        self.assertEqual(r['uncovered'], [list(c)])

    def test_partial_repair_is_distinct(self):
        a, b, c, d = [('9', 'x', y) for y in 'abcd']
        before = [{a, b, c}, {a, b, c}, {a, b, c}]
        after = [{b, c, d}, {c, d}, {c, d}]
        changed = audit.changes(before, after)
        self.assertEqual(changed['fixed_every_round'], [list(a)])
        self.assertEqual(changed['fixed_some_rounds'], [list(b)])
        self.assertEqual(changed['persistent'], [list(c)])
        self.assertEqual(changed['newly_stable'], [list(d)])
        self.assertRaises(ValueError, audit.changes, before[:2], after)

    def test_failure_identities(self):
        for category in ('legacy_false', 'first_reference_miss', 'impacted_miss', 'additional_false'):
            changes = self.result['changes'][category]
            self.assertEqual(sorted(changes['fixed_every_round'] + changes['fixed_some_rounds']
                                    + changes['persistent']), changes['old_all'])
            self.assertEqual(sorted(changes['persistent'] + changes['newly_stable']), changes['dual_all'])
        for name in audit.METHODS:
            self.assertEqual(self.result['changes']['first_reference_miss'][name+'_all'],
                             self.result[name]['stability']['lanes']['reviewable']['never_reference'])
            self.assertEqual(self.result['changes']['legacy_false'][name+'_all'],
                             self.result[name]['stable']['rejected'])
            self.assertEqual(self.result['changes']['impacted_miss'][name+'_all'],
                             self.result[name]['stability']['events']['never_reference'])
        self.assertFalse(self.result['numeric_pass'])


if __name__ == '__main__':
    unittest.main()
