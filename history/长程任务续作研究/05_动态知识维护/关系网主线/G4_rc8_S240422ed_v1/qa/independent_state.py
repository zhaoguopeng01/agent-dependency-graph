"""Black-box state checks on invented data. Run python3 -B qa/independent_state.py.

Only assertions about structure, visibility, and workflow are made here. A model's
proposed interpretation cannot be certified by a valid line number or dependency.
"""

from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import state_s as s


def desk(t=1, history=None):
    docs = []
    for day in range(1, t + 1):
        for j in (1, 2, 3):
            sid = f"{day}000{j}"
            line = "references 10002" if sid == "10001" else "follow-up"
            docs.append(dict(id=sid, title=f"Lab sample {day}-{j}",
                             utc=f"2000-01-{day:02}T0{j}:00:00.000Z",
                             body=f"Data {day}-{j}\n{line}\n  \n  fourth line"))
    return s.Desk(t, docs, [x["id"] for x in docs[-3:]],
                  f"2000-01-{t:02}", history or {}, "Lab")


def claim(key, requires=(), state="valid", ref="10001:1", **kwargs):
    return dict(dict(key=key, text=key, use="inspect", scope="sample",
                     evidence=[ref], state=state, requires=list(requires)), **kwargs)


def step(z, mode, rows, old=None, access=None):
    if access is None:
        access = dict.fromkeys(z.db)
    return s.resolver(z, mode, old or {}, {"changes": rows}, access)


def snapshot(z, mode, rows, previous=None, answer=None):
    st, _, graph = step(z, mode, rows, previous)
    s.bind(graph, st, z, answer or {})
    return s.unpack(s.pack(st))


def statuses(st):
    return {k: row["state"] for k, row in st["table"].items()}


def chain():
    return [claim("a"), claim("b", [["a"]], ref="10002:1"),
            claim("c", [["b"]], ref="10003:1")]


def can_prove(k, rules, path=()):
    """Independent depth-first proof search for an initially valid proposal set."""
    if k not in rules or k in path:
        return False
    if not rules[k]:
        return True
    return any(group and all(can_prove(p, rules, path + (k,)) for p in group)
               for group in rules[k])


class IndependentState(unittest.TestCase):
    def test_fresh_proofs_against_exhaustive_small_examples(self):
        z = desk()
        choices = ([], [[]], [["a"]], [["b"]], [["c"]], [["a", "b"]],
                   [["a"], ["c"]], [["missing"]])
        for groups in product(choices, repeat=3):
            rules = dict(zip("abc", groups))
            expected = {k: "valid" if can_prove(k, rules) else "pending" for k in rules}
            for mode in "GH":
                st, _, _ = step(z, mode, [claim(k, rules[k]) for k in rules])
                self.assertEqual(statuses(st), expected, (mode, rules))

    def test_controls_for_anchors_and_keys(self):
        z = desk()
        rows = [
            claim("range", ref="10001：2–4"), claim("blank", ref="10001:3"),
            claim("missing", ref="99999:1"), claim("hidden", ref="10002:1"),
            claim("partial", ref="10003:1-2"), claim("past", ref="10001:5"),
            claim("mixed", evidence=["10001:1-2", "99999:1"]), claim("empty", evidence=[]),
            claim("use:reserved"), claim("duplicate"), claim(" duplicate "),
            claim("unproven", [[]]), claim("retired", [["missing"]], state="revoked"),
            claim("pending", state="pending"), claim("via_pending", [["pending"]]),
            claim("via_retired", [["retired"]]), claim("also_ok", [["retired"], ["range"]]),
        ]
        for mode in "GH":
            st, meta, graph = step(z, mode, rows, access={"10001": None, "10003": [1]})
            table = st["table"]
            for k in ("use:reserved", "duplicate"):
                self.assertNotIn(k, table)
                self.assertIn(k, {x[0] for x in meta["suspect"]})
            self.assertEqual(table["range"]["pins"], {"10001": [2, 3, 4]})
            self.assertEqual({k for k, v in statuses(st).items() if v == "valid"},
                             {"range", "also_ok"})
            self.assertEqual({k for k, v in statuses(st).items() if v == "revoked"},
                             {"retired"})
            for k in ("missing", "hidden", "blank", "past", "partial"):
                self.assertEqual(table[k]["pins"], {})
            self.assertIn("99999:1", str(meta["suspect"]))
            self.assertEqual(s.anchors(table["mixed"]["evidence"], z), ({"10001": [1, 2]}, []))
            packet, _ = s.evidence_packet(z, st, meta, graph)
            self.assertNotIn("99999:1", packet)

    def test_same_initial_packet_and_flat_history_boundary(self):
        z = desk()
        first_packets = []
        for mode in "GH":
            st, meta, graph = step(z, mode, [])
            self.assertEqual(s.evidence_packet(z, st, meta, graph), z.direct())
            st, meta, graph = step(z, mode, chain())
            packet, chosen = s.evidence_packet(z, st, meta, graph)
            first_packets.append((packet, chosen))
            self.assertLessEqual(s.tokens(packet), s.OPEN)
            self.assertEqual(set(chosen), set(z.db))
            self.assertNotIn('"requires"', packet)
            self.assertIn("1|Data 1-1", packet)
            if mode == "H":
                self.assertIsNone(graph)
                self.assertNotIn("rules", st)
                self.assertNotIn("trace", st)
                self.assertTrue(all("requires" not in r for r in st["table"].values()))
        self.assertEqual(*first_packets)

    def test_prior_mutation_and_same_turn_repairs(self):
        z = desk(2)
        prior = snapshot(desk(), "G", chain())
        frozen = deepcopy(prior)
        for row in [claim("a", [["missing"]]), claim("a", [["b"]])]:
            st, meta, _ = step(z, "G", [row], prior)
            self.assertEqual(set(statuses(st).values()), {"pending"})
            self.assertIn("a", meta["changed"])
            self.assertEqual(set(meta["checked"]), {"b", "c"})
        rev = claim("a", state="revoked", ref="20001:1")
        for rows in permutations([rev, claim("c", [["b"]], text="rechecked", ref="20003:1")]):
            st, _, _ = step(z, "G", list(rows), prior)
            self.assertEqual(statuses(st), {"a": "revoked", "b": "pending", "c": "pending"})
        for rows in permutations([rev, claim("b", ref="20002:1", text="independent"),
                                  claim("c", [["b"]], ref="20003:1")]):
            st, _, _ = step(z, "G", list(rows), prior)
            self.assertEqual(statuses(st), {"a": "revoked", "b": "valid", "c": "valid"})
        self.assertEqual(prior, frozen)

    def test_alternate_support_and_reference_only_change(self):
        rows = [claim("a"), claim("b"), claim("c", [["a"], ["b"]]),
                claim("both", [["a", "b"]]), claim("d", [["c"]])]
        prior = snapshot(desk(), "G", rows)
        st, meta, _ = step(desk(2), "G", [claim("a", ref="20001:1")], prior)
        self.assertIn("a", meta["changed"])
        self.assertEqual(set(statuses(st).values()), {"valid"})
        revoked = claim("a", state="revoked", ref="20001:1")
        st, meta, _ = step(desk(2), "G", [revoked], prior)
        self.assertEqual(statuses(st), dict(a="revoked", b="valid", c="valid",
                                            both="pending", d="valid"))
        after = snapshot(desk(2), "G", [revoked], prior)
        st, _, _ = step(desk(3), "G", [claim("b", state="pending", ref="30001:1")], after)
        self.assertEqual(statuses(st), dict(a="revoked", b="pending", c="pending",
                                            both="pending", d="pending"))

    def test_replacing_support_retires_old_relationship(self):
        prior = snapshot(desk(), "G", [claim("a"), claim("b"), claim("z", [["a"]])])
        updated = snapshot(desk(2), "G", [claim("z", [["b"]])], prior)
        retired = snapshot(desk(3), "G", [claim("a", state="revoked")], updated)
        self.assertEqual(statuses(retired)["z"], "valid")
        st, _, _ = step(desk(4), "G", [claim("b", state="revoked")], retired)
        self.assertEqual(statuses(st)["z"], "pending")

    def test_subscription_before_an_alternative_arrives(self):
        first = snapshot(desk(), "G", [claim("a"), claim("z", [["a"], ["b"]])])
        second = snapshot(desk(2), "G", [claim("b", ref="20001:1")], first)
        third = snapshot(desk(3), "G", [claim("a", state="revoked", ref="30001:1")], second)
        self.assertEqual(statuses(third)["z"], "valid")
        last, meta, _ = step(desk(4), "G", [claim("b", state="revoked", ref="40001:1")], third)
        self.assertIn("z", meta["visited"])
        self.assertEqual(statuses(last)["z"], "pending")

    def test_trace_round_trip_and_draft_location(self):
        z = desk()
        answer = {"memo.md": "intro\n\nsee 10003\n"}
        st, _, g = step(z, "G", chain())
        s.bind(g, st, z, answer)
        old = s.unpack(s.pack(st))
        self.assertEqual(old, st)
        edge = ("bulletin", "10001", "10002")
        self.assertIn(edge, g.resolved)
        self.assertNotIn(edge, g.waiting)
        z2 = desk(2, {"T1": answer})
        restored = s.rebuild_graph(z2, old)
        n = len(g.trace)
        self.assertEqual(g.links_at(n), restored.links_at(n))
        self.assertEqual(g.resolved, restored.resolved)
        self.assertEqual(g.waiting, restored.waiting)
        self.assertEqual(g.seen, {x for x in restored.seen if x[1] in z.db})
        for i in range(n + 1):
            for key in [("claim", "a"), ("claim", "b"), ("claim", "c"),
                        ("draft/T1", "T1/memo.md#3"), ("source", "10001")]:
                self.assertEqual(g.card(key, i), restored.card(key, i))
        revoked = [claim("a", state="revoked", ref="20001:1")]
        current, meta, graph = step(z2, "G", revoked, old)
        self.assertEqual(meta["extra"], ["T1/memo.md#3"])
        self.assertIn("T1/memo.md#3", s.evidence_packet(z2, current, meta, graph)[0])
        for k, v in statuses(current).items():
            card = graph.card(("claim", k))
            self.assertEqual((card[1], card[-1]), (v, v))
            self.assertEqual(card[3], sorted(current["table"][k]["pins"]))
        # H gets the same direct scan without graph-specific subscriptions.
        flat = snapshot(z, "H", chain(), answer=answer)
        _, alt, _ = step(z2, "H", revoked, flat)
        self.assertEqual(meta["prior_scan"], alt["prior_scan"])
        self.assertEqual(alt["via_graph"], [])
        self.assertEqual(alt["extra"], [])

    def test_receipt_after_missing_or_replaced_file(self):
        answer = {"memo.md": "see 10003"}
        first = snapshot(desk(), "G", chain(), answer=answer)
        for submitted, expected in [({}, ["T1/memo.md#1"]), ({"new.md": "plain"}, [])]:
            second = snapshot(desk(2, {"T1": answer}), "G", [], first, submitted)
            z = desk(3, {"T1": answer, "T2": submitted})
            _, meta, _ = step(z, "G", [claim("a", state="pending", ref="30001:1")], second)
            self.assertEqual(meta["via_graph"], expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
