"""Invented scenarios, no inference. Only test_reference reads the v5 reference."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from fairbench import METHODS, audit_v5, evaluate, make_plan, receipt, seal, strict_loads
from fairbench.common import scorers


def synthetic(depth, *, empty=False, case=None):
    """A synthetic out-of-service power supply feeding a short dependency chain."""
    history = [{"id": "H0", "text": "Supply Z is available."}]
    root = "s0"
    status = {root: "current" if empty else "stale"}
    edges, paths, targets = [], [], []
    paths.append(dict(state_id=root, depth=0, effect="scoped_suspend" if empty else "stale"))
    labels = ("Supply Z", "Relay A", "Light B", "Sensor C")
    for i in range(1, depth + 1):
        key, parent = f"s{i}", f"s{i-1}"
        history.append({"id": f"H{i}", "text": f"{labels[i]} requires {labels[i-1]}."})
        edges.append(dict(edge_id=f"e{i}", prerequisite=parent, dependent=key,
                          relation="DEPENDS_ON", strength="STRICT"))
        status[key] = "current" if empty else "stale"
        if not empty:
            paths.append(dict(state_id=key, depth=i, effect="stale", via_prerequisite=parent,
                              relation="DEPENDS_ON"))
            targets.append(key)
    status["p"] = "current"
    history.append({"id": "P", "text": "The room has a north window."})
    old = [{"state_id": s, "evidence_id": h["id"]} for s, h in zip(status, history, strict=True)]
    change = "Supply Z is briefly offline on Sunday." if empty else "Supply Z is offline indefinitely."
    stratum = ("D0", "D1", "D2", "D3_PLUS")[depth]
    return dict(case_id=case or f"lamp-{depth}", benchmark_version="StateChangeBench-v5",
                history=history, new_observation={"id": "U", "text": change},
                old_states=old, new_states=[{"state_id": "n", "evidence_id": "U"}],
                depth_stratum=stratum, gold_topology=dict(structural_depth=depth,
                                                         stratum=stratum, root_state_id=root),
                root_revisions=[dict(old_state_id=root, new_state_id="n",
                                    effect="scoped_suspend" if empty else "invalidate")],
                gold_propagated_invalidated_states=targets,
                gold_direct_invalidated_states=[] if empty else [root],
                gold_invalidated_states=[] if empty else [root] + targets,
                gold_keep_states=list(status) if empty else ["p"], gold_uncertain_states=[],
                gold_downweighted_states=[], gold_scoped_override_states=[root] if empty else [],
                gold_status_after=status, dependency_edges=edges, gold_propagation=paths)


def fixtures():
    return [synthetic(i) for i in range(4)]


def example(row, run, selected=()):
    # Fixed artificial flags, chosen by each test, never a prediction on the real corpus.
    sources = {"node-" + h["id"]: h["id"] for h in row["history"]}
    return dict(case_id=row["case_id"], run_id=run, observations=sources,
                statuses={n: "STALE" if h in selected else "CURRENT" for n, h in sources.items()},
                invalidated=[n for n, h in sources.items() if h in selected], alt_support=[])


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.rows = fixtures()
        self.plan = make_plan(self.rows, ["r1"])
        self.preds = [example(r, "r1", ["H0", "H1"]) for r in self.rows]

    def batch(self, first=None):
        return [seal(self.plan, name, first if not i and first is not None else self.preds)
                for i, name in enumerate(METHODS)]

    def rejected(self, batch):
        result = evaluate(self.plan, batch, self.rows)
        self.assertFalse(result["eligible"])
        self.assertTrue(result["errors"])
        self.assertEqual(result["scores"], {})

    def test_reference(self):
        audit = audit_v5()
        self.assertEqual(audit["totals"]["targets"], 52)
        a, b = audit["E010"].values()
        self.assertAlmostEqual(a["fp_lower"], 28.0203197, places=5)
        self.assertAlmostEqual(b["fp_lower"], 19.82128275, places=5)
        self.assertEqual((a["fp_upper"], b["fp_upper"]), (16.8705, 14.1975))
        self.assertEqual((a["fp_upper_direct_only_plus_unmapped"],
                          b["fp_upper_direct_only_plus_unmapped"]), (18.8705, 16.1975))
        self.assertTrue(all(x["incompatible_under_local_assumptions"] for x in (a, b)))
        self.assertTrue(all(x["still_incompatible"] for x in (a, b)))

    def test_all_five(self):
        result = evaluate(self.plan, self.batch(), self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        self.assertEqual(set(result["scores"]), set(METHODS))
        for scores in result["scores"].values():
            self.assertAlmostEqual(scores["all_f1"], (100 + 200/3 + 50)/3)
            self.assertEqual(scores["under_inv"], 50)
            self.assertEqual(scores["over_inv"], 0)

    def test_multiple_runs_pool_counts_not_f1(self):
        # Two D1 tasks. One has no downstream targets but a false positive in r2.
        self.rows.append(synthetic(1, empty=True, case="scoped exception"))
        self.plan = make_plan(self.rows, ["r1", "r2"])
        self.preds = []
        for run in self.plan["run_ids"]:
            for i, row in enumerate(self.rows):
                selected = [] if i == 4 else ["H0", "H1", "H2", "H3"]
                if i == 1 and run == "r1":
                    selected = []
                if i == 4 and run == "r2":
                    selected = ["H1"]
                if i == 0 and run == "r2":
                    selected = ["P"]
                self.preds.append(example(row, run, selected))
        result = evaluate(self.plan, self.batch(), self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        s = result["scores"]["g60"]
        self.assertEqual(s["by_depth"]["D0"]["fp"], 1)
        self.assertEqual(s["by_depth"]["D1"]["f1"], 50)  # 1 TP, 1 FP, 1 FN
        self.assertEqual(s["all_f1"], 75)  # 2 D1 cases, 1 D2, 1 D3+
        self.assertEqual(s["counts"], {"over": 2, "preserved": 14, "under": 1, "targets": 12})
        self.assertAlmostEqual(s["over_inv"], 100 / 7)
        self.assertAlmostEqual(s["under_inv"], 100 / 12)

    def test_scoped_root_is_not_fp_and_still_counts_for_over(self):
        self.rows[1] = synthetic(1, empty=True)
        self.plan = make_plan(self.rows, ["r1"])
        self.preds[1] = example(self.rows[1], "r1")
        self.preds[1]["statuses"]["node-H0"] = "STALE"
        result = evaluate(self.plan, self.batch(), self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        s = result["scores"]["g60"]
        self.assertEqual(s["by_depth"]["D1"]["fp"], 0)
        self.assertIsNone(s["by_depth"]["D1"]["f1"])
        self.assertIsNone(s["all_f1"])
        self.assertFalse(result["primary_defined"])
        self.assertEqual(s["counts"]["over"], 1)
        self.assertEqual(s["counts"]["preserved"], 6)

    def test_non_target_not_preserved_is_fp_not_over(self):
        r = self.rows[1]
        r["gold_keep_states"] = []
        r["gold_downweighted_states"] = ["p"]
        self.plan = make_plan(self.rows, ["r1"])
        self.preds[1] = example(r, "r1", ["H0", "H1", "P"])
        result = evaluate(self.plan, self.batch(), self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        s = result["scores"]["g60"]
        self.assertEqual(s["by_depth"]["D1"]["fp"], 1)
        self.assertEqual(s["counts"]["over"], 0)

    def test_historical_only_if_explicitly_invalidated(self):
        self.preds[1]["statuses"]["node-H1"] = "HISTORICAL"
        for marked in [True, False]:
            if not marked:
                self.preds[1]["invalidated"].remove("node-H1")
            result = evaluate(self.plan, self.batch(), self.rows)
            self.assertTrue(result["eligible"], result["errors"])
            self.assertEqual(result["scores"]["g60"]["by_depth"]["D1"]["tp"], int(marked))

    def test_mixed_method_output_order_and_internal_names(self):
        changed = deepcopy(self.preds)
        for pred in changed:
            for k in ("observations", "statuses"):
                pred[k] = {"x_" + key: v for key, v in reversed(pred[k].items())}
            pred["invalidated"] = ["x_" + n for n in pred["invalidated"]]
        result = evaluate(self.plan, self.batch(first=changed[::-1]), self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        self.assertEqual(result["scores"]["g60"], result["scores"]["cup_cascade"])
        self.assertEqual(result["mappings"]["g60"][0]["nodes"][1],
                         {"node": "x_node-H1", "observation": "H1", "state": "s1"})

    def test_recount_rejects_wrong_score_even_if_all_arms_match(self):
        make_gold, align, score = scorers()

        def drift(*args):
            result = score(*args)
            result["all_f1"] += 1
            return result

        with patch("fairbench.protocol.scorers", return_value=(make_gold, align, drift)):
            self.rejected(self.batch())

    def test_reference_projection_only_after_all_seals(self):
        with patch("fairbench.protocol.scorers", side_effect=AssertionError("early label access")):
            self.rejected(self.batch()[:-1])
            batch = self.batch()
            batch[-1]["predictions"][1]["statuses"]["node-H0"] = "HISTORICAL"
            self.rejected(batch)

    def test_independent_input_and_output_copies(self):
        batch = self.batch()
        self.preds[2]["statuses"]["node-P"] = "UNCERTAIN"
        self.assertEqual(batch[0]["predictions"][2]["statuses"]["node-P"], "CURRENT")
        self.assertTrue(evaluate(self.plan, batch, self.rows)["eligible"])

    def test_sources_need_not_cover_every_observation(self):
        row = self.rows[1]
        row["history"].insert(0, {"id": "former", "text": "Past status was corrected."})
        self.plan = make_plan(self.rows, ["r1"])
        self.assertTrue(evaluate(self.plan, self.batch(), self.rows)["eligible"])
        bad = deepcopy(self.preds)
        bad[1]["observations"]["extra"] = "former"
        bad[1]["statuses"]["extra"] = "CURRENT"
        self.rejected(self.batch(first=bad))

    def test_alignment_duplicate_missing_or_new_source(self):
        for invalid in ["H0", "U", "absent", ["H0", "H1"]]:
            with self.subTest(invalid=invalid):
                bad = deepcopy(self.preds)
                bad[1]["observations"]["node-H1"] = invalid
                self.rejected(self.batch(first=bad))

    def test_contradictory_or_invalid_labels(self):
        for status in ["CURRENT", "DOWNWEIGHT", "UNCERTAIN", "TYPO"]:
            bad = deepcopy(self.preds)
            bad[1]["statuses"]["node-H1"] = status
            self.rejected(self.batch(first=bad))
        bad = deepcopy(self.preds)
        bad[1]["invalidated"] = ["node-H0"]
        self.rejected(self.batch(first=bad))

    def test_duplicates_and_missing_methods_or_cases(self):
        batch = self.batch()
        self.rejected(batch[:-1])
        self.rejected(batch + [batch[0]])
        self.rejected(self.batch(first=self.preds[1:]))
        self.rejected(self.batch(first=self.preds[1:] + [self.preds[1]]))
        self.plan = make_plan(self.rows, ["r1", "r2"])
        self.rejected(self.batch())  # even if all methods lack the same run

    def test_plan_reference_and_bundle_drift(self):
        batch = self.batch()
        with patch("fairbench.protocol.implementation_digest", return_value="changed"):
            self.rejected(batch)
        bad = deepcopy(batch)
        bad[0]["predictions"][0]["statuses"]["node-H0"] = "HISTORICAL"
        self.rejected(bad)
        self.rows[0]["gold_keep_states"] = []
        self.rejected(batch)
        self.rows = fixtures()
        self.plan["max_calls_per_case_run_method"] += 1
        self.rejected(batch)

    def test_no_real_cases_or_model_registration(self):
        for ids in [[], ["r", "r"], [""]]:
            with self.assertRaises(ValueError):
                make_plan(self.rows, ids)
        for methods in [["g60", "g60"], ["g60"], ["g60", "paper"]]:
            with self.assertRaises(ValueError):
                make_plan(self.rows, ["r1"], methods=methods)
        with self.assertRaises(ValueError):
            make_plan([synthetic(0, case="SCB_777")], ["r1"])

    def _publication(self, i):
        row = self.rows[i]
        return {k: row[k] for k in ("history", "new_observation")}

    def test_receipts(self):
        batch = []
        for method in METHODS:
            records = [receipt(self.plan, method, p, self._publication(i), calls=2 + i)
                       for i, p in enumerate(self.preds)]
            batch.append(seal(self.plan, method, self.preds, receipts=records))
        result = evaluate(self.plan, batch, self.rows)
        self.assertTrue(result["eligible"], result["errors"])
        self.assertEqual(result["evidence"], "publication_record")
        self.rejected([self.batch()[0]] + batch[1:])
        self.rejected([seal(self.plan, "g60", self.preds, receipts=batch[1]["receipts"])] + batch[1:])
        for field, value in [("model", "unexpected"), ("reasoning", "wrong"), ("tokens", 1),
                             ("cost_microusd", True), ("semantic_retries", 1),
                             ("stop", "after_query"), ("calls", 129)]:
            records = deepcopy(batch[0]["receipts"])
            records[0][field] = value
            self.rejected([seal(self.plan, "g60", self.preds, receipts=records)] + batch[1:])

    def test_receipt_uses_only_actual_material(self):
        public = self._publication(3)
        for inp in [dict(public, query="not yet"), dict(public, case_id="wrong"),
                    dict(public, history=public["history"][::-1]),
                    dict(public, new_observation={"id": "U", "text": "altered"}),
                    dict(public, new_observation=dict(public["new_observation"], answer="leak")),
                    self.rows[3]]:
            with self.assertRaises(ValueError):
                receipt(self.plan, "g60", self.preds[3], inp)
        for calls in [-1, 129, True, 2.1]:
            with self.assertRaises(ValueError):
                receipt(self.plan, "g60", self.preds[3], public, calls=calls)

    def test_strict_json(self):
        for s in ['{"x":{"dup":0,"dup":1}}', '{"v":NaN}', '1e999', 'Infinity']:
            with self.assertRaises(ValueError):
                strict_loads(s)


if __name__ == "__main__":
    unittest.main()
