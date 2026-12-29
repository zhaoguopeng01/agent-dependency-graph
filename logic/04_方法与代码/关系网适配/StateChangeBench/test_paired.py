"""Synthetic-only tests for the common measurement path. No original files read."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import paired


class PairedTests(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)/"batch"
        self.protocol,self.versions,self.predictions,self.references=paired._fixture()
        self.left,self.right=paired.METHODS

    def seal(self):
        return paired.seal_pair(self.path,self.protocol,self.versions,self.predictions)

    def report(self,receipts):
        return paired.evaluate_synthetic(self.path,self.protocol,self.versions,receipts,lambda:self.references)

    def unread(self):
        self.fail("reference loader reached before verification")

    def test_permutation_symmetry_counting_and_tamper(self):
        result=paired.synthetic_check()
        self.assertTrue(result["passed"])
        self.assertEqual(result["depth_counts"],[10,15,15,10])

    def test_projection_does_not_disclose_support_or_proxies(self):
        report=self.report(self.seal())
        self.assertEqual(report["alignment_errors"],[])
        for score in report["scores"].values():
            self.assertEqual(set(score),{"cases","observations","run_ids","all_f1","by_depth",
                                         "over_inv","under_inv","counts","detail"})
            self.assertEqual(len(score["detail"]),100)
            self.assertEqual(score["over_inv"],1.0)
            for forbidden in ("cvr","activat","violat","proxy","edge_counts","root_noncurrent","alt_support"):
                self.assertNotIn(forbidden,json.dumps(score))
        left=report["scores"][self.left]
        self.assertAlmostEqual(left["under_inv"],100/150)
        self.assertEqual(report["scores"][self.right]["under_inv"],0.0)
        for side in paired.METHODS:
            rows=(self.path/side/"predictions.jsonl").read_text().splitlines()
            self.assertTrue(all(json.loads(x)["alt_support"] is None for x in rows))

    def test_roster_refuses_hidden_labels_omissions_and_contradictions(self):
        def add_label(r):
            r["extra"]={"gold_answer":"leak"}
        def nested(r):
            r["statuses"][next(iter(r["statuses"]))]={"state":"STALE","annotation":"leak"}
        def nested_provenance(r):
            r["observations"][next(iter(r["observations"]))]=["obs0"]
        def duplicated(r):
            r["observations"]={k:"obs0" for k in r["statuses"]}
        def new_material(r):
            r["observations"][next(iter(r["observations"]))]="update"
        def impute(r):
            r["alt_support"]=[]
        def missing(r):
            del r["alt_support"]
        def no_states(r):
            r.update(statuses={},observations={},invalidated=[])
        def omit_stale(r):
            r["invalidated"]=[]
        def contradict(r):
            r["invalidated"]=list(r["statuses"])
        for mutation in (add_label,nested,nested_provenance,duplicated,new_material,impute,
                         missing,no_states,omit_stale,contradict):
            with self.subTest(mutation=mutation.__name__):
                rows=deepcopy(self.predictions)
                mutation(rows[self.right][4])
                with self.assertRaises(ValueError):
                    paired.seal_pair(self.path,self.protocol,self.versions,rows)
                self.assertFalse(self.path.exists())

    def test_reject_single_side_duplicate_missing_case_or_round(self):
        a,b=self.left,self.right
        rows=self.predictions[b]
        for bad in (rows[:-1],rows[::2],rows+[rows[0]],rows[:-1]+[rows[0]],None):
            with self.assertRaises(ValueError):
                paired.seal_pair(self.path,self.protocol,self.versions,
                                 {a:self.predictions[a],**({b:bad} if bad is not None else {})})
            self.assertFalse(self.path.exists())

    def test_refuses_mismatched_protocol_before_loading_references(self):
        receipts=self.seal()
        for field,replacement in (("resources",{"requests":2}),("model",{"enabled":True}),
                                  ("case_ids",list(reversed(self.protocol["case_ids"]))),
                                  ("run_ids",["one"]),("source_sha256","a"*64)):
            with self.subTest(field=field),self.assertRaises(ValueError):
                paired.evaluate_synthetic(self.path,self.protocol|{field:replacement},
                                          self.versions,receipts,self.unread)
        altered=self.versions|{self.right:"1"*64}
        with self.assertRaises(ValueError):
            paired.evaluate_synthetic(self.path,self.protocol,altered,receipts,self.unread)
        with self.assertRaises(ValueError):
            paired.evaluate_synthetic(self.path,self.protocol,self.versions,
                                      {self.right:receipts[self.right]},self.unread)
        with self.assertRaises(ValueError):
            paired.evaluate_pair(self.path,self.protocol,self.versions,receipts)

    def test_two_seals_before_labels_and_no_partial_alignment(self):
        # Missing state on a previously unseen case cannot be repaired from the reference.
        bad=self.predictions[self.right][0]
        node=next(key for key in bad["statuses"] if key not in bad["invalidated"])
        del bad["statuses"][node],bad["observations"][node]
        receipts=self.seal()
        with patch("sg.metrics.score",side_effect=AssertionError("one-sided score")):
            result=self.report(receipts)
        self.assertIsNone(result["scores"])
        errors=result["alignment_errors"]
        self.assertEqual(len(errors),1)
        self.assertEqual(errors[0]["code"],"incomplete_alignment")
        self.assertEqual(errors[0]["method"],self.right)

    def test_reference_must_match_exact_visible_inputs(self):
        receipts=self.seal()
        self.references[1]["history"][0]["text"]="altered"
        with self.assertRaisesRegex(paired.PairError,"reference_input_mismatch"):
            self.report(receipts)

    def test_source_hidden_fields_and_ambiguous_evidence_rejected(self):
        visible={k:self.references[0][k] for k in ("case_id","history","new_observation","query")}
        options={"model":{"enabled":False},"resources":{"requests":0}}
        for row in (dict(visible,depth_stratum="D0"),
                    dict(visible,history=[dict(visible["history"][0],evidence_grade="label")]),
                    dict(visible,new_observation=visible["history"][0])):
            with self.assertRaises(ValueError):
                paired.make_protocol([row],["once"],**options)
        with self.assertRaises(ValueError):
            paired.make_protocol([visible],["once"],source_sha256="f"*64,**options)
        with self.assertRaises(ValueError):
            paired.make_protocol([visible,visible],["once"],**options)

    def test_empty_target_still_penalizes_extra_invalidation(self):
        # Construct a positive-depth case whose reached state must remain available.
        example=self.references[20]
        root,child,kept="r","step1","k"
        example["gold_propagated_invalidated_states"]=[]
        example["gold_invalidated_states"]=[root]
        example["gold_keep_states"]=[child,kept]
        example["gold_status_after"][child]="current"
        example["gold_propagation"]=example["gold_propagation"][:1]
        result=self.report(self.seal())
        for out in result["scores"].values():
            self.assertEqual(out["by_depth"]["D1"]["cases"],15)
            self.assertEqual(out["by_depth"]["D1"]["fp"],2)
            self.assertEqual(out["counts"]["targets"],148)
            self.assertEqual(out["counts"]["preserved"],102)


if __name__=="__main__":
    unittest.main()
