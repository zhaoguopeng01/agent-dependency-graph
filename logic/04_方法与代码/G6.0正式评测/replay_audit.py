"""Additional read-only audit. Replay native engines using ONLY sealed responses.

The registered launch.py verify/score stay authoritative. No adjustment, relabelling,
generation, new cases or replacement of the registered score occurs here.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launch import setup, ENTRY, RUN
setup("verify")
from runner60 import (g60, peers, read, sha, require, tasks, encode_request, canonical,
                      digest, ObservedRanking)
from verification import rows
import retrieval


def take(events, kind):
    return [e for e in events if e["event"] == kind]


class Tape:
    def __init__(self, log, case):
        self.case = case
        self.events = [e for e in log if e["event"] in {"request", "rank", "cap"}]
        self.replies = {e["call"]:e for e in log if e["event"] in {"received","reuse"}}
        self.decoded = {e["call"]:e for e in take(log,"decoded")}
        self.idx = 0

    def step(self, kind):
        require(self.idx < len(self.events), "unrecorded interaction")
        e = self.events[self.idx]
        require(e["event"] == kind, "out-of-order interaction")
        self.idx += 1
        return e

    def __call__(self, req):
        if self.idx < len(self.events) and self.events[self.idx]["event"]=="cap":
            require(self.step("cap")["stage"]==req["stage"], "cap stage")
            raise Boundary("budget")
        e = self.step("request")
        require(canonical(req)==canonical(e["raw"]), "native request differs")
        body, decode = encode_request(req)
        require(body == e["body"] and digest([self.case,req,body])==e["key"],"body differs")
        k = e["call"]
        if k not in self.replies or k not in self.decoded:
            raise Boundary("no_decoded_output")
        source = self.replies[k]
        raw = (source["text"] if source["event"]=="reuse" else
               source["output"][0]["content"][0]["text"])
        obj = decode(raw)
        require(obj==self.decoded[k]["output"], "decoded output differs")
        return obj

    def log(self, kind, **kw):
        e = self.step(kind)
        require(kind=="rank" and set(kw)=={"query","pool","top_k","ranked","elapsed_ms"}
                and all(kw[k]==e[k] for k in kw if k!="elapsed_ms"), "ranking differs")


class Boundary(Exception):
    pass


def one(record, path, pair, engine):
    require(sha(path)==record["sha256"], "log seal")
    log = rows(path)
    cid, m = record["case_id"],record["method"]
    h, u = deepcopy(pair)
    tape = Tape(log, cid)
    failures = take(log,"failure")
    require(log[1]["values"]==h+[u],"inconsistent observations")
    fail = record["error"]
    outcome = "matched_prediction"
    try:
        if m in {"cup_cascade","stategraph"}:
            backend = ObservedRanking(engine,tape) if m=="cup_cascade" else None
            result = peers.run(m,cid,"r1",h,u,tape,embed=backend)
            native = result["native"]
        else:
            result = g60.run(m,cid,"r1",h,u,tape)
            native = {k:result[k] for k in ("historical","trace","versions","sha256")}
    except Boundary as exc:
        require(fail and len(failures)==1 and (str(exc)=="budget" and fail=="budget"
                or str(exc)=="no_decoded_output" and fail in {"transport","api_error","response"}),
                "unexpected transport boundary")
        outcome = "matched_boundary"
    except Exception as exc:
        require(fail and len(failures)==1 and type(exc).__name__==failures[0]["error_type"]
                and str(exc)[:500]==failures[0]["reason"],
                f"failure not reproduced for {cid}/{m}, step {tape.idx}, {str(exc)[:140]}")
        outcome = "matched_native_failure"
    else:
        require(not fail and not failures and result["prediction"]==record["prediction"]
                and canonical(native)==canonical(take(log,"native")[0]["details"]),
                f"prediction or native trace drift {cid}/{m}")
    require(tape.idx==len(tape.events),"unconsumed events")
    ranks = take(log,"rank")
    counts = Counter({outcome:1, "requests":len(take(log,"request")), "ranks":len(ranks),
                      "nonempty_ranks":sum(bool(x["pool"]) for x in ranks),
                      "candidate_items":sum(len(x["pool"]) for x in ranks),
                      "multiple_candidates":sum(len(x["pool"])>1 for x in ranks)})
    return counts, [(x["key"],x["stage"]) for x in tape.events if x["event"]=="request"]


def audit(token):
    if token == "synthetic":
        folder = ENTRY/"smoke-04"
        p = folder/"receipt.json"
        require(sha(p)==read(RUN/"plan.json")["probe_receipts"]["smoke-04"],"smoke drift")
        records, cases = read(p)["results"], {"LOCAL_VOLUME_FIXTURE":peers.demo_inputs()}
    else:
        folder = RUN/"ledgers"
        p = RUN/"seal.json"
        require(sha(p)==token==read(RUN/"accounting.json")["seal"],"verify first")
        records, cases = read(p)["receipts"], tasks()
        require(len(records)==250 and read(p)["stopped"] is None,"incomplete")
    require(retrieval.identity()==read(RUN/"plan.json")["vectors"],"retriever changed")
    engine = retrieval.build()
    totals, counts, graphs = Counter(), {}, {}
    for r in records:
        m, cid = r["method"],r["case_id"]
        counter, seq = one(r, folder/r["path"], cases[cid], engine)
        if m in {"g60","edge_cascade"}:
            graphs[cid,m] = seq
        counts.setdefault(m,Counter()).update(counter)
        totals.update(counter)
    paired = Counter()
    for cid,(h,_) in cases.items():
        a,b = graphs[cid,"g60"],graphs[cid,"edge_cascade"]
        old = [[key for key,stage in seq if stage=="write"] for seq in (a,b)]
        require(old[0]==old[1],"history request mismatch")
        paired.update(dict(same_write_prefix=1, write_requests_each_arm=len(old[0]),
                           reached_last_write=int(len(old[0])==len(h)),
                           same_entire_request_sequence=int(a==b)))
    return dict(seal=sha(p), methods=counts, total=totals, graph_pair=paired,
                inference_requests=0, replaces_scores=False)


if __name__=="__main__":
    print(json.dumps(audit(sys.argv[1]),sort_keys=True,indent=2))

