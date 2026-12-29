"""Synthetic arithmetic and interface checks only. No benchmark records."""

import json
import unittest

from sg.metrics import score


def example(case_id="c", depth=1):
    return dict(case_id=case_id, depth=depth, roots=["a"],
                targets=["b"] if depth else [], preserved=["c"], strict_pairs=[],
                states=["a", "b", "c", "d"])


def prediction(case_id="c", run_id="r", invalidated=()):
    return dict(case_id=case_id, run_id=run_id,
                statuses={s: "STALE" if s in invalidated else "CURRENT" for s in "abcd"},
                invalidated=list(invalidated), alt_support=[])


class MetricTests(unittest.TestCase):
    def test_counts_are_pooled_before_f1(self):
        g = example()
        scores = score([g], [prediction(run_id="1", invalidated="ab"),
                             prediction(run_id="2", invalidated="acd")])
        d1 = scores["by_depth"]["D1"]
        self.assertEqual((1, 2, 1, 40.0), (d1["tp"], d1["fp"], d1["fn"], d1["f1"]))
        self.assertEqual((1, 2), (d1["cases"], d1["observations"]))
        self.assertAlmostEqual(d1["precision"], 100 / 3)
        self.assertEqual(d1["recall"], 50.0)
        self.assertIsNone(scores["all_f1"])
        self.assertEqual(scores["over_inv"], 50.0)
        self.assertEqual(scores["under_inv"], 50.0)
        self.assertEqual(scores["detail"][1]["fp_ids"], ["c", "d"])
        self.assertEqual(scores["detail"][1]["over_ids"], ["c"])
        self.assertEqual(scores["detail"][1]["fn_ids"], ["b"])
        json.dumps(scores, allow_nan=False)

    def test_case_count_weighting_and_d0_exclusion(self):
        # Synthetic sets with 100%, 0%, 2/3 F1 across the three positive strata.
        gold, predictions = [], []
        for d, n in enumerate((10, 15, 15, 10)):
            for i in range(n):
                c = f"dummy-{d}-{i}"
                gold.append(example(c, d))
                predictions.append(prediction(c, invalidated=("ac", "ab", "a", "abc")[d]))
        result = score(gold, predictions)
        self.assertAlmostEqual(result["all_f1"], (15 * 100 + 10 * 200 / 3) / 40)
        self.assertEqual(result["by_depth"]["D0"]["fp"], 10)
        self.assertEqual(result["over_inv"], 40.0)
        self.assertEqual(result["under_inv"], 37.5)
        self.assertEqual(result, score(gold[::-1], predictions[::-1]))

    def test_depth_three_plus_and_local_weights(self):
        gold = [example(str(d), d) for d in (1, 2, 3, 7)]
        preds = [prediction(str(d), invalidated="b" if d < 3 else "") for d in (1, 2, 3, 7)]
        s = score(gold, preds)
        self.assertEqual(s["by_depth"]["D3+"]["cases"], 2)
        self.assertEqual(s["all_f1"], 50)
        self.assertEqual(s["root_noncurrent_proxy"], 0)
        self.assertEqual(s["by_depth"]["D1"]["f1"], 100)

    def test_zero_denominators(self):
        g = example(depth=0)
        g.update(preserved=[], roots=[])
        s = score([g], [prediction()])
        for metric in ("under_inv", "over_inv", "cvr", "edge_f1_proxy",
                       "root_noncurrent_proxy", "all_f1"):
            self.assertIsNone(s[metric])
        for bucket in s["by_depth"].values():
            self.assertIsNone(bucket["f1"])
        s = score([example()], [prediction()])
        self.assertIsNone(s["by_depth"]["D1"]["precision"])
        self.assertEqual(s["by_depth"]["D1"]["f1"], 0)

    def test_reference_pairs_and_support_change_cvr(self):
        g = example()
        g["strict_pairs"] = [["a", "b"], ["a", "c"], ["b", "d"]]
        g["edges"] = [[a, b, "DEPENDS_ON", "STRICT"] for a, b in g["strict_pairs"]]
        g["edges"].extend([["a", "d", "DERIVED_FROM", "STRICT"],
                           ["b", "c", "DEPENDS_ON", "WEAK"]])
        p = prediction(invalidated="a")
        p.update(alt_support=["c"], edges=[])
        p["statuses"]["b"] = "UNCERTAIN"
        s = score([g], [p])
        self.assertEqual(s["cvr"], 50)
        self.assertEqual(s["detail"][0]["activated"], [["a", "b"], ["b", "d"]])
        self.assertEqual(s["detail"][0]["violations"], [["b", "d"]])
        self.assertEqual(s["edge_f1_proxy"], 0)
        self.assertEqual(s["under_inv"], 100)
        p["alt_support"] = ["b", "d", "c"]
        self.assertIsNone(score([g], [p])["cvr"])

    def test_cvr_is_pooled_by_activated_pair(self):
        g = example()
        g["strict_pairs"] = [["a", "b"], ["a", "c"]]
        p1 = prediction(run_id="1", invalidated="abc")
        p2 = prediction(run_id="2", invalidated="a")
        p2["alt_support"] = ["c"]
        s = score([g], [p1, p2])
        self.assertAlmostEqual(s["cvr"], 100 / 3)
        self.assertEqual(s["counts"]["activated"], 3)

    def test_explicit_set_and_status_rules(self):
        p = prediction(invalidated="b")
        p["statuses"].update(a="STALE", b="NEEDS_RECOMPUTE", c="HISTORICAL", d="DOWNWEIGHT")
        s = score([example()], [p])
        self.assertEqual(s["by_depth"]["D1"]["f1"], 100)
        self.assertEqual(s["root_noncurrent_proxy"], 100)
        p["invalidated"].append("c")
        self.assertEqual(score([example()], [p])["over_inv"], 100)

    def test_typed_edge_proxy_uses_all_depths(self):
        g = example(depth=0)
        g["edges"] = [["a", "b", "DEPENDS_ON", "WEAK"], ["b", "c", "DERIVED_FROM", "STRICT"]]
        p = prediction()
        p["edges"] = [g["edges"][0], ["b", "c", "DERIVED_FROM", "WEAK"]]
        self.assertEqual(score([g], [p])["edge_f1_proxy"], 50)

    def test_reject_incomplete_runs_and_duplicate_rows(self):
        g, p = example(), prediction()
        malformed = [
            ([], []), ([g], []), ([g, g], [p]), ([g], [p, p]),
            ([g], [p, prediction("extra")]), ([g, example("x")], [p]),
            ([g, example("x")], [p, prediction("x"), prediction(run_id="2")]),
            ([g], [p, dict(p, run_id="2", edges=[])]),
        ]
        for gold, predictions in malformed:
            with self.subTest(gold=gold, predictions=predictions), self.assertRaises(ValueError):
                score(gold, predictions)

    def test_reject_invalid_labels_and_outputs(self):
        for update in [dict(depth=True), dict(depth=-1), dict(depth=0), dict(roots=["b"]),
                       dict(preserved=["b"]), dict(states=["a", "a"]), dict(case_id=" "),
                       dict(strict_pairs=[["a", "z"]]), dict(strict_pairs=[["a", "a"]]),
                       dict(strict_pairs=[["a", "b"]], edges=[]), dict(states="abcd")]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                score([dict(example(), **update)], [prediction()])
        for update in [dict(statuses={}), dict(statuses=dict(prediction()["statuses"], b="OTHER")),
                       dict(invalidated=["c"]), dict(invalidated=["x"]), dict(invalidated=["b", "b"]),
                       dict(statuses=dict(prediction()["statuses"], c="STALE")), dict(alt_support=["z"]),
                       dict(edges=[["a", "x", "DEPENDS_ON", "STRICT"]]),
                       dict(edges=[["a", "b", "NONE", "WEAK"]]), dict(run_id=1)]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                score([example()], [dict(prediction(), **update)])


if __name__ == "__main__":
    unittest.main()
