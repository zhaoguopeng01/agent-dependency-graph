"""Run with Python 3.12 -I -S -B. No external packages, source files or model calls."""
import hashlib
import json
import math
from pathlib import Path
import random
import re
from tempfile import TemporaryDirectory
import runpy
import sys
import unittest

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE / "adapter.py"))
RetrievalAdapter = api["RetrievalAdapter"]
EVIDENCE = {}


def event(path, text, day=1, seq=1):
    return dict(path=path, text=text, day=day, seq=seq)


def vec(score):
    return [score, math.sqrt(1.0 - score ** 2)]


class Vectors:
    """One character per simulated wordpiece. All scores are deliberately fixed."""
    fingerprint = "neutral-char-windows-v1"

    def __init__(self, scores=None):
        self.scores = scores or {}

    def chunks(self, text, size=256, overlap=32):
        out = []
        assert (size, overlap) == (256, 32)
        for start in range(0, len(text), size - overlap):
            stop = min(start+size, len(text))
            piece = text[start:stop]
            if piece.strip():
                out.append((piece, text.count("\n", 0, start)+1,
                            text.count("\n", 0, stop-1)+1))
            if stop == len(text):
                break
        return out

    def encode(self, texts):
        return [vec(self.scores.get(t, 1.0)) for t in texts]


class Receipts:
    """Scripted local responses read only material in the adapter's prompts."""
    fingerprint = "neutral-scripted-receipts-v1"

    def __init__(self, specific=None):
        self.specific = specific or {}
        self.seen = []

    def __call__(self, kind, payload):
        assert payload["prompt"].isascii()
        assert payload["schema"]["additionalProperties"] is False
        self.seen.append((kind, payload))
        if kind in self.specific:
            answer = self.specific[kind]
            return answer(payload) if callable(answer) else answer
        if kind == "route":
            if "archive" in payload["text"]:
                return {"intent": "historical"}
            if "live" in payload["text"]:
                return {"intent": "current"}
            return {"intent": "uncertain"}
        if kind == "entity":
            word = re.search(r"\w+", payload["text"])
            return {"entity": word[0] if word else None}
        if kind == "halflife":
            return {"days": 14}
        if kind == "verify":
            a, b = payload["left"]["text"], payload["right"]["text"]
            same = ("北楼" in a) == ("北楼" in b)
            prop = ("seats" in a) == ("seats" in b)
            def value(x):
                return x.split(": ")[-1].split(" valid through ")[0].replace("azure", "blue")
            return dict(same_entity=same, same_attribute=prop,
                        conflict=same and prop and value(a) != value(b))
        if kind == "order":
            return {"older": "uncertain"}
        if kind == "deadline":
            return {"status": "uncertain", "expires_day": None}
        if kind == "extract":
            return {"facts": [
                {"text": line.split(": ", 1)[1], "quote": line, "expires_day": None}
                for line in payload["text"].splitlines() if ": " in line]}
        raise AssertionError(kind)


def fail_if_called(*args):
    raise AssertionError("R called a decision function")


def labels(results):
    return [r["path"].split(".")[0] for r in results]


def short(retrieval):
    a = retrieval.audit()
    return {k: a[k] for k in ("events", "facts", "states", "comparisons", "identical",
                               "cosine_pairs", "candidates", "verified", "conflicts",
                               "calls", "degraded", "errors")}


def pool(extra):
    # Names never encode the desired FSM state. Labels are reconstructed after query.
    facts = [
        event("ivory.md", "Hall: green", 2, 4),
        event("topaz.md", "Hall: blue", 1, 2),
        event("rose.md", "Wing: pink valid through day 1", 1, 3),
        event("lime.md", "Hall: amber valid through day 1", 1, 1),
    ]
    scores = {e["text"]: (4-i)/5 for i, e in enumerate(facts)}
    for i in range(extra):
        e = event(f"other/{i}", f"Booth-{i}: note valid through day 1", 1, 5+i)
        scores[e["text"]] = .99
        facts.append(e)
    return facts, Vectors(scores)


class Admission(unittest.TestCase):
    def test_i1_readout(self):
        for count in (0, 13):
            events, encoder = pool(count)
            ordinary = RetrievalAdapter("R", encoder, fail_if_called)
            fsm = RetrievalAdapter("F", encoder, Receipts())
            for a in (ordinary, fsm):
                a.ingest(events)
            raw = ordinary.query("now", 2)
            now = fsm.query("now", 2)
            old = fsm.query("previously", 2)
            self.assertEqual(labels(now), ["ivory"])
            self.assertEqual(labels(old), ["ivory", "topaz", "lime"])
            self.assertEqual([r["state"] for r in old], ["A", "S", "R"])
            self.assertEqual([r["state"] for r in now], ["A"])
            self.assertEqual(fsm.audit()["states"], {"A": 1, "S": 1, "E": 1+count, "R": 1})
            self.assertEqual(ordinary.audit()["logical_calls"], 0)
            self.assertEqual(ordinary.query("previously", 2, 100), raw)
            # This is a host-only parity check. query() never accepts a visibility label.
            unfiltered, n = fsm._rank([1., 0.], 2, 10, "unmanaged")
            self.assertEqual(n, len(events))
            self.assertEqual([(h["id"], h["score"]) for h in raw],
                             [(h["id"], h["score"]) for h in unfiltered])
            if not count:
                self.assertEqual(labels(raw), ["ivory", "topaz", "rose", "lime"])
                self.assertEqual([r["score"]*5 for r in raw], [4., 3., 2., 1.])
                self.assertEqual(labels(fsm.query("此前", 2, 2)), ["ivory", "topaz"])
            else:
                self.assertEqual(len(raw), 10)
                self.assertTrue(all(h["path"].startswith("other/") for h in raw))
                self.assertEqual(labels(fsm.query("current", 2, 1)), ["ivory"])
            observed = {r["path"]: r["state"] for r in fsm.trace()["records"]}
            EVIDENCE[f"I1_pool_{len(events)}"] = {
                "k": 10, "raw_order_as_states_after_join_by_source": [observed[h["path"]] for h in raw],
                "raw_scores": [h["score"] for h in raw],
                "current": [h["state"] for h in now], "historical": [h["state"] for h in old],
                "R": short(ordinary), "F": short(fsm), "same_unit_unmanaged_parity": True,
            }

    def test_i2_order_and_expiry(self):
        for expiry_first in (False, True):
            fsm = RetrievalAdapter("F", Vectors(), Receipts())
            fsm.ingest([event("notice", "甲室: blue valid through day 2")])
            self.assertEqual(fsm.query("当前", 2)[0]["state"], "A")
            states = ["A"]
            if expiry_first:
                self.assertEqual(fsm.query("当时", 3), [])
                self.assertEqual(fsm.query("现在", 3), [])
                states.append(fsm.trace()["records"][0]["state"])
            fsm.ingest([event("notice", "甲室: green", 3 if expiry_first else 2, 2)])
            if not expiry_first:
                states.append(fsm.trace()["records"][0]["state"])
            now, past = fsm.query("today", 3), fsm.query("used to", 3)
            states.append(fsm.trace()["records"][0]["state"])
            self.assertEqual(states, ["A", "E" if expiry_first else "S", "R"])
            self.assertEqual([r["state"] for r in now], ["A"])
            self.assertEqual([r["state"] for r in past], ["R", "A"])
            self.assertEqual(past[0]["superseded_by"], past[1]["id"])
            self.assertNotEqual(past[0]["sha256"], past[1]["sha256"])
            EVIDENCE["I2_" + "_".join(states)] = fsm.trace()["transitions"]

    def test_i2_same_day_and_unordered(self):
        fsm = RetrievalAdapter("F", Vectors(), Receipts())
        fsm.ingest([event("aaa", "Hall: green", 1, 4), event("zzz", "Hall: red", 1, 2)])
        self.assertEqual(labels(fsm.query("now", 1)), ["aaa"])
        self.assertEqual(fsm.audit()["calls"]["order"], 0)
        other = RetrievalAdapter("F", Vectors(), Receipts())
        other.ingest([event("v", "Hall: red\nHall: green")])
        self.assertEqual(other.audit()["states"]["A"], 2)
        self.assertEqual(other.audit()["calls"]["order"], 1)
        self.assertEqual(other.trace()["degradations"][0]["reason"], "chronology_unresolved")
        precise = RetrievalAdapter("F", Vectors(), Receipts({"order": {"older": "right"}}))
        precise.ingest([event("v", "Hall: updated green\nHall: originally red")])
        self.assertEqual(precise.query("now", 1)[0]["start"], 1)
        self.assertEqual(precise.query("previously", 1)[1]["state"], "S")
        EVIDENCE["I2_order"] = {
            "later_release": labels(fsm.query("now", 1)),
            "tied_release": short(other), "explicit_order": short(precise)}

    def test_i2_namesakes_restatements_and_attributes(self):
        fsm = RetrievalAdapter("F", Vectors(), Receipts())
        fsm.ingest([event("n", "甲室: 北楼 blue"), event("s", "甲室: 南楼 green", 2, 2),
                    event("a", "甲室: 北楼 azure", 3, 3), event("b", "甲室: 北楼 6 seats", 4, 4)])
        self.assertEqual(fsm.audit()["verified"], 6)
        self.assertEqual(fsm.audit()["conflicts"], 0)
        self.assertEqual(fsm.audit()["states"]["A"], 4)
        EVIDENCE["I2_namesakes_restatements_attributes"] = short(fsm)

    def test_i2_soft_decay(self):
        encoder = Vectors({"Lab: green": .9})
        fsm = RetrievalAdapter("F", encoder, Receipts())
        fsm.ingest([event("old", "Hall: blue")])
        scores = [fsm.query("now", d)[0]["score"] for d in (8, 15, 29)]
        self.assertEqual(scores, [1., 1., 1./1.3])
        fsm.ingest([event("fresh", "Lab: green", 29, 2)])
        self.assertEqual(labels(fsm.query("today", 29)), ["fresh", "old"])
        self.assertEqual(labels(fsm.query("previously", 29)), ["old", "fresh"])
        self.assertEqual(fsm.query("previously", 29)[0]["score"], 1.)
        self.assertEqual(fsm.audit()["states"]["A"], 2)
        for h in api["HALF_LIVES"]:
            model = RetrievalAdapter("F", Vectors(), Receipts({"halflife": {"days": h}}))
            model.ingest([event("old", "Hall: blue", 0, 1)])
            self.assertEqual(model.query("now", h)[0]["score"], 1.)
            self.assertAlmostEqual(model.query("now", 2*h)[0]["score"], 1./1.3)
        EVIDENCE["I2_decay"] = {"days": [7, 14, 28], "scores": scores, "historical_at_28": 1.,
                                "half_lives_checked": list(api["HALF_LIVES"])}

    def test_source_preservation_and_replay(self):
        events = [event("a", "Lab: blue"), event("b", "Lab: blue", 1, 2),
                  event("work/a", "Lab: blue", 1, 3), event("a", "Lab: blue", 2, 4)]
        for mode in ("R", "F"):
            a = RetrievalAdapter(mode, Vectors(), Receipts())
            a.ingest(events)
            before = a.query("now", 2)
            self.assertEqual([h["path"] for h in before], ["a", "b", "work/a", "a"])
            self.assertEqual(len({h["id"] for h in before}), 4)
            self.assertEqual(len({h["sha256"] for h in before}), 1)
            self.assertEqual(a.audit()["verified"], 0)
            if mode == "F":
                self.assertEqual(a.audit()["comparisons"], 6)
                self.assertEqual(a.audit()["identical"], 6)
            a.ingest(events)
            self.assertEqual(a.query("today", 2), before)
            self.assertEqual(a.audit()["replayed_events"], 4)
            with self.assertRaises(ValueError):
                a.ingest([event("a", "changed")])
            EVIDENCE[f"provenance_{mode}"] = [{k: h[k] for k in ("path", "day", "seq", "id")}
                                                for h in before]

    def test_threshold_and_incremental_pairs(self):
        fsm = RetrievalAdapter("F", Vectors({"Lab: 0": .7, "Lab: 1": .70000001}), Receipts())
        fsm.ingest([event("a", "Lab: one"), event("b", "Lab: 0", 1, 2)])
        self.assertEqual(fsm.audit()["candidates"], 0)
        fsm.ingest([event("c", "Lab: 1", 1, 3), event("d", "Wing: ignored", 1, 4)])
        self.assertEqual(fsm.audit()["comparisons"], 3)
        self.assertEqual(fsm.audit()["cosine_pairs"], 3)
        self.assertEqual(fsm.audit()["verified"], 2)
        self.assertEqual(fsm.audit()["candidates"], 2)
        EVIDENCE["threshold"] = short(fsm)

    def test_parser_modes_and_locations(self):
        e = event("one", "1. Hall: open\n（2）Light: on\n\n中文句。也是。  Price is 3.14.")
        fsm = RetrievalAdapter("F", Vectors(), Receipts())
        fsm.ingest([e])
        rows = fsm.trace()["records"]
        self.assertEqual([h["start"] for h in rows], [1, 2, 4, 4, 4])
        self.assertEqual([h["kind"] for h in rows], ["numbered"]*2+["sentence"]*3)
        self.assertEqual(rows[-1]["text"], "Price is 3.14.")
        for h in rows:
            self.assertEqual(h["quote"], e["text"][h["char_start"]:h["char_end"]])
        self.assertEqual(fsm.audit()["calls"]["extract"], 0)
        self.assertEqual(fsm.audit()["calls"]["entity"], 2)
        dialogue = event("voices", "User: Desk: open\nAssistant: Chair: green", 2, 2)
        fsm.ingest([dialogue])
        self.assertEqual(fsm.audit()["calls"]["extract"], 1)
        self.assertEqual(fsm.trace()["records"][-1]["start"], 2)
        self.assertEqual(fsm.trace()["records"][-1]["quote"], "Assistant: Chair: green")
        self.assertEqual(fsm.trace()["records"][-1]["text"], "Chair: green")
        EVIDENCE["parser"] = {"kinds": fsm.audit()["kinds"], "calls": fsm.audit()["calls"]}

    def test_invalid_quote_and_unresolved_entity(self):
        bad = Receipts({"extract":{"facts":[dict(text="One", quote="never there", expires_day=None)]}})
        fsm = RetrievalAdapter("F", Vectors(), bad)
        with self.assertRaises(ValueError):
            fsm.ingest([event("a", "User: One")])
        self.assertTrue(fsm.audit()["pending"])
        self.assertEqual(fsm.audit()["facts"], 0)
        fsm = RetrievalAdapter("F", Vectors(), Receipts({"entity": {"entity": None}}))
        fsm.ingest([event("a", "不明。未知。")])
        self.assertEqual(fsm.audit()["degraded"], 2)
        self.assertEqual(fsm.audit()["comparisons"], 0)
        self.assertEqual(len(fsm.query("now", 1)), 2)

    def test_explicit_and_ambiguous_deadlines(self):
        fsm = RetrievalAdapter("F", Vectors(), Receipts())
        fsm.ingest([event("a", "Hall: open 有效至第2天"),
                    event("b", "Lab: open until day 32"),
                    event("c", "Desk: hold until 2026-12-21")])
        self.assertEqual(fsm.audit()["rule_deadlines"], 2)
        self.assertEqual(fsm.audit()["calls"]["halflife"], 1)
        self.assertEqual(fsm.audit()["calls"]["deadline"], 1)
        self.assertEqual(fsm.audit()["degraded"], 1)
        self.assertEqual(labels(fsm.query("now", 2)), ["a", "b", "c"])
        self.assertEqual(labels(fsm.query("today", 3)), ["b", "c"])
        self.assertEqual(fsm.query("today", 32)[0]["score"], 1.)
        self.assertEqual(labels(fsm.query("today", 33)), ["c"])
        year = RetrievalAdapter("F", Vectors(), Receipts({"deadline":{
            "status":"known", "expires_day":2026}}))
        with self.assertRaises(ValueError):
            year.ingest([event("x", "Desk: hold until 2026-12-21")])
        resolved = RetrievalAdapter("F", Vectors(), Receipts({"deadline":{
            "status":"known", "expires_day":3}}))
        resolved.ingest([event("d", "Desk: hold until tomorrow", 2)])
        self.assertEqual(len(resolved.query("now", 3)), 1)
        self.assertEqual(len(resolved.query("now", 4)), 0)
        EVIDENCE["deadline"] = short(fsm)

    def test_query_routing_fallback_and_cache(self):
        events, encoder = pool(0)
        fsm = RetrievalAdapter("F", encoder, Receipts())
        fsm.ingest(events)
        self.assertEqual(len(fsm.query("previously", 2)), 3)
        self.assertEqual(len(fsm.query("today", 2)), 1)
        self.assertEqual(len(fsm.query("look in archive", 2)), 3)
        self.assertEqual(len(fsm.query("look in archive", 2)), 3)
        self.assertEqual(len(fsm.query("live view", 2)), 1)
        self.assertEqual(len(fsm.query("where?", 2)), 1)
        self.assertEqual(len(fsm.query("过去与现在", 2)), 1)
        self.assertEqual(fsm.audit()["calls"]["route"], 4)
        self.assertEqual(fsm.audit()["keyword_routes"], 2)
        self.assertEqual(fsm.audit()["route_cache_hits"], 1)
        self.assertEqual(fsm.audit()["degraded"], 2)
        bad = RetrievalAdapter("F", encoder, Receipts({"route":{"intent":"x"}}))
        bad.ingest(events)
        self.assertEqual(len(bad.query("anything", 2)), 1)
        self.assertEqual(bad.audit()["errors"], 1)
        self.assertEqual(bad.audit()["degraded"], 1)
        self.assertEqual(bad.trace()["queries"][0]["route"], "invalid_fallback")
        EVIDENCE["route"] = [{k: row[k] for k in ("text", "intent", "route", "eligible")}
                             for row in fsm.trace()["queries"] + bad.trace()["queries"]]

    def test_snapshot_resume_scope_digest_and_mode(self):
        events, enc = pool(0)
        for mode in ("R", "F"):
            with TemporaryDirectory(dir=HERE) as td:
                path = Path(td) / "checkpoint.json"
                a = RetrievalAdapter(mode, enc, Receipts(), scope="neutral-a")
                a.ingest(events)
                before = a.query("look in archive", 2)
                state = a.trace()
                digest = a.save(path)
                b = RetrievalAdapter.load(path, enc, Receipts(), scope="neutral-a",
                                          mode=mode, expected_digest=digest)
                self.assertEqual(b.trace(), state)
                self.assertEqual(b.query("look in archive", 2), before)
                self.assertEqual(b.audit()["route_cache_hits"], int(mode == "F"))
                b.ingest([event("extra.md", "Hall: another", 3, 5)])
                if mode == "F":
                    self.assertEqual(b.audit()["comparisons"], 6)
                    self.assertEqual(b.query("now", 3)[0]["path"], "extra.md")
                else:
                    self.assertEqual(len(b.query("now", 3)), 5)
                for kwargs in (dict(scope="neutral-b"),
                               dict(scope="neutral-a", mode="R" if mode == "F" else "F"),
                               dict(scope="neutral-a", expected_digest="old")):
                    with self.assertRaises(ValueError):
                        RetrievalAdapter.load(path, enc, Receipts(), **kwargs)
                path.write_text(path.read_text().replace("ivory.md", "changed.md"))
                with self.assertRaises(ValueError):
                    RetrievalAdapter.load(path, enc, Receipts(), scope="neutral-a")
                EVIDENCE[f"reload_{mode}"] = {"whole_trace_equal": True,
                                              "resumed": short(b), "rejected_mismatches": 4}

    def test_long_units_and_overlap(self):
        text = "Lamp: " + "".join(f"{n:03d}/" for n in range(151))
        e = event("file", text)
        parts = Vectors().chunks(text)
        self.assertEqual(len(parts), 3)
        enc = Vectors({parts[0][0]: 1., parts[1][0]: 0., parts[2][0]: 0.})
        a = RetrievalAdapter("R", enc, fail_if_called)
        a.ingest([e])
        self.assertEqual(len(a.query("now", 1)), 3)
        self.assertEqual([r["char_start"] for r in a.trace()["records"]], [0, 224, 448])
        b = RetrievalAdapter("F", enc, Receipts())
        b.ingest([e])
        self.assertEqual(b.audit()["long_facts"], 1)
        self.assertEqual(b.audit()["extra_windows"], 2)
        self.assertEqual(b.audit()["index_vectors"], 3)
        hit = b.query("now", 1)[0]
        self.assertAlmostEqual(hit["raw_score"], 1./math.sqrt(5.))
        self.assertEqual(hit["quote"], text)
        self.assertEqual(hit["char_end"], len(text))
        self.assertAlmostEqual(b.query(text, 1)[0]["score"], 1.)
        self.assertEqual(b.audit()["long_queries"], 1)
        repeated = "x" * 597
        c = RetrievalAdapter("R", Vectors(), fail_if_called)
        c.ingest([event("same", repeated)])
        rows = c.trace()["records"]
        self.assertEqual(rows[-1]["char_end"], len(repeated))
        self.assertEqual(len(rows), 3)
        EVIDENCE["long"] = {"chars": len(text), "R_windows": a.audit()["chunks"],
                            "F_records": b.audit()["facts"], "F_vectors": b.audit()["index_vectors"],
                            "F_query_vectors": b.audit()["query_vectors"], "F_score": hit["score"]}

    def test_accounting_and_atomic_failure(self):
        def stop(_):
            raise RuntimeError("simulated host budget stop")
        tool = Receipts({"verify": stop})
        fsm = RetrievalAdapter("F", Vectors(), tool)
        fsm.ingest([event("one", "Hall: blue")])
        failed = event("two", "Hall: green", 2, 2)
        with self.assertRaises(RuntimeError):
            fsm.ingest([failed])
        self.assertEqual(fsm.audit()["facts"], 1)
        self.assertEqual(fsm.audit()["states"]["A"], 1)
        self.assertEqual(fsm.audit()["verified"], 0)
        self.assertEqual(fsm.audit()["candidates"], 1)
        self.assertEqual(fsm.audit()["calls"]["verify"], 1)
        self.assertEqual(fsm.audit()["errors"], 1)
        with self.assertRaises(RuntimeError):
            fsm.query("now", 2)
        with self.assertRaises(RuntimeError):
            fsm.ingest([event("third", "Hall: new", 3, 3)])
        with TemporaryDirectory(dir=HERE) as td:
            path = Path(td) / "incomplete.json"
            fsm.save(path)
            restored = RetrievalAdapter.load(path, Vectors(), Receipts())
            self.assertEqual(restored.audit(), fsm.audit())
            restored.ingest([failed])
            self.assertIsNone(restored.audit()["pending"])
            self.assertEqual(restored.audit()["errors"], 1)
            self.assertEqual(restored.audit()["calls"]["verify"], 2)
            self.assertEqual(restored.audit()["verified"], 1)
            self.assertEqual(restored.audit()["logical_calls"], len(restored.trace()["decisions"]))
            for kind, count in restored.audit()["calls"].items():
                entries = [d for d in restored.trace()["decisions"] if d["kind"] == kind]
                self.assertEqual(count, len(entries))
                self.assertEqual(sum(x["in_bytes"] for x in entries),
                                 restored.audit()["callback_in_bytes"][kind])
                self.assertEqual(sum(x.get("out_bytes", 0) for x in entries),
                                 restored.audit()["callback_out_bytes"][kind])
            EVIDENCE["failed_then_replayed"] = {"before": short(fsm), "after": short(restored)}
        blocked_route = RetrievalAdapter("F", Vectors(), Receipts({"route":stop}))
        with self.assertRaises(RuntimeError):
            blocked_route.query("which one?", 1)
        self.assertFalse(blocked_route.trace()["queries"][0]["ok"])

    def test_no_gold_no_backwards_no_hidden_callbacks(self):
        receipts = Receipts()
        fsm = RetrievalAdapter("F", Vectors(), receipts)
        for bad in [dict(event("a", "Desk: red"), entity="secret"),
                    dict(event("a", "Desk: red"), state="S"),
                    dict(event("a", "Desk: red"), expires_day=1),
                    event("a", "Desk: red", day=True), event("../x", "Desk: red"),
                    event("/outside", "Desk: red")]:
            with self.assertRaises(ValueError):
                fsm.ingest([bad])
        self.assertEqual(fsm.audit()["logical_calls"], 0)
        fsm.ingest([event("a", "Desk: red", 2, 3)])
        self.assertNotIn("green", json.dumps(receipts.seen))
        with self.assertRaises(ValueError):
            fsm.query("today", 1)
        with self.assertRaises(ValueError):
            fsm.ingest([event("b", "Desk: green", 2, 2)])
        with self.assertRaises(TypeError):
            fsm.query("today", 2, intent="historical")
        fsm.ingest([event("b", "Desk: green", 2, 4)])
        self.assertIn("green", json.dumps(receipts.seen))
        for kind, payload in receipts.seen:
            if kind == "verify":
                for side in ("left", "right"):
                    self.assertEqual(set(payload[side]), {"text","quote","day","seq","path","start","end"})
            self.assertNotIn("state", payload)
            self.assertNotIn("entity", payload)
        for bad in (True, -1, 0, 1.1):
            with self.assertRaises(ValueError):
                fsm.query("now", 2, bad)
        log = fsm.trace()
        log["records"][0]["state"] = "A"
        self.assertEqual(fsm.audit()["states"]["A"], 1)
        EVIDENCE["input_boundary"] = {"rejected_event_variants": 6, "rejected_clock_reversal": True,
                                       "rejected_intent_label": True, "future_text_before_release": False}

    def test_bad_evidence_and_vectors(self):
        class Truncated(Vectors):
            def chunks(self, text, size=256, overlap=32):
                return [(text[:-1], 1, 1)]
        class NonFinite(Vectors):
            def encode(self, texts):
                return [[float("nan"), .1] for _ in texts]
        for enc in (Truncated(), NonFinite()):
            with self.assertRaises(ValueError):
                RetrievalAdapter("R", enc, fail_if_called).ingest([event("q", "Lab: blue")])
        for kind, answer in (("halflife", {"days": True}),
                             ("halflife", {"days": 7}),
                             ("verify", {"same_entity":False, "same_attribute":True, "conflict":True}),
                             ("verify", {"same_entity":1, "same_attribute":True, "conflict":True})):
            with self.assertRaises(ValueError):
                a = RetrievalAdapter("F", Vectors(), Receipts({kind: answer}))
                a.ingest([event("q", "Hall: green"), event("r", "Hall: blue", 1, 2)])

    def test_clocked_synthetic_workload(self):
        result = []
        for groups in (1, 10):
            fsm = RetrievalAdapter("F", Vectors(), Receipts({"verify": {
                "same_entity": True, "same_attribute": False, "conflict": False}}))
            for day in (1, 2):
                fsm.ingest([event(f"piece{day}", "\n".join(
                    f"Sensor-{n % groups:02}: note-{day}-{n:02}" for n in range(20)), day, day)])
            count = groups * math.comb(40//groups, 2)
            a = fsm.audit()
            for key in ("comparisons", "cosine_pairs", "candidates", "verified"):
                self.assertEqual(a[key], count)
            self.assertEqual(a["facts"], 40)
            self.assertEqual(a["rule_entities"], 40)
            self.assertEqual(a["calls"]["entity"], 0)
            self.assertEqual(a["calls"]["halflife"], 40)
            result.append({"groups": groups, **short(fsm)})
        EVIDENCE["fixed_vector_load_not_real_encoder"] = result

    def test_deadline_context(self):
        cases = ["西门：截至第2天，累计到场17人。","西门：已取消原定第2天到期的约束。","西门：截至23日。","Gate: the old rule that expires on day 2 was cancelled.","Gate: attendance through day 2 reached 17.","Gate: the permit is valid until day 2.","甲室：有效至第2天。","Gate: open until day 2.","西门：有效至23日。","Gate: until March 23.","Gate: no longer expires at day 3.","Gate: deadline day 3 was extended.","Gate: effective until Day 2 unless renewed.","Gate: as of day 2 the vehicle remains eligible."]
        clear = {5, 6, 7}
        result = []
        for i, text in enumerate(cases):
            fsm = RetrievalAdapter("F", Vectors(), Receipts())
            fsm.ingest([event("gate", text)])
            row = fsm.trace()["records"][0]
            expected = 2 if i in clear else None
            self.assertEqual(row["expires_day"], expected, text)
            self.assertEqual(fsm.audit()["calls"]["deadline"], int(i not in clear))
            self.assertEqual(fsm.audit()["calls"]["halflife"], int(i not in clear))
            self.assertEqual(len(fsm.query("now", 2)), 1)
            current = len(fsm.query("now", 30))
            historical = len(fsm.query("previously", 30))
            self.assertEqual((current, historical), (int(i not in clear),)*2)
            result.append(dict(text=text, expires_day=expected, current=current, historical=historical,
                               deadline_calls=fsm.audit()["calls"]["deadline"]))
        EVIDENCE["deadline_context"] = result

    def test_deadline_uncertainty_gate(self):
        # New cases are read only in the test harness. The adapter never reads
        # archived judgments, and receives the same unlabelled event as before.
        folder = HERE / "history" / "v4_2"
        previous = (folder / "independent_before.json").read_bytes()
        self.assertEqual(hashlib.sha256(previous).hexdigest(),
                         "961448d04d8c0c2fc45163e44f757cb812361e1d36cbacfc263bc9ae94981ac1")
        archived = json.loads(previous)["adapter"]["deadlines"]
        self.assertEqual(len(archived), 12)
        results = []
        for i, row in enumerate(archived):
            text = row["text"]
            a = RetrievalAdapter("F", Vectors(), Receipts())
            a.ingest([event("request", text)])
            record = a.trace()["records"][0]
            result = dict(text=text, expiry=record["expires_day"],
                          calls=a.audit()["calls"]["deadline"],
                          day2=len(a.query("now", 2)),
                          day30=len(a.query("now", 30)),
                          past=len(a.query("previously", 30)))
            if i < 8:
                self.assertEqual(result, dict(text=text, expiry=None, calls=1,
                                              day2=1, day30=1, past=1))
                self.assertEqual(a.audit()["calls"]["halflife"], 1)
                self.assertEqual(a.audit()["degraded"], 1)
            else:
                self.assertEqual(result, row)
                self.assertEqual(a.audit()["calls"]["halflife"], 0)
            results.append(result)
        self.assertEqual(results, json.loads(
            (folder / "independent_after.json").read_bytes())["adapter"]["deadlines"])
        EVIDENCE["deadline_uncertainty_gate"] = results

    def test_natural_deadline_callback_outcomes(self):
        # Verify that uncertainty is not automatically treated as no expiry.
        statuses = []
        for result in [dict(status="known", expires_day=5),
                       dict(status="uncertain", expires_day=None),
                       dict(status="none", expires_day=None)]:
            cb = Receipts({"deadline": result})
            a = RetrievalAdapter("F", Vectors(), cb)
            a.ingest([event("log", "Depot: return the permit within three days.", day=2)])
            self.assertEqual(a.audit()["calls"]["deadline"], 1)
            row = a.trace()["records"][0]
            self.assertEqual(row["expires_day"], result["expires_day"])
            self.assertEqual(len(a.query("current", 5)), 1)
            self.assertEqual(len(a.query("current", 6)), int(result["status"] != "known"))
            self.assertEqual(a.audit()["calls"]["halflife"], int(result["status"] != "known"))
            self.assertEqual(a.audit()["degraded"], int(result["status"] == "uncertain"))
            statuses.append(dict(result=result, state=a.trace()["records"][0]["state"],
                                 calls=a.audit()["calls"]))
        EVIDENCE["natural_deadline_callback"] = statuses

    def test_deadline_in_dialogue(self):
        line = "User: The deadline on day 2 was cancelled."
        cb = Receipts({"extract": {"facts": [
            dict(text="Desk: schedule", quote=line, expires_day=2)]},
            "deadline":{"status": "none", "expires_day": None}})
        fsm = RetrievalAdapter("F", Vectors(), cb)
        fsm.ingest([event("record", line)])
        self.assertEqual(fsm.audit()["calls"]["deadline"], 1)
        self.assertEqual(fsm.audit()["degraded"], 1)
        self.assertEqual(len(fsm.query("now", 30)), 1)
        self.assertEqual(fsm.trace()["records"][0]["expires_day"], None)

    def test_window_randomized_alignment(self):
        rng = random.Random(12)
        windows = 0
        for _ in range(2500):
            text = "".join(rng.choices("中英适配\n    abc123.，。;", k=rng.randrange(0, 2048)))
            result = api["_windows"](Vectors(), text)
            windows += len(result)
            self.assertEqual([w[:3] for w in result], Vectors().chunks(text))
            end = 0
            for piece, first, last, lo, hi in result:
                self.assertEqual(text[lo:hi], piece)
                self.assertEqual(text.count("\n", 0, lo)+1, first)
                self.assertEqual(text.count("\n", 0, hi-1)+1, last)
                self.assertFalse(text[end:lo].strip())
                end = hi
            self.assertFalse(text[end:].strip())
        EVIDENCE["source_window_replay"] = {"texts": 2500, "windows": windows, "seed": 12}

    def test_independent_timeline_recount(self):
        rng = random.Random(988)
        system = RetrievalAdapter("F", Vectors(), Receipts())
        timeline = []
        recounts = 0
        for day in range(1, 21):
            additions = []
            for seq in range(3*day-2, 3*day+1):
                subject = f"Sensor-{rng.randrange(5)}"
                color = rng.choice(["amber", "blue", "green"])
                expiry = rng.choice([None, day, day+2])
                statement = f"{subject}: {color}"
                if expiry is not None:
                    statement += f" valid through day {expiry}"
                additions.append(event(f"file-{seq%2}", statement, day, seq))
                timeline.append((subject, color, expiry, statement))
            # Only public text and release coordinates enter the implementation.
            system.ingest(list(reversed(additions)))
            records = system.trace()["records"]
            for i, (subject, color, expiry, _) in enumerate(timeline):
                superseded = any(sub == subject and value != color
                                 for sub, value, _, _ in timeline[i+1:])
                expired = expiry is not None and day > expiry
                expected = {(False, False): "A", (True, False): "S",
                            (False, True): "E", (True, True): "R"}[superseded, expired]
                self.assertEqual(records[i]["state"], expected)
                recounts += 1
        pairs = [(i, j) for i, row in enumerate(timeline)
                 for j, other in enumerate(timeline[:i]) if row[0] == other[0]]
        different = sum(timeline[i][3] != timeline[j][3] for i,j in pairs)
        self.assertEqual(system.audit()["comparisons"], len(pairs))
        self.assertEqual(system.audit()["verified"], different)
        EVIDENCE["timeline_recount"] = {"seed":988, "days":20, "record_checks":recounts,
                                         **short(system)}


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--write"]):
        raise SystemExit("Run with no arguments to verify or --write to save evidence")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Admission)
    names = [test._testMethodName for test in suite]
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    data = {
        "scope": "Synthetic local checks only. All vectors and decisions are fixed.",
        "python": sys.version.split()[0], "checks": result.testsRun, "passed": names,
        "sha256": {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                   for name in ("adapter.py", "check.py")},
        "prompt_id": api["PROMPT_ID"], "evidence": EVIDENCE,
    }
    result_path = HERE / "I1_I2.json"
    if sys.argv[1:] == ["--write"]:
        result_path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    elif result_path.exists():
        frozen = json.loads(result_path.read_text())
        frozen.pop("python")
        data.pop("python")
        if data != frozen:
            raise SystemExit("Mismatch with saved local evidence")
    print(f"{result.testsRun} passed, {len(EVIDENCE)} evidence groups")
