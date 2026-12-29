"""Projected-label checks. Real data are inspected only for batch invariants."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import unittest

from sg.gold import make_gold
from sg.metrics import score


def fixture():
    """Construct an unrelated synthetic graph using only the adapter fields."""
    return dict(
        case_id="artificial", benchmark_version="StateChangeBench-v5",
        depth_stratum="D1", gold_topology=dict(root_state_id="r", structural_depth=1, stratum="D1"),
        old_states=[dict(state_id=i) for i in ("r", "x", "y")], new_states=[dict(state_id="n")],
        root_revisions=[dict(old_state_id="r", new_state_id="n", effect="invalidate")],
        gold_direct_invalidated_states=["r"], gold_propagated_invalidated_states=["x"],
        gold_invalidated_states=["r", "x"], gold_keep_states=["y"],
        gold_uncertain_states=[], gold_downweighted_states=[], gold_scoped_override_states=[],
        gold_status_after={"r": "historical", "x": "stale", "y": "historical"},
        dependency_edges=[
            dict(edge_id="e1", prerequisite="r", dependent="x", relation="DEPENDS_ON", strength="STRICT"),
            dict(edge_id="e2", prerequisite="r", dependent="y", relation="DERIVED_FROM", strength="SOFT"),
        ],
        gold_propagation=[
            dict(state_id="r", depth=0, effect="historical"),
            dict(state_id="x", depth=1, effect="stale", via_prerequisite="r", relation="DEPENDS_ON"),
        ],
    )


class SyntheticGoldTests(unittest.TestCase):
    def test_projection_and_scoring(self):
        projected = make_gold([fixture()])
        self.assertEqual(projected[0]["states"], ["r", "x", "y"])
        self.assertEqual(projected[0]["targets"], ["x"])
        self.assertEqual(projected[0]["strict_pairs"], [["r", "x"]])
        self.assertIn(["r", "y", "DERIVED_FROM", "WEAK"], projected[0]["edges"])
        pred = dict(case_id="artificial", run_id="u", invalidated=["r", "x"], alt_support=[],
                    statuses={"r": "HISTORICAL", "x": "STALE", "y": "HISTORICAL"})
        scores = score(projected, [pred])
        self.assertEqual(scores["by_depth"]["D1"]["tp"], 1)
        self.assertEqual(scores["over_inv"], 0)
        self.assertEqual(scores["root_noncurrent_proxy"], 100)

    def test_scoped_root_is_preserved_but_never_a_downstream_fp(self):
        row = fixture()
        row["root_revisions"][0]["effect"] = "scoped_suspend"
        row.update(gold_direct_invalidated_states=[], gold_propagated_invalidated_states=[],
                   gold_invalidated_states=[], gold_keep_states=["r", "x", "y"],
                   gold_status_after=dict(r="current", x="current", y="historical"),
                   gold_scoped_override_states=["r"],
                   gold_propagation=[dict(state_id="r", depth=0, effect="scoped_suspend")])
        projected = make_gold([row])
        for declared in (["r"], []):
            pred = dict(case_id="artificial", run_id="u", invalidated=declared, alt_support=[],
                        statuses={"r": "STALE", "x": "CURRENT", "y": "HISTORICAL"})
            result = score(projected, [pred])
            self.assertIsNone(result["root_noncurrent_proxy"])
            self.assertIsNone(result["by_depth"]["D1"]["f1"])
            self.assertEqual(result["by_depth"]["D1"]["fp"], 0)
            self.assertAlmostEqual(result["over_inv"], 100 / 3)
            self.assertEqual(result["detail"][0]["over_ids"], ["r"])

    def test_uncertainty_path_is_not_an_invalidation(self):
        row = fixture()
        row["root_revisions"][0]["effect"] = "uncertain"
        for step in row["gold_propagation"]:
            step["effect"] = "uncertain"
        row.update(gold_direct_invalidated_states=[], gold_propagated_invalidated_states=[],
                   gold_invalidated_states=[], gold_uncertain_states=["x", "r", "n"],
                   gold_status_after=dict(r="uncertain", x="uncertain", y="historical"))
        case = make_gold([row])[0]
        self.assertEqual(case["targets"], [])
        self.assertEqual(case["direct_roots"], [])
        self.assertEqual(case["roots"], ["r"])
        self.assertEqual(case["depth"], 1)
        self.assertNotIn("n", case["states"])

    def test_reject_label_drift(self):
        for path, value in [
            (("benchmark_version",), "v4"), (("depth_stratum",), "D2"),
            (("gold_topology", "root_state_id"), "x"), (("old_states", 1, "state_id"), "r"),
            (("gold_keep_states",), ["x", "y"]), (("gold_status_after", "y"), "stale"),
            (("dependency_edges", 0, "strength"), "UNKNOWN"),
            (("dependency_edges", 0, "dependent"), "n"),
            (("gold_propagation", 1, "effect"), "historical"),
            (("gold_propagation", 1, "via_prerequisite"), "y"),
            (("gold_invalidated_states",), ["r"]), (("gold_propagated_invalidated_states",), []),
        ]:
            row = fixture()
            obj = row
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                make_gold([row])
        for rows in ([], [fixture(), fixture()], [{}]):
            with self.assertRaises(ValueError):
                make_gold(rows)


class FrozenBatchTests(unittest.TestCase):
    def test_v5_aggregate_invariants_only(self):
        source = (Path(__file__).resolve().parents[1] / "freeze/data/benchmarks"
                  / "statechangebench_cases_001_050_v5.jsonl")
        raw = source.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "77d9c6c90e01a5bc5c1838d64cf523bd828c9a88c6f13711586409b976f60725")
        rows = [json.loads(line) for line in raw.splitlines()]
        gold = make_gold(rows)
        self.assertEqual({r["case_id"] for r in gold}, {f"SCB_{i:03}" for i in range(1, 51)})
        self.assertEqual(Counter(r["depth"] for r in gold), {0: 10, 1: 15, 2: 15, 3: 10})
        for key, expected in dict(states=205, roots=50, direct_roots=44, targets=52,
                                  preserved=99, edges=87, strict_pairs=36).items():
            self.assertEqual(sum(len(r[key]) for r in gold), expected, key)
        self.assertEqual(sum(bool(r["targets"]) for r in gold), 29)
        self.assertEqual(sum(bool(set(r["roots"]) & set(r["preserved"])) for r in gold), 5)
        self.assertEqual(sum(e[3] == "WEAK" for r in gold for e in r["edges"]), 10)
        self.assertEqual(sum(r["gold_behavior"]["action_consequence"] for r in rows), 36)
        self.assertEqual(sum(bool(r["hard_negative_types"]) for r in rows), 16)
        self.assertEqual(sum(len(r["hard_negative_types"]) for r in rows), 17)


if __name__ == "__main__":
    unittest.main()
