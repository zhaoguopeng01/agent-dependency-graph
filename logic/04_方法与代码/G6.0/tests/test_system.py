"""End-to-end trace, counterexample and provenance checks."""
from copy import deepcopy
import unittest

import g60
from .cases import alternate, chain, volume
from .integration import five_way, mechanism_checks


class Offline(unittest.TestCase):
    def test_native_ranking_with_fixed_vectors(self):
        # No encoder: exercise the original CUP ranker's matrix order, ties and top-k.
        import numpy as np
        from types import SimpleNamespace
        from peers._cup.retrieval.embedding import TransformerRetriever
        seen = []
        def vectors(texts):
            seen.extend(texts)
            return np.array([[1.,0.], [0.,1.], [1.,0.], [1.,0.]])
        dummy = SimpleNamespace(_encode=vectors, _torch=SimpleNamespace(mm=np.matmul))
        ranked = TransformerRetriever.rank(dummy,query_text="item",candidates=["left","right","other"],
                                           text_getter=str,top_k=2)
        self.assertEqual(seen, ["item","left","right","other"])
        self.assertEqual([e["item"] for e in ranked],["right","other"])

    def test_no_native_retrieval_without_vector_model(self):
        from peers._cup.retrieval.embedding import build_retriever
        with self.assertRaises(ValueError):
            build_retriever(None)

    def test_joint_dependency_alternative_with_shared_history(self):
        from .cases import Script, claim, write, link, binding, direct, review, finding
        a,b,c,d,q = items = [claim(k,"Resource "+k+" is available.") for k in "abcd"] + [
            claim("q","Workshop runs with A+B or with C+D.")]
        s = Script(items, "Resource a has been withdrawn.")
        s.writes[4] = write(q, binding(q, [link(a,q),link(b,q)], [link(c,q),link(d,q)]))
        s.changes = [direct(a,s.update)]
        s.reviews = [review(a,s.update,"LOST",change=s.changes[0])]
        s.reviews.extend(review(x,s.update,"HOLDS") for x in (b,c,d))
        s.reviews.append(review(q,s.update,"HOLDS",list("abcd")))
        s.findings = [finding(q)]
        g, e = s.execute(), s.execute("edge_cascade")
        self.assertEqual(g["history_sha256"],e["history_sha256"])
        self.assertEqual(g["prediction"]["statuses"]["q"],"CURRENT")
        self.assertEqual(e["prediction"]["statuses"]["q"],"UNCERTAIN")
        self.assertLessEqual(len(g["events"]),len(e["events"]))

    def test_all_arms(self):
        trial = five_way()
        self.assertEqual(trial["summary"]["paired_records"], 50)
        self.assertTrue(trial["scoring"]["primary_defined"])
        self.assertEqual(len(trial["scoring"]["mappings"]),5)

    def test_examples(self):
        self.assertEqual(len(mechanism_checks()),5)

    def test_shared_checkpoint(self):
        s = chain(missing=True)
        a = g60.Session("g60",s)
        for event in s.history:
            a.ingest(event)
        pin = a.seal()
        checkpoint = a.checkpoint()
        calls = []
        def reply(req):
            calls.append(req["stage"])
            return s(req)
        for mode in ["edge_cascade","g60"]:
            b = g60.Session.resume(checkpoint, mode, reply, expected_pin=pin)
            self.assertEqual(pin,b.checkpoint()["pin"])
            packet = b.update(s.update,case_id="X",run_id="test")
            self.assertTrue(g60.verify(packet))
        self.assertEqual(calls,["forward","reverse","check"]*2)
        with self.assertRaises(ValueError):
            g60.Session.resume(checkpoint,"full_context",reply,expected_pin=pin)
        checkpoint["events"][0]["response"]["claims"][0]["scope"] = "other"
        with self.assertRaises(ValueError):
            g60.Session.resume(checkpoint,"g60",reply,expected_pin=pin)

    def test_contradiction_created_by_later_repair(self):
        s = chain(missing=True)
        s.reviews[-1]["finding"] = "HOLDS"
        s.findings = s.findings[:1]
        trace = s.execute()["trace"]
        self.assertNotIn("d",trace["disputes"])
        self.assertIn("d",trace["unresolved"])
        self.assertEqual(trace["final"]["statuses"]["d"],"UNCERTAIN")

    def test_observer_keeps_failure_trace(self):
        s = volume()
        s.reviews[1]["old_quote"] = "not in the text"
        trace = []
        with self.assertRaises(ValueError):
            g60.run("g60","example","r1",s.history,s.update,s,trace=trace)
        self.assertEqual(len(trace[0]["commits"]),2)
        self.assertEqual(trace[0]["events"][-1]["request"]["stage"],"reverse")
        self.assertNotIn("prediction",trace[0])

    def test_no_reference_in_source_projection(self):
        s = alternate()
        for arm in ["g60","edge_cascade","full_context"]:
            self.assertEqual(g60.inspect_inputs(arm,s.history,s.update),[*s.history,s.update])
            hidden = deepcopy(s.update)
            hidden["gold_answer"] = "no"
            with self.assertRaises(ValueError):
                g60.inspect_inputs(arm,s.history,hidden)
            with self.assertRaises(ValueError):
                g60.inspect_inputs(arm,s.history,s.history[-1])

    def test_disagreement_bound(self):
        s = chain(missing=True)
        s.findings[0].update(result="UNRESOLVED",binding=None)
        p = s.execute()
        self.assertEqual(p["prediction"]["statuses"]["c"],"UNCERTAIN")
        self.assertEqual(p["prediction"]["statuses"]["d"],"UNCERTAIN")
        self.assertEqual(sum(e["request"]["stage"]=="check" for e in p["events"]),1)

