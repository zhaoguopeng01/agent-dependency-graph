"""Offline transport checks with historical synthetic data and dynamic schemas only."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator, ValidationError
import peers
from peers._source import replay, digest, encode
from peers.fixture import _respond, FixtureRanking
from tests.cases import volume
import wire60 as w


def round_trip(case, request, obj):
    before = deepcopy(request)
    instructions, inp, fmt, decode = w.prepare(request)
    case.assertEqual(before,request)
    case.assertEqual(json.loads(inp),request["input"])
    if request["stage"] in w._CUP:
        case.assertEqual(fmt,{"type":"json_object"})
        case.assertEqual(instructions,request["system"])
        case.assertEqual(inp,request["user"])
    else:
        case.assertTrue(fmt["strict"])
        case.assertEqual(fmt["type"],"json_schema")
        case.assertNotIn("anyOf",fmt["schema"])
        case.assertTrue(instructions.startswith(request["system"]))
    encoded = w.encode_fixture(request,obj)
    if "schema" in fmt:
        Draft202012Validator(fmt["schema"]).validate(json.loads(encoded))
    case.assertEqual(obj,decode(encoded))


def signed(req):
    req = {k:v for k,v in req.items() if k!="request_sha256"}
    return dict(req,request_sha256=digest(encode(req)))


class WireTests(unittest.TestCase):
    def test_entire_synthetic_tape(self):
        path = Path(__file__).resolve().parents[2] / "05_实验记录/G60-SCB-OFFLINE-001/原始记录/synthetic-traces.json.gz"
        obj = json.loads(gzip.decompress(path.read_bytes()))
        stages = set()
        count = 0
        for packet in obj["five_way"]["traces"] + list(obj["mechanisms"].values()):
            if "events" in packet:
                stream = [(e["request"],e["response"]) for e in packet["events"]]
            else:
                stream = zip(packet["requests"],packet["responses"],strict=True)
            for req, answer in stream:
                round_trip(self,req,answer)
                stages.add(req["stage"])
                count += 1
        self.assertEqual(count, 668)
        self.assertEqual(stages,(set(w._GRAPH)|set(w._CUP)|set(w._V3)) - {"whole_resolve","cup.invalidation_judge","influence"})

    def test_cup_hidden_stage(self):
        seen = set()
        def hand(req):
            stage, x = req["stage"], req["input"]
            seen.add(stage)
            if stage == "cup.latent_invalidation_proposer" and x["session_id"] == "s_002":
                answer = dict(proposals=[dict(target_bucket="finance_and_resources",
                    target_local_track="resource_linked_adjustment", target_item_id_hint="p_00002",
                    target_old_value=peers.demo_inputs()[0][1]["text"], trigger_delta_ids=["d_00003"],
                    evidence_chunk_ids=["c_00003"], reason="Changed capacity.", confidence=1)])
            elif stage == "cup.invalidation_judge":
                answer = dict(decision="INDIRECT_INVALIDATE",target_item_id="p_00002",
                              reason="Lost support.")
            else:
                answer = _respond(req)
            round_trip(self,req,answer)
            return answer
        peers.run("cup_cascade","local","r1",*peers.demo_inputs(),hand,embed=FixtureRanking())
        self.assertTrue(set(w._CUP) <= seen)

    def test_full_resolution(self):
        sample = volume()
        sample.flat["whole_review"][1]["action"]="KEEP"
        sample.flat["whole_resolve"]=[sample.flat["whole"][1]]
        event = sample.execute("full_context")["events"][-1]
        self.assertEqual(event["request"]["stage"],"whole_resolve")
        round_trip(self,event["request"],event["response"])

    def test_restricted_dynamic_branches(self):
        native = replay.ver
        req = next(r for r in peers.demo("stategraph")["requests"] if r["stage"]=="verify")
        for present in (True,False):
            influence = dict(influence_present=present, influence_component="TIMING" if present else "NONE",
                             evidence_refs=["P","D"] if present else [],reason="Evidence.")
            request = signed(dict(stage="influence",system=native.INFLUENCE_SYSTEM,schema=native.INFLUENCE_SCHEMA,
                                  input={x:"test" for x in w._V3["influence"].split()}))
            round_trip(self,request,influence)
            for kind in ["PROVISIONAL_DERIVED_CONCLUSION","ACTION_EXECUTION_ELIGIBILITY","OTHER"]:
                context = dict(verification_claims={"D":{"kind":kind}},evidence={"P":"p","D":"d","O":None})
                schema = native.verification_response_schema(context,influence)
                candidate = signed(dict(req,schema=schema))
                for branch in schema["anyOf"]:
                    props = branch["properties"]
                    answer = {name:props[name]["enum"][0] for name in
                              ("decision","dependent_if_prerequisite_invalid","direction_supported")}
                    answer.update(reason="A reason.",evidence_refs=["P","D"],confidence=0.7)
                    round_trip(self,candidate,answer)

    def test_reject_bad_fields_or_values(self):
        req = next(r for r in peers.demo("stategraph")["requests"] if r["stage"]=="verify")
        decode = w.prepare(req)[3]
        for text in ("{}", "null", "[]", '{"a":0,"a":1}', '{"a":NaN}', '{"a":1e500}'):
            with self.assertRaises((ValueError,ValidationError)):
                decode(text)
        for key in ("query","answer","gold_answer","depth_stratum"):
            bad = deepcopy(req)
            bad["input"]["tested_claims"][key] = "forbidden"
            with self.assertRaises(ValueError):
                w.prepare(signed(bad))
        with self.assertRaises(ValueError):
            w.prepare(dict(req,request_sha256="moved"))

    def test_reject_cup_drift(self):
        req = peers.demo("cup_cascade")["requests"][0]
        for field, value in [("user","{}"),("native_options",{"model":"other"})]:
            with self.assertRaises(ValueError):
                w.prepare(signed(dict(req,**{field:value})))
        with self.assertRaises(ValueError):
            w.prepare(req)[3]("{}")


if __name__ == "__main__":
    unittest.main()
