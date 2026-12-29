"""Regression checks on sealed archives and synthetic rankings alone."""
from unittest import TestCase
from unittest.mock import patch

import audit_targets14 as audit
import score11


def empty():
    return {arm: {e: [] for e in audit.SIZES} for arm in audit.ARMS}


class Targets(TestCase):
    def test_original_and_masked(self):
        numbers, original, masked, cost = audit._old()
        preds = {k: audit._sealed(11, f'runs/old/{k}/1/checked.json')['edges'] for k in score11.DOCS}
        self.assertEqual(original, score11._predict(preds)[1])
        self.assertEqual(original, masked)
        self.assertEqual((len(original), cost), (53, 7445))
        self.assertEqual(numbers['wrong2'], numbers['wrong3'])
        for ev in ('wrong2', 'wrong3'):
            old = audit._sealed(4, f'runs/{ev}/G.json')
            masked = audit._without_note(old)['input']
            self.assertEqual(old['input']['本期新增'], ['D', 'H'])
            self.assertEqual(masked['本期新增'], ['D'])
            self.assertEqual([r['id'] for r in masked['截至当前的原件']], list('ABCD'))

    def test_caps_without_references(self):
        with patch.object(audit, '_references', side_effect=AssertionError):
            self.assertEqual(audit.budgets(), {'9': 2, '13': 9, 'wrong2': 7, 'wrong3': 7})

    def test_rank_and_underfill(self):
        p = empty()
        p['direct']['9'] = [6, 3, 1]
        p['direct']['wrong2'] = [2]
        r = audit.report(p)
        a = r['budgeted']['direct']
        self.assertEqual(a['positions']['9'], [6, 3])
        self.assertEqual(a['positions']['wrong3'], [])
        self.assertEqual((a['selected'], r['full']['direct']['selected']), (3, 4))
        self.assertEqual(r['budgeted']['action']['selected'], 0)
        self.assertEqual(p['direct']['9'], [6, 3, 1])

    def test_capacity_and_units(self):
        p = empty()
        p['action'] = {e: list(range(1, n + 1)) for e, n in audit.SIZES.items()}
        r = audit.report(p)
        all_rows = r['full']['action']
        self.assertEqual((all_rows['selected'], all_rows['legacy_dst_hit'],
                          all_rows['impact_dst_hit'], all_rows['impact_event_hit']), (54, 3, 21, 40))
        self.assertEqual((all_rows['rc5']['extra'], all_rows['rc7']['extra']), (36, 34))
        self.assertEqual(r['budgeted']['direct']['rc5']['missing_unknown'], 1)
        for name, ceiling in [('rc5', 15), ('rc7', 19)]:
            self.assertEqual(r['reference']['capacity'][name]['max_hit'], ceiling)
            for row in r['budgeted'].values():
                self.assertEqual(row[name]['hit'] + row[name]['avoidable_miss'], ceiling)

    def test_reject_invalid(self):
        for seq in ([0], [7], [1, 1], [True], ['1'], [1.0], None):
            p = empty()
            p['action']['9'] = seq
            with self.assertRaises(ValueError):
                audit.report(p)
        p = empty()
        del p['direct']['wrong3']
        with self.assertRaises(ValueError):
            audit.report(p)
