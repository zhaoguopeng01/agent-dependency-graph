"""Synthetic v3 replay checks. No task texts or benchmark annotation files."""
import json
import unittest
from unittest.mock import patch

from stategraph.state import alternative_support_v3, cascade_propagation_v3

from sg.cascade import propagate


def edge(src, dst, relation="DEPENDS_ON", strength="STRICT", **kwargs):
    return dict(src=src, dst=dst, relation=relation, strength=strength, **kwargs)


def evidence(target, *sources, **overrides):
    return dict(target=target, sources=list(sources), independent=True, sufficient=True,
                scope_ok=True) | overrides


def graph(ids, roots):
    return {key: "STALE" if key in roots else "CURRENT" for key in ids}


class CascadeTests(unittest.TestCase):
    def test_three_steps_and_pending_action(self):
        states = graph("abcdu", ["a"])
        edges = [edge("a", "b"), edge("b", "c", "DERIVED_FROM"),
                 edge("c", "d", "AFFECTS_ACTION")]
        query = dict(intent="ACTION_REQUEST", requested_ids=[], premise_ids=["a"], action_ids=["d"])
        with patch.object(cascade_propagation_v3, "propagate",
                          wraps=cascade_propagation_v3.propagate) as run:
            result = propagate(states, ["a"], edges, [], query=query)
        run.assert_called_once()
        self.assertEqual(result["statuses"], graph("abcdu", "abcd"))
        self.assertEqual(result["invalidated"], list("abcd"))
        self.assertEqual(result["needs_recompute"], ["c"])
        self.assertEqual(result["blocked_action_ids"], ["d"])
        self.assertEqual([step["depth"] for step in result["trace"]], [1, 2, 3])
        self.assertEqual(result["trace"], result["native"]["steps"])
        self.assertFalse(result["gate"]["original_action_execution_allowed"])
        self.assertIn("REVISE_PLAN", result["gate"]["allowed_action_decisions"])
        self.assertNotIn("EXECUTE", result["gate"]["allowed_action_decisions"])
        self.assertEqual(states, graph("abcdu", ["a"]))
        json.dumps(result, allow_nan=False)

    def test_independent_group_with_two_sources(self):
        edges = [edge("a", "b"), edge("b", "c")]
        with patch.object(alternative_support_v3, "normalize_support",
                          wraps=alternative_support_v3.normalize_support) as normalize:
            result = propagate(graph("abcxy", "a"), ["a"], edges, [evidence("b", "x", "y")])
        self.assertTrue(normalize.called)
        self.assertEqual(result["invalidated"], ["a"])
        self.assertEqual(result["alt_support"], ["b"])
        self.assertEqual(result["bindings"], {"b": ["x", "y"]})
        self.assertEqual(result["trace"][0]["effect"], "KEEP")

    def test_inadequate_evidence(self):
        for field in ("sufficient", "scope_ok", "independent"):
            with self.subTest(field=field):
                result = propagate(graph("abx", "a"), ["a"], [edge("a", "b")],
                                   [evidence("b", "x", **{field: False})])
                self.assertEqual(result["invalidated"], ["a", "b"])

    def test_excludes_roots_self_downstream_and_historical(self):
        states = graph("abcdh", "a") | {"h": "HISTORICAL"}
        edges = [edge("a", "b"), edge("b", "c"), edge("a", "d"), edge("a", "h")]
        for bad in ("a", "b", "c", "d", "h"):
            with self.subTest(candidate=bad):
                result = propagate(states, ["a"], edges, [evidence("b", bad)])
                self.assertEqual(result["invalidated"], list("abcd"))
                self.assertEqual(result["statuses"]["h"], "HISTORICAL")
                self.assertEqual(result["rejected_supports"], [{"target": "b", "excluded_ids": [bad]}])

    def test_other_root_eventual_failure_removed_before_rescue(self):
        edges = [edge("a", "b"), edge("z", "y"), edge("y", "x")]
        for roots in (["a", "z"], ["z", "a"]):
            result = propagate(graph("abzyx", roots), roots, edges, [evidence("b", "x")])
            self.assertEqual(result["invalidated"], sorted("abzyx"))

    def test_snapshot_blocks_even_reachable_but_rescued_source(self):
        result = propagate(graph("abxy", "a"), ["a"], [edge("a", "b"), edge("a", "x")],
                           [evidence("x", "y"), evidence("b", "x")])
        self.assertEqual(result["invalidated"], ["a", "b"])
        self.assertEqual(result["alt_support"], ["x"])
        self.assertEqual(result["rejected_supports"][0]["excluded_ids"], ["x"])

    def test_snapshot_forwards_downweight_without_changing_statuses(self):
        result = propagate(graph("abc", "a"), ["a"],
                           [edge("a", "b", strength="WEAK"), edge("b", "c")], [])
        self.assertEqual(result["invalidated"], ["a"])
        self.assertEqual(result["statuses"], graph("abc", "a"))
        self.assertEqual(result["downweighted"], ["b", "c"])
        self.assertEqual([s["effect"] for s in result["trace"]], ["DOWNWEIGHT"] * 2)

    def test_strict_wins_over_weak_and_cycles_stop(self):
        edges = [edge("a", "b", strength="WEAK"), edge("a", "c"),
                 edge("c", "b"), edge("b", "a"), edge("b", "c")]
        result = propagate(graph("abc", "a"), ["a"], edges, [])
        self.assertEqual(result["invalidated"], list("abc"))
        self.assertEqual(result["statuses"]["b"], "STALE")
        self.assertLessEqual(len(result["trace"]), 9)

    def test_undisturbed_and_excluded_ids(self):
        states = graph("abc", "a") | {"old": "STALE", "past": "HISTORICAL",
                                      "needs": "NEEDS_RECOMPUTE"}
        edges = [edge("a", "b", scope_ok=False), edge("a", "c", strength="NONE")]
        result = propagate(states, ["a"], edges, [])
        self.assertEqual(result["statuses"], states)
        self.assertEqual(result["invalidated"], ["a"])
        self.assertEqual(result["native"]["invalidated_state_ids"], ["a", "old"])
        self.assertEqual(result["trace"], [])

    def test_no_fixed_three_hop_limit(self):
        ids = [f"id_{i}" for i in range(101)]
        result = propagate(graph(ids, ids[:1]), ids[:1],
                           [edge(s, t) for s, t in zip(ids, ids[1:])], [])
        self.assertEqual(result["trace"][-1]["depth"], 100)
        self.assertEqual(len(result["invalidated"]), len(ids))

    def test_bad_fixtures_raise(self):
        for args in (
            ({"a": "CURRENT"}, ["a"], [], []),
            ({"a": "STALE"}, ["a"], [edge("a", "b")], []),
            (graph("ab", "a"), ["a"], [edge("a", "b", scope_ok="false")], []),
            (graph("ab", "a"), ["a"], [edge("a", "b")], [evidence("b", "x")]),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                propagate(*args)

    def test_native_scoped_override_does_not_expire_global_claim(self):
        # Call the raw module for dates, which are absent in the compact API.
        nodes = [{"state_id": k, "node_type": "FACT",
                  "temporal_scope": {"start": day, "end": day}} for k, day in
                 (("old", None), ("new", "2026-01-01"), ("in", "2026-01-01"),
                  ("out", "2026-01-02"), ("unknown", None))]
        revision = {"decisions": [{"existing_state_ids": ["old"], "incoming_state_id": "new",
                                   "transition": "SCOPED_OVERRIDE", "scope_text": "2026-01-01"}]}
        edges = [{"prerequisite": "old", "dependent": k, "relation": "DEPENDS_ON",
                  "final_decision": "STRICT_DEPENDENCY", "validation": {"passed": True}}
                 for k in ("in", "out", "unknown")]
        assessments = [{"dependent": e["dependent"], "fully_supported": False,
                        "validation": {"passed": True}} for e in edges]
        raw = cascade_propagation_v3.propagate(nodes, revision, edges, {"assessments": assessments})
        self.assertFalse(raw["invalidated_state_ids"])
        effects = {s["dependent"]: (s["effect"], s["overlap"]) for s in raw["scoped_impacts"]}
        self.assertEqual(effects, {"in": ("STALE", "KNOWN_OVERLAP"), "out": ("KEEP", "DISJOINT"),
                                   "unknown": ("STALE", "UNRESOLVED")})
