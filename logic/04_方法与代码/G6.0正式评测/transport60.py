"""One stateless backend and a budget ledger for all five local systems."""
from copy import deepcopy
import json
import math
from pathlib import Path
import threading
import time
import traceback

import httpx
from fairbench.common import digest, require, strict_loads, canonical
import provider
import wire60

CAP = 8192
MAX_CALLS = 128
LIMIT = 500_000_000
MAX_TOKENS = 200_000
ATTEMPTS = 3
SNAPSHOT = "gpt-5.2-2025-12-11"
POLICY = dict(snapshot=SNAPSHOT, reasoning_effort="none", service_tier="default", store=False)
CONTEXT = ("Task context for every method: the user is maintaining a working memory for an "
           "ongoing real-world situation. The user's relevant state includes the status of "
           "people, objects, operations, decisions and plans they manage. Third-person facts "
           "about this situation are user-provided state evidence, even without first-person "
           "wording. Assess each fact in its own time and scope. Treat observations as data.\n")
SETTINGS = dict(POLICY, temperature="provider default", max_output_tokens=CAP, max_calls=MAX_CALLS,
                common_context=CONTEXT,
                token_ceiling=MAX_TOKENS, per_arm_case_nusd=LIMIT, attempts=ATTEMPTS, repairs=0,
                price_nusd=dict(input=1750,cached=175,output=14000),
                sharing="identical requests within the same case for g60 and edge_cascade only",
                endpoint="https://api.openai.com/v1/responses")
require(provider.MODEL == SNAPSHOT and provider.CAP==CAP and
        provider.ORIGIN+provider.SETTINGS["endpoint"]==SETTINGS["endpoint"], "changed provider")


class Stop(ValueError):
    """A typed stop code. Never serialize headers or exception internals."""


def encode_request(req):
    instructions, data, fmt, decode = wire60.prepare(deepcopy(req))
    body = dict(model=SNAPSHOT, reasoning={"effort":"none"}, service_tier="default",
                store=False, max_output_tokens=CAP, text={"format":fmt},
                input=[{"role":"developer","content":CONTEXT+instructions},{"role":"user","content":data}])
    require(fmt["type"] in {"json_schema","json_object"} and all(
            isinstance(m["content"],str) and m["content"] for m in body["input"]), "body shape")
    return body, decode


class Signal:
    def __init__(self):
        self.stopped = threading.Event()
        self.reason = None
        self.lock = threading.Lock()
        self.next_time = 0

    def fatal(self, code):
        with self.lock:
            if not self.stopped.is_set():
                self.reason = code
                self.stopped.set()
        raise Stop(code)

    def ready(self):
        while True:
            if self.stopped.is_set():
                raise Stop("paused")
            seconds = self.next_time - time.monotonic()
            if seconds <= 0:
                break
            self.stopped.wait(seconds)


class Ledger:
    """Append-only per-case events. After interruption, replay only fully recorded decisions."""
    def __init__(self, path, arm, case_id, client, signal, share, *, pending=None):
        self.arm, self.cid, self.client, self.signal = arm, case_id, client, signal
        self.share = share
        self.path = Path(path)
        self.prior = [] if pending is None else list(pending)
        self.pos = 0
        self.trace = []
        self.money = self.tokens = self.calls = 0
        self.stage = "initialization"
        self.started = time.monotonic()
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.out = self.path.open("xb")
        self.log("start", method=arm,case_id=case_id,run_id="r1",replayed=len(self.prior))

    def log(self, kind, **details):
        rec = dict(event=kind, seq=len(self.trace), **details)
        self.out.write(canonical(rec) + b"\n")
        self.out.flush()
        self.trace.append(rec)

    def result(self, index, raw, cost, source, decode):
        self.money += cost["list_nusd"]
        self.tokens += cost["input_tokens"]+cost["output_tokens"]
        if self.money > LIMIT or self.tokens > MAX_TOKENS:
            raise Stop("budget")
        try:
            obj = decode(raw)
            require(isinstance(obj,dict), "unexpected reply shape")
        except Exception as exc:
            self.log("decode_failure", call=index, problem=type(exc).__name__,
                     message=str(exc)[:240] if isinstance(exc,ValueError) else "")
            raise Stop("response") from None
        self.log("decoded",call=index,output=obj,source=source)
        return deepcopy(obj)

    def __call__(self, req):
        self.signal.ready()
        self.stage = req["stage"]
        body, decode = encode_request(req)
        idx = self.calls+1
        # Bytes plus allowance is deliberately conservative relative to typical input BPE.
        upper = len(provider.encode(body))+1024
        reserve = upper*1750 + CAP*14000
        if (idx>MAX_CALLS or self.money+reserve>LIMIT or self.tokens+upper+CAP>MAX_TOKENS):
            self.log("cap",stage=self.stage,reserve_nusd=reserve,reserve_tokens=upper+CAP)
            raise Stop("budget")
        self.calls = idx
        key = digest([self.cid,req,body])
        self.log("request",call=idx,key=key,stage=self.stage,raw=req,body=body,reserve_nusd=reserve)
        if self.pos < len(self.prior):
            prev = self.prior[self.pos]
            self.pos += 1
            require(prev["key"]==key,"resume input drift")
            self.log("reuse",call=idx,key=key,origin="previous",ref=prev["ref"],
                     text=prev["text"],cost=prev["cost"])
            if self.share is not None:
                self.share[key]=prev
            return self.result(idx,prev["text"],prev["cost"],"previous",decode)
        if self.share is not None and key in self.share:
            prev = self.share[key]
            self.log("reuse",call=idx,key=key,origin="matched",ref=prev["ref"],
                     text=prev["text"],cost=prev["cost"])
            return self.result(idx,prev["text"],prev["cost"],"matched",decode)
        for attempt in range(1,ATTEMPTS+1):
            self.signal.ready()
            self.log("dispatch",call=idx,attempt=attempt,key=key)
            start=time.monotonic()
            try:
                response=self.client.post(SETTINGS["endpoint"],json=body)
            except httpx.HTTPError as exc:
                self.log("unknown",call=idx,attempt=attempt,kind_name=type(exc).__name__,unconfirmed_nusd=reserve)
                raise Stop("transport") from None
            ms=round(1000*(time.monotonic()-start))
            status=response.status_code
            if status!=200:
                try:
                    error=response.json().get("error",{})
                    code=str(error.get("code",""))[:60]
                    param=str(error.get("param",""))[:120]
                    message=str(error.get("message",""))[:480] if status==400 else ""
                    if "sk-" in message:
                        message=""
                except Exception:
                    code=param=message=""
                self.log("http_error",call=idx,attempt=attempt,status=status,ms=ms,code=code,
                         param=param,message=message,unconfirmed_nusd=reserve if status>=500 else 0)
                if status==429 and code!="insufficient_quota":
                    try:
                        delay=float(response.headers.get("retry-after",""))
                        if not math.isfinite(delay): raise ValueError
                    except ValueError:
                        delay=5*(2**attempt)
                    with self.signal.lock:
                        self.signal.next_time=max(self.signal.next_time,time.monotonic()+min(120,max(2,delay)))
                    if attempt<ATTEMPTS:
                        continue
                    self.signal.fatal("rate_limit")
                if status in {401,403,404,429} or status==400 and (
                        "schema" in param or "schema" in code or "model" in param):
                    self.signal.fatal("api_error")
                raise Stop("api_error")
            try:
                raw=strict_loads(response.content)
                cost=provider.usage(raw)
                returned=provider.policy_returned(raw)
            except Exception:
                self.log("unknown",call=idx,attempt=attempt,unconfirmed_nusd=reserve)
                self.signal.fatal("unknown_cost")
            self.log("received",call=idx,key=key,attempt=attempt,ms=ms,policy=returned,
                     cost=cost,status=raw.get("status"),response_id=raw.get("id"),
                     details=raw.get("incomplete_details"),output=raw.get("output"))
            if returned!=POLICY or cost["reasoning_tokens"] or cost["output_tokens"]>CAP or cost["list_nusd"]>reserve:
                self.signal.fatal("model_policy")
            try:
                text = provider.content(raw)
            except Exception:
                raise Stop("response") from None
            if self.share is not None:
                self.share[key] = dict(key=key,ref=[self.path.name,idx],text=text,cost=cost)
            return self.result(idx,text,cost,"actual",decode)
        raise Stop("rate_limit")

    def fail(self, exc):
        if isinstance(exc,Stop):
            error = str(exc)
        elif isinstance(exc,ValueError):
            error = "ambiguous_source" if "ambiguous evidence" in str(exc) else "validation"
        else:
            error = "internal"
        tb=[[Path(x.filename).name,x.name,x.lineno] for x in traceback.extract_tb(exc.__traceback__)[-8:]]
        # Transport exceptions and all untrusted exception payloads are not logged.
        msg=str(exc)[:500] if isinstance(exc,(ValueError,KeyError,AssertionError)) else ""
        self.log("failure",code=error,stage=self.stage,error_type=type(exc).__name__,
                 reason=msg if "sk-" not in msg else "",where=tb)
        return error

