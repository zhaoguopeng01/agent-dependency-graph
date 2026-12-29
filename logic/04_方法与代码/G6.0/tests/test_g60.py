"""Contract checks on invented records. Never consult the formal benchmark."""
from copy import deepcopy
from itertools import product
import unittest

import g60
from g60.contracts import digest, serialize
from .cases import (Script, alternate, binding, chain, claim, direct, finding,
                    formula, link, review, volume, write)


def output(s, **options):
    return s.execute(**options)["prediction"]


class Behavior(unittest.TestCase):
    def test_version_and_value(self):
        p = volume().execute()
        self.assertTrue(g60.verify(p))
        self.assertEqual(p["historical"]["arithmetic"]["b"], {"verified":True, "result":"9"})
        self.assertEqual(p["trace"]["final"]["recomputed"], {"b": "12"})
        self.assertEqual(p["prediction"]["statuses"], {"a":"HISTORICAL", "b":"NEEDS_RECOMPUTE"})
        self.assertEqual(p["prediction"]["invalidated"], ["a","b"])

    def test_lost_input_unknown_new_amount(self):
        s = volume()
        s.changes[0]["new_number"] = None
        p = s.execute()
        self.assertFalse(p["trace"]["final"]["recomputed"])
        self.assertIn("b", p["prediction"]["invalidated"])

    def test_new_value_same_result(self):
        a, b, fee = claim("a","Order has four tickets.",value="4"), claim(
            "b","Price per ticket is 5.",value="5"), claim("c","Total is 4 times 5.",kind="VALUE",value="20")
        s = Script([a,b,fee], "Order now has 2 tickets at 10 each.")
        edges = [link(x, fee, relation="DERIVED_FROM",basis="CALCULATION") for x in [a,b]]
        f = formula(a,"*",fee,None) | dict(right_node="b")
        s.writes[-1] = write(fee, binding(fee, edges, formula=f))
        s.changes = [direct(x,s.update,"REPLACE") | dict(new_number=n)
                     for x, n in [(a,"2"),(b,"10")]]
        s.reviews = [review(c,s.update,"LOST",change=d) for c,d in zip([a,b],s.changes)]
        s.reviews.append(review(fee,s.update,"HOLDS",["a","b"]))
        s.findings = [finding(fee)]
        result = s.execute()
        self.assertEqual(result["trace"]["final"]["recomputed"], {"c":"20"})
        self.assertEqual(result["prediction"]["statuses"]["c"],"CURRENT")

    def test_formula_failure_cannot_assert_stale(self):
        for value in ("0","7"):
            s = volume()
            s.writes[-1]["bindings"][0]["formula"]["constant"] = value
            s.findings = [finding(s.claims[-1])]
            p = s.execute()
            self.assertFalse(p["historical"]["arithmetic"]["b"]["verified"])
            self.assertEqual(p["prediction"]["statuses"]["b"], "UNCERTAIN")

    def test_sequential_propagation(self):
        p = chain().execute()
        self.assertEqual(p["trace"]["final"]["rounds"], [["b"],["c"],["d"]])
        self.assertEqual(p["prediction"]["invalidated"], list("abcd"))

    def test_counterfactual_recovery(self):
        s = chain(missing=True)
        p, ablation = s.execute(), s.execute(reverse=False)
        self.assertEqual(p["history_sha256"], ablation["history_sha256"])
        self.assertEqual(ablation["prediction"]["invalidated"], ["a","b"])
        self.assertEqual(p["prediction"]["invalidated"], list("abcd"))
        self.assertEqual(p["trace"]["edits"][0]["added_parents"], ["b"])
        self.assertEqual([row["target"] for row in p["historical"]["dependencies"]], ["b","d"])
        self.assertEqual(p["trace"]["edits"][0]["at"], 5)
        self.assertEqual(len(p["events"]), 7)
        self.assertTrue(g60.verify(p))

    def test_reverse_identifies_missing_direct(self):
        s = chain()
        s.changes = []
        s.findings = [finding(x) for x in s.claims]
        p = s.execute()
        self.assertEqual(p["trace"]["forward"]["invalidated"], [])
        self.assertEqual(p["prediction"]["invalidated"], list("abcd"))

    def test_independent_old_document_removes_only_bad_link(self):
        a = claim("a","A printer is used by office X.")
        b = claim("b","Office X has a standing permit issued independently by the city.")
        s = Script([a,b],"The printer was returned.")
        s.writes[1] = write(b,binding(b,[link(a,b)]))
        s.changes = [direct(a,s.update)]
        s.reviews = [review(a,s.update,"LOST",change=s.changes[0]),review(b,s.update,"HOLDS")]
        s.findings = [finding(b,"INDEPENDENT")]
        p = s.execute()
        self.assertEqual(p["trace"]["forward"]["invalidated"], ["a","b"])
        self.assertEqual(p["prediction"]["invalidated"], ["a"])
        self.assertEqual(p["trace"]["edits"][0]["independent_source"], "h1")

    def test_no_edge_on_nomination_alone(self):
        s = chain(missing=True)
        s.findings[0] = finding(s.claims[2])
        p = s.execute()
        self.assertFalse(p["trace"]["edits"])
        self.assertEqual(p["prediction"]["statuses"]["c"], "UNCERTAIN")

    def test_alternatives(self):
        self.assertEqual(output(alternate())["alt_support"], ["c"])
        self.assertEqual(output(alternate(True))["invalidated"], ["a","c"])
        self.assertEqual(output(alternate(),method="edge_cascade")["alt_support"], ["c"])

    def test_incoming_support_and_guard(self):
        a, b = claim("a","Lab A is available."), claim("b","Calibration can run at A.")
        s = Script([a,b],"Lab A closed. Lab C guarantees the same calibration job on time.")
        s.writes[1] = write(b,binding(b,[link(a,b)]))
        support = {x:b[x] for x in ("scope","use","value")} | {"sufficient":True}
        s.changes = [direct(a,s.update), direct(b,s.update,"RENEW") | {"support":support}]
        s.reviews = [review(a,s.update,"LOST",change=s.changes[0]),review(b,s.update,"HOLDS",change=s.changes[1])]
        self.assertEqual(output(s)["alt_support"],["b"])
        s.reviews[-1]["direct"] = None
        s.findings = [finding(b)]
        self.assertEqual(output(s)["statuses"]["b"], "UNCERTAIN")
        support["use"] = "a different job"
        with self.assertRaises(ValueError):
            s.execute()

    def test_open_coverage_not_automatic_loss(self):
        s = alternate(True)
        s.writes[-1]["bindings"][0]["exhaustive"] = False
        self.assertEqual(output(s,reverse=False)["statuses"]["c"], "UNCERTAIN")

    def test_inferred_links_do_not_upgrade_from_agreement(self):
        for answer in ("UNKNOWN","HOLDS","LOST"):
            s = alternate(True)
            s.writes[-1]["bindings"][0]["routes"][0][0]["basis"] = "INFERRED"
            s.reviews[-1]["finding"] = answer
            s.findings = [finding(s.claims[-1])]
            self.assertEqual(output(s)["statuses"]["c"], "UNCERTAIN")

    def test_arbitration_cannot_confirm_disputed_update(self):
        s = volume()
        s.reviews[0]["finding"], s.reviews[0]["direct"] = "HOLDS", None
        s.findings = [finding(s.claims[0])]
        self.assertEqual(output(s)["statuses"], {"a":"UNCERTAIN", "b":"UNCERTAIN"})

    def test_circular_and_grounded(self):
        a,b,c = [claim(k, k+" is available.") for k in "abc"]
        s = Script([a,b,c])
        s.writes[1] = write(b,binding(a,[link(b,a)]),binding(b,[link(a,b)]))
        self.assertEqual(output(s,reverse=False)["statuses"]["b"], "UNCERTAIN")
        s.writes[2] = write(c, binding(a,[link(b,a)], [link(c,a)]))
        self.assertEqual(output(s,reverse=False)["statuses"]["b"], "CURRENT")
        s.changes = [direct(c,s.update)]
        self.assertEqual(output(s,reverse=False)["statuses"]["b"], "UNCERTAIN")

    def test_common_cause_not_independent(self):
        s = chain()
        a,b,c,d = s.claims
        s.writes[2] = write(c,binding(c,[link(a,c)]))
        s.writes[-1] = write(d,binding(d,[link(b,d)],[link(c,d)]))
        self.assertEqual(output(s,reverse=False)["invalidated"],list("abcd"))

    def test_weak_not_transitive(self):
        s = chain()
        a,b,c,d = s.claims
        s.writes[1] = write(b,binding(b,weak=[link(a,b)]))
        self.assertEqual(output(s,reverse=False)["statuses"],
                         dict(a="STALE",b="DOWNWEIGHT",c="CURRENT",d="CURRENT"))

    def test_scoped_change_and_fabricated_scope(self):
        a,b = claim("a","Office runs daily."), claim("b","Booking for Wednesday.")
        s = Script([a,b],"Office closes on Tuesday.")
        s.changes = [direct(a,s.update,"EXCEPTION","Tuesday")]
        for window, state in [(None,"UNCERTAIN"),("Wednesday","CURRENT")]:
            s.writes[1] = write(b,binding(b,[link(a,b,window=window)]))
            self.assertEqual(output(s,reverse=False)["statuses"], {"a":"CURRENT","b":state})
        s.writes[1] = write(b,binding(b,[link(a,b,window="Tuesday")]))
        with self.assertRaisesRegex(ValueError,"window"):
            s.execute(reverse=False)
        b = claim("b","Booking on Tuesday.")
        s.history[1]["text"] = b["quote"]
        s.writes[1] = write(b,binding(b,[link(a,b,window="Tuesday")]))
        self.assertEqual(output(s,reverse=False)["invalidated"],["b"])

    def test_late_premise_and_context_only(self):
        s = alternate()
        a,b,c = s.claims
        s.history = [s.history[i] for i in (2,0,1)]
        s.writes = [write(c),write(a),write(b,binding(c,[link(a,c)],[link(b,c)]))]
        s.history.append(dict(id="xref",text="See the prior record."))
        s.writes.append(dict(claims=[],archive=[],bindings=[],context_reason="cross reference"))
        p = s.execute()
        self.assertEqual(p["versions"][0]["write"]["bindings"],[])
        self.assertEqual(p["prediction"]["alt_support"],["c"])
        self.assertNotIn("xref",p["prediction"]["observations"].values())

    def test_history_protected(self):
        s = chain()
        s.writes[-1]["archive"] = ["b"]
        self.assertEqual(output(s,reverse=False)["statuses"]["b"],"HISTORICAL")
        self.assertNotIn("b",output(s,reverse=False)["invalidated"])

    def test_two_routes_and_matched_edge_control(self):
        a,b,c,d,x = nodes = [claim(k, "Input "+k) for k in "abcdx"]
        s = Script(nodes)
        s.writes[-1] = write(x, binding(x, [link(a,x),link(b,x)], [link(c,x),link(d,x)]))
        for bits in product((False,True), repeat=4):
            s.changes = [direct(n,s.update) for n,on in zip(nodes,bits) if not on]
            p = s.execute(reverse=False)
            expected = (bits[0] and bits[1]) or (bits[2] and bits[3])
            self.assertEqual(p["prediction"]["statuses"]["x"]=="CURRENT",expected)
            e = s.execute("edge_cascade",reverse=False)
            self.assertEqual(e["history_sha256"],p["history_sha256"])
            self.assertEqual(e["prediction"]["statuses"]["x"]=="CURRENT",all(bits))

    def test_full_context_review(self):
        s = volume()
        s.flat["whole_review"][1]["action"] = "KEEP"
        s.flat["whole_resolve"] = [s.flat["whole"][1]]
        p = s.execute("full_context")
        self.assertEqual(p["prediction"]["invalidated"],["a","b"])
        self.assertEqual(p["trace"]["disputes"],["b"])
        self.assertTrue(g60.verify(p))


class Boundaries(unittest.TestCase):
    def test_independent_packets(self):
        s = chain(missing=True)
        events = s.execute()["events"]
        for i, e in enumerate(events):
            k, msg = e["request"]["stage"],e["request"]["input"]
            if k in {"write","check"}:
                self.assertNotIn(s.update["text"],serialize(msg))
            if k == "write":
                self.assertEqual(msg["history"],s.history[:i])
                self.assertEqual(msg["incoming"],s.history[i])
            if k in {"reverse","check"}:
                self.assertNotIn("dependencies",msg)
                self.assertNotIn("changes",msg)
                self.assertNotIn("checks",msg)
        self.assertEqual([e["request"]["stage"] for e in events][-3:], ["forward","reverse","check"])

    def test_evidence_identity_and_fabrication(self):
        for field, val in [("target","new"),("old_quote","not quoted"),("field","another field"),
                           ("new_number","999"),("update_quote","unknown")]:
            s = volume()
            s.changes[0][field] = val
            with self.assertRaises(ValueError):
                s.execute()
        for field,val in [("parent","b"),("target_quote","not quoted"),("parent_quote","alien")]:
            s = volume()
            s.writes[1]["bindings"][0]["routes"][0][0][field] = val
            with self.assertRaises(ValueError):
                s.execute()

    def test_bad_observation_never_issued(self):
        for field in ("gold_status_after","query","case_id","answer"):
            session = g60.Session("g60", None)
            with self.assertRaises(ValueError):
                session.ingest({"id":"h","text":"hello",field:"forbidden"})
            self.assertEqual(session.dialogue.events, [])

    def test_reject_unknown_or_missing_and_duplicate(self):
        for option in ("missing","duplicate","forbidden","unknown"):
            s = volume()
            if option=="missing":
                s.reviews.pop()
            if option=="duplicate":
                s.reviews.append(s.reviews[0])
            if option=="forbidden":
                s.reviews[0]["status"] = "STALE"
            if option=="unknown":
                s.reviews[-1]["parents"] = ["bad"]
            with self.assertRaises(ValueError):
                s.execute()

    def test_reject_unproposed_repair(self):
        s = chain(missing=True)
        s.findings[0]["binding"]["routes"][0][0] = link(s.claims[0],s.claims[2])
        with self.assertRaisesRegex(ValueError,"second source"):
            s.execute()

    def test_mutated_packet_and_reordered_replies(self):
        p = volume().execute()
        p["prediction"]["invalidated"] = []
        with self.assertRaises(ValueError):
            g60.verify(p)
        p["sha256"] = digest({k:v for k,v in p.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"mismatch"):
            g60.verify(p)
        p = volume().execute()
        p["events"].reverse()
        p["sha256"] = digest({k:v for k,v in p.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"displaced"):
            g60.verify(p)

    def test_history_immutable_and_one_update(self):
        s = volume()
        session = g60.Session("g60",s)
        for event in s.history:
            session.ingest(event)
        session.seal()
        with self.assertRaises(ValueError):
            session.ingest(s.history[0])
        session.update(s.update,case_id="case",run_id="run")
        with self.assertRaises(ValueError):
            session.update(s.update,case_id="case",run_id="run")

    def test_invalid_json_and_no_retries(self):
        for raw in ('{"claims":[],"claims":[]}',"NaN",b'{"foo":[]}'):
            session = g60.Session("g60",lambda req:raw)
            with self.assertRaises(ValueError):
                session.ingest({"id":"t","text":"hello"})
            self.assertEqual(session.phase,"failed")
            self.assertEqual(len(session.dialogue.events),1)

    def test_json_bytes(self):
        s = volume()
        p = g60.run("g60","demo","r",s.history,s.update,lambda req: serialize(s(req)).encode())
        self.assertTrue(g60.verify(p))

