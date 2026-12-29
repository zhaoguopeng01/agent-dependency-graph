"""Test the exact HTTP boundary, billing and paired responses without paid calls."""
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from copy import deepcopy

import httpx
from runner60 import execute, Signal, peers, provider
import g60
from tests.cases import volume
from transport60 import Ledger, LIMIT, MAX_TOKENS, Stop, SETTINGS, CONTEXT, encode_request
import wire60


class Transport(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.events=volume().execute()["events"]
        self.packet=self.events[0]["request"]

    def use(self, method, callback, share=None):
        with provider.session(mock=callback) as client:
            result=execute(self.root,method,"example",*peers.demo_inputs(),client,Signal(),share)
        return result, [json.loads(x) for x in (self.root/result["path"]).read_bytes().splitlines()]

    def response(self, req, event, *, model=provider.MODEL):
        self.assertEqual(req.url,SETTINGS["endpoint"])
        obj=json.loads(req.content)
        self.assertEqual(obj,encode_request(event["request"])[0])
        self.assertEqual(obj["model"],provider.MODEL)
        self.assertTrue(obj["input"][0]["content"].startswith(CONTEXT))
        self.assertNotIn("temperature",obj)
        self.assertFalse(obj["store"])
        value=wire60.encode_fixture(event["request"],event["response"])
        return httpx.Response(200,json=dict(object="response",status="completed",model=model,
            reasoning={"effort":"none"},store=False,service_tier="default",
            output=[dict(type="message",role="assistant",status="completed",
                         content=[dict(type="output_text",text=value)])],
            usage={"input_tokens":200,"input_tokens_details":{"cached_tokens":100},"output_tokens":10,
                   "output_tokens_details":{"reasoning_tokens":0},"total_tokens":210}))

    def test_matched(self):
        tape=iter(self.events)
        shared={}
        x,a=self.use("g60",lambda req:self.response(req,next(tape)),shared)
        y,b=self.use("edge_cascade",lambda req:self.fail("unexpected repeat charge"),shared)
        self.assertIsNone(x["error"])
        self.assertIsNone(y["error"])
        self.assertEqual(x["prediction"],y["prediction"])
        self.assertEqual(x["history_sha256"],y["history_sha256"])
        self.assertEqual(x["metrics"]["net_nusd"],4*(200*1750+10*14000-100*1575))
        self.assertEqual(x["metrics"]["nominal_nusd"],y["metrics"]["nominal_nusd"])
        self.assertNotIn("billed",y["metrics"])
        self.assertFalse(any("offline-placeholder" in str(e) for e in a+b))

    def test_wrong_model_halts(self):
        result,_=self.use("g60",lambda req:self.response(req,self.events[0],model="other"))
        self.assertEqual(result["error"],"model_policy")
        self.assertIsNone(result["prediction"])
        self.assertEqual(result["metrics"]["attempts"],1)

    def test_unconfirmed_no_retry(self):
        def fail(req):
            raise httpx.ReadTimeout("unknown")
        result,log=self.use("g60",fail)
        self.assertEqual(result["error"],"transport")
        self.assertEqual(result["metrics"]["attempts"],1)
        self.assertGreater(result["metrics"]["unknown_nusd"],0)

    def test_budget_before_send(self):
        for i,(tokens,money,calls) in enumerate([(MAX_TOKENS-1,0,0),(0,LIMIT-1,0),(0,0,128)]):
            reader=Ledger(self.root/str(i),"g60","c",None,Signal(),None)
            reader.tokens,reader.money,reader.calls=tokens,money,calls
            with self.assertRaisesRegex(Stop,"budget"):
                reader(self.packet)
            self.assertEqual(reader.trace[-1]["event"],"cap")
            reader.out.close()

    def test_malformed_completion(self):
        def wrong(req):
            r=self.response(req,self.events[0]).json()
            r["output"][0]["content"][0]["text"]='{"claims":[],"claims":[]}'
            return httpx.Response(200,json=r)
        result,_=self.use("g60",wrong)
        self.assertEqual(result["error"],"response")
        self.assertEqual(result["metrics"]["billed"],1)

    def test_injection_of_eval_fields(self):
        for key in ("query","gold_status_after","old_states"):
            packet=deepcopy(self.packet)
            packet["input"]["incoming"][key]="secret"
            with self.assertRaises(ValueError):
                encode_request(packet)

