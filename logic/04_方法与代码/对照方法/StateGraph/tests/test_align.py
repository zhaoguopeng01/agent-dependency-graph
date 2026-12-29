"""Only fabricated IDs and outputs are used for alignment tests."""

from copy import deepcopy
import unittest

from sg.align import AlignmentError, align
from sg.metrics import score


def inputs():
    row = {
        "case_id": "fiction", "benchmark_version": "StateChangeBench-v5",
        "history": [{"id": "h1"}, {"id": "h2"}, {"id": "extra"}, {"id": "h3"}],
        "old_states": [{"state_id": "s3", "evidence_id": "h3"},
                       {"state_id": "s1", "evidence_id": "h1"},
                       {"state_id": "s2", "evidence_id": "h2"}],
        "new_observation": {"id": "later"},
        "new_states": [{"state_id": "replacement", "evidence_id": "later"}],
    }
    prediction = {
        "case_id": "fiction", "run_id": "a",
        "statuses": {"Alpha": "CURRENT", "Gamma": "STALE", "Beta": "NEEDS_RECOMPUTE"},
        "observations": {"Beta": "h2", "Gamma": "h1", "Alpha": "h3"},
        "invalidated": ["Gamma", "Beta"], "alt_support": ["Alpha"],
        "edges": [["Gamma", "Beta", "DEPENDS_ON", "STRICT"],
                  ["Beta", "Alpha", "DERIVED_FROM", "WEAK"]],
    }
    return row, prediction


class IDAlignmentTests(unittest.TestCase):
    def test_success_with_unused_history_and_permuted_ids(self):
        row, pred = inputs()
        before = deepcopy((row, pred))
        out = align(row, pred)
        self.assertEqual((row, pred), before)
        self.assertEqual(out, {
            "case_id": "fiction", "run_id": "a",
            "statuses": {"s1": "STALE", "s2": "NEEDS_RECOMPUTE", "s3": "CURRENT"},
            "invalidated": ["s1", "s2"], "alt_support": ["s3"],
            "edges": [["s1", "s2", "DEPENDS_ON", "STRICT"],
                      ["s2", "s3", "DERIVED_FROM", "WEAK"]],
        })
        gold = dict(case_id="fiction", states=["s1", "s2", "s3"], depth=1, roots=["s1"],
                    targets=["s2"], preserved=["s3"], strict_pairs=[["s1", "s2"]])
        self.assertEqual(score([gold], [out])["by_depth"]["D1"]["tp"], 1)

    def test_only_evidence_ids_are_used(self):
        row, pred = inputs()
        del pred["edges"]
        row["history"] = [item for item in row["history"] if item["id"] != "extra"]
        expected = align(row, pred)
        self.assertNotIn("edges", expected)
        row.update(gold_keep_states=["bogus"], gold_status_after={"s1": "bogus"})
        row["history"].reverse()
        row["old_states"].reverse()
        self.assertEqual(align(row, pred), expected)

    def test_reject_missing_extra_or_ambiguous_predictions(self):
        for code, obs in (
            ("incomplete_alignment", {"Alpha": "h3", "Beta": "h2"}),
            ("incomplete_alignment", {"Alpha": "h3", "Beta": "h2", "Delta": "extra", "Gamma": "h1"}),
            ("incomplete_alignment", {"Alpha": "h3", "Beta": "h2", "Gamma": "unknown"}),
            ("duplicate_source", {"Alpha": "h3", "Beta": "h3", "Gamma": "h1"}),
            ("ambiguous_source", {"Alpha": ["h3", "h2"], "Beta": "h2", "Gamma": "h1"}),
            ("ambiguous_source", {"Alpha": None, "Beta": "h2", "Gamma": "h1"}),
            ("replacement_source", {"Alpha": "later", "Beta": "h2", "Gamma": "h1"}),
            ("replacement_node", {"replacement": "h3", "Beta": "h2", "Gamma": "h1"}),
        ):
            row, pred = inputs()
            pred.update(observations=obs, statuses=dict.fromkeys(obs, "CURRENT"))
            with self.subTest(code=code, obs=obs), self.assertRaises(AlignmentError) as caught:
                align(row, pred)
            error = caught.exception
            self.assertEqual((error.case_id, error.run_id, error.code), ("fiction", "a", code))

    def test_reject_inconsistent_references(self):
        for key, index, field, value in (
            ("old_states", 0, "state_id", "s2"), ("old_states", 0, "evidence_id", "h1"),
            ("old_states", 0, "evidence_id", "outside"),
            ("old_states", 0, "evidence_id", ["h1", "h3"]),
            ("history", 0, "id", "h2"), ("new_states", 0, "state_id", "s1"),
            ("new_states", 0, "evidence_id", "h3"),
        ):
            row, pred = inputs()
            row[key][index][field] = value
            with self.subTest(key=key, field=field, value=value), self.assertRaises(AlignmentError):
                align(row, pred)

    def test_reject_unmapped_or_malformed_fields(self):
        for field, value, code in (
            ("invalidated", ["Ghost"], "unknown_node"),
            ("invalidated", ["replacement"], "replacement_node"),
            ("invalidated", ["Gamma", "Gamma"], "invalid_output"),
            ("edges", [["Beta", "replacement", "DEPENDS_ON", "STRICT"]], "replacement_node"),
            ("edges", [["Beta", "Ghost", "DEPENDS_ON", "WEAK"]], "unknown_node"),
            ("edges", [["Gamma", "Beta"]], "invalid_output"),
            ("alt_support", ["replacement"], "replacement_node"),
            ("statuses", {"Alpha": "CURRENT"}, "node_mismatch"),
            ("observations", None, "missing_provenance"),
            ("case_id", "other", "case_mismatch"),
        ):
            row, pred = inputs()
            pred[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(AlignmentError) as caught:
                align(row, pred)
            self.assertEqual(caught.exception.code, code)


if __name__ == "__main__":
    unittest.main()
