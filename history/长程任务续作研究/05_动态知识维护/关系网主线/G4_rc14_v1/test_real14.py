"""Integration checks on copies of the S240422ed inputs and original edits."""
import unittest
from unittest.mock import patch

import real14 as audit
from network14 import Network14


class HistoricalFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from writer_s import Bill
        with patch.object(Bill, 'query', side_effect=AssertionError('transport forbidden')):
            cls.docs, cls.prior, cls.edits, cls.outputs, cls.info = audit.replay()
        cls.n = Network14()
        cls.refs, cls.proof = audit.exercise(
            cls.n, cls.docs, cls.prior, cls.edits, cls.outputs, cls.info)

    def setUp(self):
        self.net = audit.cold(self.n)

    def test_original_receipts_and_failure(self):
        self.assertEqual(self.info['delivered_bytes'], 7213)
        self.assertEqual(self.info['historical_state'], 'pending')
        self.assertEqual(self.info['shared_by'], ['G', 'H'])
        self.assertTrue(self.info['A'] and self.info['F'])
        self.assertEqual(audit.failed(), dict(status='over_output', accepted=False, delivered={}))

    def test_capture_includes_all_explicit_spans_and_no_times_or_coordinates(self):
        self.assertEqual((len(self.refs), sum(map(len, self.refs.values()))), (13, 19))
        self.assertEqual(self.net.state_of(audit.POINT)['anchors'],
                         {'36402': [[7, 16]], '36328': [[7, 15]]})
        self.assertEqual(self.net.state_of('data.md#19')['anchors'],
                         {'36273': [[13, 20]], '36298': [[12, 20]]})
        for key, sources in self.refs.items():
            for s in sources:
                self.assertFalse(self.net.intervene(key, removed=[s]))
            self.assertFalse(self.net.state_of(key)['can_authorize'])

    def test_co_read_does_not_connect_unrelated_rows(self):
        self.assertIn('36410', self.net.state_of(audit.POINT)['seen'])
        self.assertIn('36410', self.outputs['record.md'].splitlines()[10])
        self.assertEqual(self.net.source_changes(['36410']), ['36410'])
        self.net.file('36410', '', 'deleted')
        for key in [*self.refs, audit.CHECK, audit.COMPUTED]:
            self.assertTrue(audit.current(self.net, key))

    def test_real_set_and_append_have_different_inputs(self):
        self.net.file('T5/record.md', '', 'deleted')
        self.assertTrue(audit.current(self.net, audit.COMPUTED))
        self.net.file('T5/data.md', '', 'deleted')
        self.assertFalse(audit.current(self.net, audit.COMPUTED))
        self.assertFalse(audit.current(self.net, 'T6/data.md'))
        self.assertTrue(audit.current(self.net, 'T6/record.md'))

    def test_controlled_remove_one_sentence(self):
        self.assertEqual(self.proof['hfs'], '0.18±0.38')
        changed = {**self.docs, '36402': audit.without_correction(self.docs)}
        with self.assertRaisesRegex(ValueError, 'retraction'):
            audit.measure(changed, self.outputs)
        self.net.file('36402', changed['36402'])
        n = audit.cold(self.net)
        self.assertFalse(audit.current(n, audit.POINT))
        self.assertFalse(audit.current(n, audit.CHECK))
        self.assertTrue(audit.current(n, 'record.md#5'))
        # Same source, changed version, numerical rows themselves unchanged.
        self.assertFalse(audit.current(n, 'data.md#53'))
        # The second withdrawal sentence has no explicit citation to 36402.
        self.assertTrue(audit.current(n, audit.HIDDEN))
        self.assertTrue(audit.current(n, audit.COMPUTED))

    def test_explicit_reviewer_supplement(self):
        original = self.net.state_of(audit.HIDDEN)
        audit.supplement(self.net, self.docs, self.outputs, self.info['seen'])
        n = audit.cold(self.net)
        updated = n.state_of(audit.HIDDEN)
        self.assertNotEqual(original['version'], updated['version'])
        self.assertEqual(updated['anchors'], {'36328': [[14, 15]], '36402': [[9, 9]]})
        self.assertFalse(n.intervene(audit.HIDDEN, removed=['36402']))
        self.assertFalse(n.intervene(audit.HIDDEN, removed=['36328']))
        n.file('36402', audit.without_correction(self.docs))
        self.assertFalse(audit.current(n, audit.HIDDEN))

    def test_repeated_capture_preserves_reviewed_requirement(self):
        audit.supplement(self.net, self.docs, self.outputs, self.info['seen'])
        n = audit.cold(self.net)
        old = n.state_of(audit.HIDDEN)
        n.capture('data.md', self.outputs['data.md'], seen=self.info['seen'])
        self.assertFalse(n.intervene(audit.HIDDEN, removed=['36402']))
        self.assertEqual(n.state_of(audit.HIDDEN), old)

    def test_stale_original_cannot_be_refreshed_by_recapturing_old_text(self):
        audit.supplement(self.net, self.docs, self.outputs, self.info['seen'])
        before = {k: self.net.state_of(k) for k in [audit.POINT, audit.HIDDEN, audit.CHECK]}
        self.net.file('36402', audit.without_correction(self.docs))
        n = audit.cold(self.net)
        for path, text in self.outputs.items():
            n.capture(path, text, seen=self.info['seen'])
        n = audit.cold(n)
        for k, state in before.items():
            self.assertEqual(n.state_of(k), dict(state, current=False))
        self.assertTrue(audit.current(n, 'record.md#5'))

    def test_altered_conclusion_invalidates_old_calculation(self):
        bad = self.outputs['record.md'].replace('0.18±0.38', '0.28±0.38')
        self.net.capture('record.md', bad, seen=self.info['seen'])
        with self.assertRaisesRegex(ValueError, 'wrong difference'):
            audit.measure(self.docs, {**self.outputs, 'record.md': bad})
        self.assertFalse(audit.current(self.net, audit.CHECK))
        self.assertTrue(audit.current(self.net, 'record.md#5'))
        self.net.capture('record.md', self.outputs['record.md'], seen=self.info['seen'])
        self.assertFalse(audit.current(self.net, audit.CHECK))
        proof = audit.measure(self.docs, self.outputs)
        self.net.file(audit.CHECK, audit.fmt(proof), 'check', groups=[[audit.POINT]])
        self.assertTrue(audit.current(audit.cold(self.net), audit.CHECK))

    def test_deleted_text_is_not_a_live_result(self):
        lines = self.outputs['record.md'].splitlines()
        del lines[6]
        self.net.capture('record.md', '\n'.join(lines), seen=self.info['seen'])
        n = audit.cold(self.net)
        self.assertFalse(audit.current(n, audit.POINT))
        self.assertFalse(audit.current(n, audit.CHECK))
        self.assertTrue(audit.current(n, 'record.md#5'))


if __name__ == '__main__':
    unittest.main()
