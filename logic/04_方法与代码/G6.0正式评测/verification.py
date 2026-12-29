"""Offline preconditions for scoring. No credential or provider call."""
from collections import Counter
from pathlib import Path
import json

from runner60 import (ROOT, RUN, ENTRY, METHODS, GRAPH, IDS, SETTINGS, POLICY, LIMIT,
                      plan, stats, read, write, digest, strict_loads, require,
                      sha, encode_request, canonical)


def rows(path):
    return [strict_loads(x) for x in path.read_bytes().splitlines()]


def check_one(raw, record, source):
    require(raw[0]["event"]=="start" and raw[1]["event"]=="observations","missing start")
    require(raw[1]["values"]==source and raw[-1]["event"]=="finish","changed inputs or missing footer")
    for field in ("method","case_id","run_id"):
        require(raw[0][field]==record[field],"wrong assignment")
    require([e["seq"] for e in raw]==list(range(len(raw))),"ledger out of order")
    require(raw[-1]["record"]=={k:v for k,v in record.items() if k not in {"path","sha256"}},
            "record not bound")
    require(record["metrics"]==stats(raw),"counter drift")
    require(record["metrics"].get("nominal_nusd",0)+record["metrics"]["unknown_nusd"]<=LIMIT
            and record["metrics"].get("nominal_tokens",0)<=SETTINGS["token_ceiling"] and
            record["metrics"].get("calls",0)<=SETTINGS["max_calls"],"resource excess")
    reqs=[x for x in raw if x["event"]=="request"]
    require([x["call"] for x in reqs]==list(range(1,len(reqs)+1)),"request order")
    method=record["method"]
    direct={}
    shared=[]
    updates=[]
    result=[]
    failures=[]
    for req in reqs:
        i=req["call"]
        body,decode=encode_request(req["raw"])
        require(body==req["body"] and digest([record["case_id"],req["raw"],body])==req["key"],
                "changed request")
        events=[e for e in raw if e.get("call")==i]
        sent=[e for e in events if e["event"]=="dispatch"]
        require([e["attempt"] for e in sent]==list(range(1,len(sent)+1)) and
                len(sent)<=SETTINGS["attempts"],"attempts")
        replies=[e for e in events if e["event"] in {"received","reuse"}]
        require(len(replies)<=1,"response duplication")
        if replies:
            r=replies[0]
            require(r["key"]==req["key"],"shifted reply")
            cost=r["cost"]
            require(cost["list_nusd"]==cost["input_tokens"]*1750+cost["output_tokens"]*14000
                    and cost["reasoning_tokens"]==0 and 0<=cost["cached_tokens"]<=cost["input_tokens"]
                    and cost["output_tokens"]<=SETTINGS["max_output_tokens"],"returned usage")
            if r["event"]=="received":
                require(sent and r["policy"]==POLICY,"unexpected service")
                if r["status"]=="completed" and len(r["output"])==1 and r["output"][0].get("content"):
                    text=r["output"][0]["content"][0].get("text")
                else:
                    text=None
                direct[(record["path"],i)]=(req["key"],text,cost)
            else:
                require(method in GRAPH and r["origin"]=="matched" and not sent,"invalid sharing")
                text=r["text"]
                shared.append((tuple(r["ref"]),(req["key"],text,cost)))
            decoded=[e for e in events if e["event"]=="decoded"]
            if decoded:
                require(len(decoded)==1 and decode(text)==decoded[0]["output"],"answer decoding drift")
                result.append(decoded[0]["output"])
        if req["stage"] in ("forward","reverse","whole","whole_review","whole_resolve"):
            updates.append(i)
    bad=[e for e in raw if e["event"]=="failure"]
    if record["error"]:
        require(len(bad)==1 and record["prediction"] is None and bad[0]["code"]==record["error"],
                "failure not retained")
    else:
        require(len(result)==len(reqs) and not bad and record["prediction"] is not None,
                "successful status unsupported")
        cutoff=record["cutoff"]
        require(0<cutoff<len(reqs),"historical cutoff")
        if method in GRAPH | {"full_context"}:
            require(updates and updates[0]==cutoff+1 and cutoff==len(source)-1,"write boundary")
            require(all(x["raw"]["input"]["incoming"]==source[j] and
                        x["raw"]["input"]["history"]==source[:j] for j,x in enumerate(reqs[:cutoff])),
                    "history prefix drift")
        else:
            require(method in {"stategraph","cup_cascade"} and
                    record["retrieval"]==("ObservedRanking" if method=="cup_cascade" else "native_v3"),
                    "retrieval drift")
        text=source[-1]["text"].encode()
        # Check only when the update is not itself a historical substring.
        if text not in canonical(source[:-1]):
            require(all(text not in canonical(e["raw"]["input"]) for e in reqs[:cutoff]),
                    "future observation disclosed")
        require(source[-1]["text"] in reqs[cutoff]["body"]["input"][1]["content"] or
                source[-1]["text"] in json.dumps(reqs[cutoff]["raw"]["input"],ensure_ascii=False)
                or contains(reqs[cutoff]["raw"]["input"],source[-1]["text"]), "missing update")
    return direct,shared


def contains(x,v):
    if isinstance(x,dict):
        return any(contains(y,v) for y in x.values())
    if isinstance(x,list):
        return any(contains(y,v) for y in x)
    return isinstance(x,str) and v in x


def verify_cohort(folder, records, inputs):
    actual, reuse = {}, []
    summaries = {m:Counter() for m in METHODS}
    grouped={}
    for r in records:
        method,cid=r["method"],r["case_id"]
        require(r["path"]==cid+"-"+method+".jsonl" and r["run_id"]=="r1","ledger mismatch")
        path=folder/r["path"]
        require(sha(path)==r["sha256"],"log tampered")
        log=rows(path)
        history,update=inputs[cid]
        paid,copies=check_one(log,r,[*history,update])
        actual.update(paid)
        reuse.extend(copies)
        counts=summaries[method]
        counts.update(r["metrics"])
        counts["attempted"]+=1
        counts["predictions"]+=int(r["prediction"] is not None)
        counts["rankings_with_candidates"]+=sum(1 for e in log if e["event"]=="rank" and e["ranked"])
        counts["elapsed_ms"]+=r["elapsed_ms"]
        if method in GRAPH and r["prediction"] is not None:
            require(grouped.setdefault(cid,r["history_sha256"])==r["history_sha256"],"unpaired history")
    require(all(actual.get(ref)==item for ref,item in reuse),"unverified shared response")
    total=Counter()
    for c in summaries.values():
        total.update(c)
    return dict(methods=summaries,total=dict(total),same_history_when_both_completed=True)


def report(mode,token):
    p=RUN/"seal.json"
    require(sha(p)==token,"unrecognized final receipt")
    sealed=read(p)
    inputs,settings=plan()
    require(sealed["plan"]==digest(settings) and settings==read(RUN/"plan.json") and
            sealed["stopped"] is None,"unbound or incomplete release")
    records=sealed["receipts"]
    require(len(records)==250 and {(r["case_id"],r["method"]) for r in records}==
            {(cid,m) for cid in IDS for m in METHODS},"missing cases")
    stats=verify_cohort(RUN/"ledgers",records,inputs)
    audited=dict(seal=token,plan=sealed["plan"],**stats)
    if mode=="verify":
        print(write(RUN/"accounting.json",audited),audited["total"])
        return
    require(read(RUN/"accounting.json")==audited,"missing independent accounting")
    from judge60 import judge
    summary=judge(records)
    require("coverage" in summary,"invalid roster")
    print(write(RUN/"assessment.json",summary|{"seal":token}),summary["eligible"])

