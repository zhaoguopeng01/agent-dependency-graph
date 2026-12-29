"""Integration and rejection tests for the original v3 snapshot, offline only."""
import json
import unittest
from unittest.mock import patch

from stategraph.state import (
    dependency_candidates_v3,
    extraction_v3,
    recomputation_v3,
    revision_v3,
)

from sg.v3check import _extraction_fixture, run_check


class V3Checks(unittest.TestCase):
    def test_full_synthetic_update(self):
        with patch("socket.socket.connect", side_effect=AssertionError("unexpected network call")):
            result = run_check()
        self.assertTrue(result["passed"])
        self.assertEqual(result["mode"], "synthetic_offline_fixed_model_responses")
        self.assertEqual(result["state_count"], 3)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(len(result["modules"]), 9)
        self.assertEqual(len(result["checks"]), 13)
        self.assertEqual({name.rsplit(".", 1)[1] for name in result["calls"]}, set(result["checks"]))
        self.assertEqual(result["calls"]["stategraph.state.extraction_v3.parse_extraction_v3"], 3)
        edge = result["dependency"]
        self.assertEqual(edge["relation"], "DERIVED_FROM")
        self.assertEqual(edge["final_decision"], "STRICT_DEPENDENCY")
        self.assertEqual(result["statuses"][edge["prerequisite"]], "HISTORICAL")
        self.assertEqual(result["statuses"][edge["dependent"]], "STALE")
        self.assertEqual(result["recomputation"]["target_state_id"], edge["dependent"])
        self.assertEqual([i["number"] for i in result["current_inputs"]], ["24"])
        self.assertEqual(result["recomputation"]["input_provenance"], result["current_inputs"])
        self.assertEqual(result["recomputation"]["value"], "12")
        self.assertEqual(result["negative_checks"], {"ambiguous_direction": True, "strict_but_holds": True})
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_nonexistent_basis_rejected(self):
        source = "Orchid crate half volume is 9 liters."
        raw = _extraction_fixture(source, "half volume", "9 liters", "Unstated unit size")
        with self.assertRaisesRegex(ValueError, "derivation_basis_text"):
            extraction_v3.parse_extraction_v3(raw, case_id="LOCAL_NEGATIVE", observation_id="x",
                                              source_text=source)

    def test_missing_revision_rejected(self):
        with self.assertRaisesRegex(ValueError, "omitted incoming states"):
            revision_v3.normalize_revision_output({"decisions": []},
                                                  incoming_states=[{"state_id": "new"}],
                                                  existing_states=[], source_text="new")

    def test_unknown_candidate_rejected(self):
        result = dependency_candidates_v3.normalize_candidate_output(
            {"pairs": [{"state_id_a": "x", "state_id_b": "missing", "reason": "Missing endpoint"}]},
            states=[],
        )
        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual(len(result["rejected_model_proposals"]), 1)

    def test_old_alias_cannot_be_used(self):
        with self.assertRaisesRegex(ValueError, "unknown CURRENT numeric input"):
            recomputation_v3.calculate("OLD / 2", {"N": "24"})

    def test_bad_arithmetic_fails_the_check(self):
        with patch.object(recomputation_v3, "calculate", return_value="9"):
            result = run_check()
        self.assertFalse(result["checks"]["calculate"])
        self.assertFalse(result["passed"])
