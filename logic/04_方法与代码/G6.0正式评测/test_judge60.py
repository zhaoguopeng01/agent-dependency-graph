"""Synthetic tests only. None of the test cases use real benchmark observations."""
from copy import deepcopy
from itertools import product
import json
import unittest
from unittest.mock import patch

from fairbench.test_fairbench import fixtures, example, synthetic
from fairbench.common import scorers
import judge60 as j


def records(rows):
    return [dict(method=m, case_id=r["case_id"], run_id="r1", error=None,
                 prediction=example(r,"r1",("H1","H2","H3")))
            for m in j.ORDER for r in rows]


def assess(rows, attempts):
    report=j._evaluate(j._roster(attempts,tuple(r["case_id"] for r in rows)),rows)
    return json.loads(json.dumps(report,allow_nan=False))


class FiveTests(unittest.TestCase):
    def setUp(self):
        self.rows=fixtures()
        self.data=records(self.rows)
        # Speed up repeated structural checks, retain the production MC path in a separate test.
        patcher=patch.object(j,"BOOT_DRAWS",400)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_scalar_and_pair(self):
        result=assess(self.rows,self.data)
        self.assertTrue(result["eligible"])
        self.assertEqual(len(result["pairs"]),10)
        self.assertEqual(len(result["scores"]),5)
        self.assertEqual(result["scores"]["g60"]["all_f1"],100)
        self.assertEqual(result["scores"]["g60"]["under_inv"],0)
        pair=result["pairs"]["g60__cup_cascade"]
        self.assertEqual(pair["paired"]["bootstrap_95_pp"],[0.,0.])
        self.assertEqual(pair["paired"]["two_sided_unadjusted_p"],1)
        self.assertEqual(pair["positive_depth_exact_sets"]["both_exact"],3)
        self.assertEqual(pair["full_grid_outer_bounds_pp"],[0.,0.])
        self.assertEqual(pair["by_depth"],{d:1 for d in j.DEPTHS})
        self.assertEqual(result["bounds"]["g60"]["all_f1"],[100.,100.])
        self.assertEqual(result,assess(self.rows,list(reversed(self.data))))

    def test_missing_result_never_filled_and_diagnostics_are_joint(self):
        self.data[1].update(error="budget",prediction=None)
        self.data[6].update(error="transport",prediction=None)
        self.data[11].update(error="shared_failure")
        result=assess(self.rows,self.data)
        self.assertFalse(result["eligible"])
        self.assertEqual(result["scores"],{})
        self.assertEqual(result["common"]["case_ids"],["lamp-0"])
        self.assertEqual(result["pairs"]["g60__cup_cascade"]["case_ids"],["lamp-0","lamp-3"])
        self.assertIsNone(result["pairs"]["g60__cup_cascade"]["paired"]["delta_f1_pp"])
        self.assertEqual(result["coverage"]["g60"]["failure_counts"],{"execution/budget":1})
        self.assertTrue(result["coverage"]["stategraph"]["failures"][0]["partial_prediction_ignored"])
        self.assertAlmostEqual(result["bounds"]["g60"]["all_f1"][0],200/3)
        self.assertAlmostEqual(result["bounds"]["g60"]["under_inv"][1],100/6)
        self.assertAlmostEqual(result["bounds"]["g60"]["over_inv"][1],25)

    def test_none_aligned(self):
        for row in self.data:
            row.update(error=None,prediction=None)
        report=assess(self.rows,self.data)
        self.assertEqual(report["common"]["cases"],0)
        self.assertEqual(report["common"]["scores"],{})
        self.assertEqual(report["coverage"]["full_context"]["failed"],4)
        self.assertEqual(report["pairs"]["g60__edge_cascade"]["full_grid_outer_bounds_pp"],[-100,100])
        for name in j.ORDER:
            for k in ("over_inv","under_inv","all_f1"):
                self.assertEqual(report["bounds"][name][k],[0,100])

    def test_reject_roster_before_reference(self):
        with patch.object(j,"locked",side_effect=AssertionError("premature reference")), \
             patch.object(j,"CASES_V5",tuple(r["case_id"] for r in self.rows)):
            for data in [self.data[:-1],self.data+[self.data[1]],self.data[:-1]+[self.data[0]]]:
                self.assertEqual(j.judge(data)["scores"],{})
            for f,v in [("method","another"),("run_id","r2"),("case_id","different")]:
                data=deepcopy(self.data)
                data[0][f]=v
                self.assertFalse(j.judge(data)["eligible"])

    def test_identity_and_staleness_violations(self):
        self.data[0]["prediction"]["run_id"]="r0"
        self.data[1]["prediction"]["case_id"]="elsewhere"
        self.data[2]["prediction"]["statuses"]["node-H1"]="CURRENT"
        self.data[3]["prediction"]["invalidated"]=[]
        p=assess(self.rows,self.data)
        self.assertEqual(p["coverage"]["g60"]["aligned"],0)
        self.assertEqual(p["scores"],{})

    def test_alignment_refusal(self):
        pred=self.data[1]["prediction"]
        pred["observations"]["node-H1"]="H0"
        pred=self.data[2]["prediction"]
        pred["observations"]["node-H1"]="foreign"
        pred=self.data[3]["prediction"]
        pred["observations"]["node-H1"]="U"
        result=assess(self.rows,self.data)
        failures=result["coverage"]["g60"]["failures"]
        self.assertEqual([f["code"] for f in failures],
                         ["duplicate_source","incomplete_alignment","replacement_source"])
        self.assertEqual(failures[1]["missing_sources"],["H1"])
        self.assertEqual(failures[1]["extra_sources"],["foreign"])
        self.assertEqual(result["common"]["cases"],1)

    def test_independent_recount_failure_aborts(self):
        with patch.object(j,"crosscheck",side_effect=ValueError("drift")):
            with self.assertRaisesRegex(ValueError,"drift"):
                assess(self.rows,self.data)

    def test_observation_keyed_mapping(self):
        p=self.data[1]["prediction"]
        p["observations"]["node-H1"], p["observations"]["node-P"]="P","H1"
        result=assess(self.rows,self.data)
        self.assertTrue(result["eligible"])
        by_case=result["coverage"]["g60"]["detail"][1]
        self.assertEqual(by_case["fp_ids"],["p"])
        self.assertEqual(by_case["fn_ids"],["s1"])
        self.assertEqual(by_case["over_ids"],["p"])
        self.assertAlmostEqual(result["pairs"]["g60__stategraph"]["paired"]["delta_f1_pp"],-100/3)

    def test_empty_target_and_preserved_root(self):
        rows=self.rows+[synthetic(1,empty=True,case="backup")]
        data=records(rows)
        data[4]["prediction"]=example(rows[4],"r1",["H0","P"])
        result=assess(rows,data)
        s=result["scores"]["g60"]
        self.assertEqual(s["counts"]["over"],2)
        self.assertEqual(s["by_depth"]["D1"]["fp"],1)
        self.assertEqual(s["by_depth"]["D1"]["cases"],2)
        self.assertAlmostEqual(s["all_f1"],(2*200/3+200)/4)
        data[4]["prediction"]=None
        b=assess(rows,data)["bounds"]["g60"]
        self.assertAlmostEqual(b["over_inv"][1],100*3/7)
        self.assertEqual(b["by_depth"]["D1"]["unknown_possible_fp"],2)

    def test_exhaustive_small_bound_extrema(self):
        rows=self.rows+[synthetic(1,empty=True,case="backup")]
        data=records(rows)
        data[4]["prediction"]=None
        b=assess(rows,data)["bounds"]["g60"]
        make_gold,align,score=scorers()
        outcomes=[]
        for bits in product((False,True),repeat=3):
            chosen=[k for k,on in zip(["H0","H1","P"],bits) if on]
            preds=[r["prediction"] for r in data[:4]] + [example(rows[4],"r1",chosen)]
            outcomes.append(score(make_gold(rows),[align(row,p) for row,p in zip(rows,preds)]))
        for name in ("all_f1","over_inv","under_inv"):
            values=[o[name] for o in outcomes]
            for x,y in zip(b[name],[min(values),max(values)]):
                self.assertAlmostEqual(x,y)

    def test_bootstrap_undefined_count(self):
        rows=self.rows+[synthetic(1,empty=True,case="backup")]
        data=records(rows)
        for r in data:
            if r["case_id"]=="backup":
                r["prediction"]=example(rows[-1],"r1")
        pair=assess(rows,data)["pairs"]["g60__stategraph"]["paired"]
        self.assertGreater(pair["bootstrap_undefined"],0)
        self.assertEqual(pair["bootstrap_undefined_sensitivity_pp"],[-100,100])
        self.assertEqual(pair["bootstrap_95_pp"],[0,0])

    def test_paired_mc_and_undercoverage(self):
        rows=self.rows+[synthetic(2,case="other-"+str(i)) for i in range(16)]
        data=records(rows)
        for x,row in zip(data,rows):
            x["prediction"]=example(row,"r1")
        pair=assess(rows,data)["pairs"]["g60__stategraph"]["paired"]
        self.assertAlmostEqual(pair["delta_f1_pp"],-100)
        self.assertFalse(pair["exchange_exact"])
        self.assertGreater(pair["two_sided_unadjusted_p"],0)
        self.assertLess(pair["two_sided_unadjusted_p"],0.01)

    def test_case_normalized_complete_output(self):
        with patch.object(j,"CASES_V5",tuple(r["case_id"] for r in self.rows)), \
             patch.object(j,"locked",return_value=b"\n".join(json.dumps(r).encode() for r in self.rows)):
            self.assertTrue(j.judge(self.data)["eligible"])


if __name__=="__main__":
    unittest.main()

