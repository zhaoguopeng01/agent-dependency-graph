"""Offline checks of the sealed static cases and scoring boundaries."""
import json
from unittest import TestCase
from unittest.mock import patch

import audit_static14 as audit


class Static(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(audit.trials.tr.bridge.gpt_api, 'complete', side_effect=AssertionError):
            cls.result = audit.report()

    def test_six_static_receipts_only(self):
        t = audit.trials
        with patch.object(t, 'one', wraps=t.one) as replay:
            self.assertEqual(json.loads(json.dumps(self.result)), audit.report())
        self.assertEqual([c.args for c in replay.call_args_list],
                         [(('static', k, a),) for k in ('9', '13', 'wrong2') for a in ('direct', 'action')])
        self.assertFalse(any(c.kwargs for c in replay.call_args_list))
        costs = self.result['cost']
        self.assertEqual((costs['direct']['total'], costs['action']['total']), (7124, 7447))
        self.assertEqual(costs['combined'], dict(calls=6, input=9559, output=5012, reason=2350,
                                                cached=0, total=14571))
        self.assertEqual(self.result['reused_tokens'], dict(rc11_extraction=23117, rc13_probe=17474))

    def test_new_directions(self):
        sample = self.result['additional']
        self.assertEqual(sample['n'], 27)
        self.assertEqual(sample['labels'], {'明确': 7, '不成立': 14, '模糊': 2, '分歧': 4})
        for arm, kept in [('direct', 1), ('action', 2)]:
            a = sample[arm]
            self.assertEqual((a['clear_retained'], a['clear_excluded'], a['false_confirmed']),
                             (kept, 7 - kept, 0))
            for label, n in sample['labels'].items():
                confirmed = kept if label == '明确' else 0
                self.assertEqual(a['confusion'][label], {'明确': confirmed, '待核': 0, '排除': n - confirmed})

    def test_legacy_gaps_preserve_disagreement(self):
        rows = self.result['legacy_missing']
        self.assertEqual([(r['pair'], r['label']) for r in rows], [
            (['13', '3@577', '3@512'], '明确'), (['13', '3@869', '3@60'], '分歧'),
            (['9', '2@216', '2@249'], '明确')])
        self.assertTrue(all(r['direct'] == r['action'] == '排除' for r in rows))

    def test_controls_use_rejudgment_and_keep_reverse_distinct(self):
        controls = self.result['controls']
        self.assertEqual(controls['labels'], {'明确': 9, '不成立': 1, '模糊': 2})
        self.assertTrue(all(r['origin'] == 'rc6_pair_check' for r in controls['rows']))
        for arm, ambiguous in [('direct', 2), ('action', 1)]:
            self.assertEqual(controls[arm]['clear_retained'], 7)
            self.assertEqual(controls[arm]['confusion']['模糊']['明确'], ambiguous)
            self.assertEqual(controls[arm]['false_confirmed'], 0)
        rows = {tuple(r['pair']): r for r in controls['rows'] + self.result['additional']['rows']}
        self.assertEqual(len(rows), 39)
        self.assertEqual(rows['9', '2@249', '2@57']['label'], '模糊')
        self.assertEqual(rows['9', '2@57', '2@249']['label'], '明确')

    def test_defer_unknown_and_false_positive_are_distinct(self):
        vals = [('明确', '待核'), ('明确', '排除'), ('不成立', '明确'), ('未判', '明确')]
        a = audit._score([dict(label=k, direct=v) for k, v in vals], 'direct')
        self.assertEqual((a['clear_retained'], a['clear_deferred'], a['clear_excluded'],
                          a['clear_not_confirmed'], a['false_confirmed']), (0, 1, 1, 2, 1))
        self.assertEqual(a['confusion']['未判']['明确'], 1)
        with self.assertRaises(ValueError):
            audit._score([dict(label='模糊', direct='未判')], 'direct')

    def test_reject_swapped_reference_or_missing_vote(self):
        outputs, _ = audit._receipts()
        probe = audit._sealed(13, 'probe_result.json')
        pair = probe['additional'][0]['pair']
        pair[1:] = reversed(pair[1:])
        with self.assertRaisesRegex(ValueError, 'directed triple'):
            audit._directions(outputs, probe)
        del outputs['9', 'action']['e1']
        with self.assertRaisesRegex(ValueError, 'different static pool'):
            audit._directions(outputs, audit._sealed(13, 'probe_result.json'))
