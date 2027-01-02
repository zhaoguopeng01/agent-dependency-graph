"""Offline regression controls for prospective alignment; no frozen labels."""
import itertools
import random
import unittest

from alignment_identity_audit import Identity, align, audit, compare, freeze_mapping, DIMENSIONS, METHODS


def identity(**overrides):
    return Identity.parse({
        "case": "invented-case", "sources": ["E1"], "object_id": "booking-1",
        "attribute_id": "start-time", "period_id": "revision-1",
        "purpose_id": "reservation", **overrides,
    })


class IdentityTests(unittest.TestCase):
    def test_unique_source_false_acceptance(self):
        # A source describes an event and its reminder. Both use the same timestamp.
        # A reminder-rule prediction cannot stand for the actual booked reminder.
        ref = identity(object_id="actual-reminder", purpose_id="notify-once")
        pred = identity(object_id="reminder-rule", purpose_id="recurring-policy")
        self.assertEqual(ref.sources, pred.sources)
        self.assertEqual(compare(pred, ref)["sources"], "agree")
        self.assertEqual(compare(pred, ref)["object_id"], "disagree")
        self.assertEqual(compare(pred, ref)["purpose_id"], "disagree")
        self.assertEqual(align({"p": pred}, {"r": ref})["abstentions"],
                         {"p": "no_exact_reference"})

    def test_same_source_distinct_states_resolve(self):
        # Source-only rejects two nodes; independently anchored descriptors recover both.
        x, y = identity(), identity(attribute_id="end-time")
        self.assertEqual(align({"p2": y, "p1": x}, {"r1": x, "r2": y})["mapping"],
                         {"p1": "r1", "p2": "r2"})

    def test_ambiguous_equal_identity_fails_closed(self):
        x = identity()
        for left, right in (({"p": x}, {"a": x, "b": x}),
                            ({"a": x, "b": x}, {"r": x})):
            result = align(left, right)
            self.assertFalse(result["mapping"])
            self.assertEqual(set(result["abstentions"].values()), {"ambiguous_identity"})

    def test_partial_descriptor_no_wildcard(self):
        ref = identity()
        for k in DIMENSIONS[1:]:
            val = identity(**{k: None})
            self.assertIsNone(val.canonical_id())
            self.assertEqual(compare(val, ref)[k], "unknown")
            self.assertEqual(align({"p": val}, {"r": ref})["abstentions"]["p"],
                             "missing_identity_fields")
            self.assertFalse(align({"p": ref}, {"r": val})["mapping"])

    def test_provenance_merge_requires_full_source_set(self):
        a = identity(sources=["E2", "E1"])
        b = identity(sources=["E1", "E2"])
        self.assertEqual(a.canonical_id(), b.canonical_id())
        self.assertEqual(align({"p": a}, {"r": b})["mapping"], {"p": "r"})
        self.assertFalse(align({"p": identity()}, {"r": b})["mapping"])

    def test_revision_distinguishes_versions_even_same_object(self):
        old, corrected = identity(), identity(period_id="revision-2")
        self.assertNotEqual(old.canonical_id(), corrected.canonical_id())
        self.assertFalse(align({"p": old}, {"r": corrected})["mapping"])

    def test_same_attribute_different_use(self):
        ref = identity(purpose_id="payment-approval")
        pred = identity(purpose_id="historical-audit")
        self.assertFalse(align({"p": pred}, {"r": ref})["mapping"])

    def test_cross_case_never_matches(self):
        self.assertFalse(align({"p": identity()}, {"r": identity(case="other")})["mapping"])

    def test_outcome_fields_rejected(self):
        base = dict(zip(DIMENSIONS, ["x", ["E1"], "o", "a", "t", "u"]))
        for key in ("answer", "status", "invalidated", "target", "gold"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Identity.parse({**base, key: "x"})

    def test_invalid_and_noncanonical_sources(self):
        for v in ([], "E1", ["E1", "E1"], [" E1"], [None]):
            with self.subTest(value=v), self.assertRaises(ValueError):
                identity(sources=v)

    def test_pred_ref_permutation_and_renaming(self):
        rng = random.Random(29122026)
        values = [identity(object_id=f"object-{i}") for i in range(8)]
        for _ in range(30):
            left, right = list(enumerate(values)), list(enumerate(values))
            rng.shuffle(left)
            rng.shuffle(right)
            self.assertEqual(align({f"p{i}": v for i, v in left},
                                   {f"r{i}": v for i, v in right})["mapping"],
                             {f"p{i}": f"r{i}" for i in range(8)})

    def test_all_64_independent_dimension_variations(self):
        # 2^6 explicitly controlled descriptor variants, exhaustive 4096 pairs.
        values = [Identity.parse(dict(zip(DIMENSIONS, fields)))
                  for fields in itertools.product(
                      ["case1", "case2"], [["E1"], ["E1", "E2"]],
                      ["o1", "o2"], ["a1", "a2"], ["t1", "t2"], ["u1", "u2"])]
        self.assertEqual(len({v.canonical_id() for v in values}), 64)
        for i, v in enumerate(values):
            for j, ref in enumerate(values):
                matched = align({"p": v}, {"r": ref})["mapping"]
                self.assertEqual(bool(matched), i == j)


class FreezeTests(unittest.TestCase):
    def test_shared_five_arm_receipt(self):
        base = dict(zip(DIMENSIONS, ["x", ["E1"], "o", "a", "t", "u"]))
        payload = {"references": {"r": base}, "predictions_by_method":
                   {m: {"p": base} for m in METHODS}}
        first = freeze_mapping(payload)
        self.assertTrue(all(v["mapping"] == {"p": "r"} for v in first["methods"].values()))
        self.assertEqual(first, freeze_mapping(dict(reversed(list(payload.items())))))
        payload["predictions_by_method"]["g60"] = {}
        second = freeze_mapping(payload)
        self.assertEqual(second["methods"]["g60"]["unmatched_references"], ["r"])
        self.assertNotEqual(first["mapping_receipt_sha256"], second["mapping_receipt_sha256"])
        payload["predictions_by_method"]["g60"] = {"p": {**base, "invalidated": True}}
        with self.assertRaises(ValueError):
            freeze_mapping(payload)


class ArchiveTests(unittest.TestCase):
    def test_public_archive_counts(self):
        result = audit()
        self.assertEqual(result["nodes"], 447)
        self.assertEqual(result["total"], {
            "attempts": 250, "returned": 88, "execution_stops": 162,
            "frozen_source_aligned": 40, "duplicate_source_attempts": 43,
            "other_projection_rejections": 5, "duplicate_source_groups": 64,
            "nodes_in_duplicate_groups": 158, "groups_with_distinct_statuses": 25,
            "groups_with_distinct_invalidation_flags": 15,
            "attempts_with_distinct_invalidation_flags": 13,
            "nodes_with_full_identity_in_public_tsv": 0,
        })


if __name__ == "__main__":
    unittest.main()
