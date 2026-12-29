"""No-label prediction driver. The scorer is loaded only by the offline score command."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import os
import re
import time

from launch import ENTRY, RUN, HERE, G, OLD, SOURCE, ROOT
import peers
import g60
import fairbench
from fairbench.common import (canonical, digest, strict_loads, implementation_digest, require)
import provider
from transport60 import Ledger, Signal, Stop, SETTINGS, POLICY, encode_request, LIMIT

METHODS = fairbench.METHODS
GRAPH = {"g60","edge_cascade"}
NWORKERS = 12
IDS = [f"SCB_{i:03d}" for i in range(1,51)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as f:
        f.write(canonical(obj)+b"\n")
        f.flush()
        os.fsync(f.fileno())
    return sha(path)


def read(path):
    return strict_loads(path.read_bytes())


def stats(events):
    metric = Counter()
    for e in events:
        event=e["event"]
        if event=="request":
            metric["calls"]+=1
        if event=="dispatch":
            metric["attempts"]+=1
        if event in {"reuse","received"}:
            bill=e["cost"]
            if event=="received":
                metric["billed"]+=1
                metric.update(bill)
                metric["net_nusd"]+=bill["list_nusd"]-1575*bill["cached_tokens"]
            else:
                metric["shared"]+=1
            metric["nominal_nusd"]+=bill["list_nusd"]
            metric["nominal_tokens"]+=bill["input_tokens"]+bill["output_tokens"]
        metric["unknown_nusd"]+=e.get("unconfirmed_nusd",0)
    return dict(metric)


class ObservedRanking:
    def __init__(self,backend,reader):
        self.backend=backend
        self.reader=reader

    def rank(self, *, query_text,candidates,text_getter,top_k):
        pool=list(candidates)
        start=time.monotonic()
        out=self.backend.rank(query_text=query_text,candidates=pool,text_getter=text_getter,top_k=top_k)
        self.reader.log("rank",query=query_text,pool=[text_getter(c) for c in pool],
                        top_k=top_k,elapsed_ms=round(1000*(time.monotonic()-start)),
                        ranked=[[text_getter(c["item"]),c["score"]] for c in out])
        return out


def execute(folder, method, cid, history, update, client, signal, share=None, embed=None):
    name = cid+"-"+method
    path = folder/(name+".jsonl")
    reader=Ledger(path,method,cid,client,signal,share)
    rec=dict(method=method,case_id=cid,run_id="r1",error=None,prediction=None)
    observed = (peers if method in {"stategraph","cup_cascade"} else g60).inspect_inputs(
        method,history,update)
    require(observed==[*history,update],"published material mismatch")
    reader.log("observations",values=observed)
    details=None
    try:
        if method in {"stategraph","cup_cascade"}:
            backend=ObservedRanking(embed,reader) if method=="cup_cascade" else None
            res=peers.run(method,cid,"r1",history,update,reader,embed=backend)
            details=res["native"]
            rec["cutoff"]=details["history_request_count"]
            rec["history_sha256"]=details["history_sha256"]
            rec["retrieval"]=res["retrieval"]
            require(len(res["requests"])==reader.calls,"missing raw peer reply")
        else:
            res=g60.run(method,cid,"r1",history,update,reader)
            require(g60.verify(res),"deterministic replay failed")
            rec["cutoff"]=len(history)
            rec["history_sha256"]=res["history_sha256"]
            details={k:res[k] for k in ("historical","trace","versions","sha256")}
        require(res["observations"]==observed and res["method"]==method,"native mismatch")
        rec["prediction"]=res["prediction"]
        canonical([details,rec])
        reader.log("native",details=details)
    except Exception as exc:
        rec["prediction"]=None
        rec["error"]=reader.fail(exc)
    rec.update(stage=reader.stage,elapsed_ms=round(1000*(time.monotonic()-reader.started)),
               metrics=stats(reader.trace))
    reader.log("finish",record=rec)
    reader.out.close()
    return rec|dict(path=path.name,sha256=sha(path))


def shown(r):
    return {k:r[k] for k in ("case_id","method","error","stage","metrics")}


def probe(tag, choice):
    require(re.fullmatch("smoke-[0-9]{2}",tag) and choice in ("core","cup","all","graph"),"unknown probe")
    path=ENTRY/tag
    path.mkdir(exist_ok=False)
    history,update=peers.demo_inputs()
    methods=[m for m in METHODS if (choice=="all" or (choice=="cup" and m=="cup_cascade") or
        (choice=="core" and m!="cup_cascade") or (choice=="graph" and m in GRAPH|{"full_context"}))]
    backend=None
    if "cup_cascade" in methods:
        import retrieval
        backend=retrieval.build()
    signal=Signal()
    def job(group):
        shared={}
        for m in group:
            rec=execute(path,m,"LOCAL_VOLUME_FIXTURE",history,update,client,signal,
                        shared if m in GRAPH else None, backend if m=="cup_cascade" else None)
            print(json.dumps(shown(rec)),flush=True)
            yield rec
    with provider.session() as client:
        meta=provider.access(client)
        groups=[[m] for m in methods if m not in GRAPH]
        if "g60" in methods:
            groups.append(["g60","edge_cascade"])
        with ThreadPoolExecutor(4) as pool:
            results=[r for series in pool.map(lambda group:list(job(group)),groups) for r in series]
    seal=write(path/"receipt.json",dict(access=meta,results=results,authority="D018",
               mode="synthetic_only",model=SETTINGS,signal=signal.reason))
    print("smoke",tag,seal,flush=True)


def main(mode,args):
    if mode=="probe":
        return probe(*args)
    return campaign(mode,args)


def tasks():
    require(sha(SOURCE)=="c1594318956849f2eeb5bf1d37a6ff2743b77bd9afc625a8304695c337ecb502","source drift")
    rows = [strict_loads(line) for line in SOURCE.read_bytes().splitlines()]
    require([r["case_id"] for r in rows]==IDS,"roster drift")
    roster = {}
    for row in rows:
        require(set(row)=={"case_id","history","new_observation","query"},"unexpected fields")
        cid = row["case_id"]
        h,u = row["history"],row["new_observation"]
        for m in METHODS:
            driver = g60 if m in GRAPH|{"full_context"} else peers
            observed=driver.inspect_inputs(m,deepcopy(h),deepcopy(u))
            require(observed==[*h,u],"material mismatch")
        roster[cid]=(h,u)
    require(sum(len(v[0])+1 for v in roster.values())==256,"observation count")
    return roster


def slots(i):
    # Rotate independent blocks. The graph arms have the same common prefix.
    blocks=[["g60","edge_cascade"],["cup_cascade"],["full_context"],["stategraph"]]
    if i%2:
        blocks[0].reverse()
    return blocks[i%4:]+blocks[:i%4]


def source_hashes():
    files=[HERE/n for n in ("launch.py","runner60.py","transport60.py","wire60.py","judge60.py","verification.py",
            "retrieval/__init__.py","retrieval/requirements.lock","retrieval/model-lock.json")]
    files.extend([OLD/n for n in ("credentials.py","provider.py","wire.py")])
    return {str(p.relative_to(ROOT)):sha(p) for p in files}


def plan():
    import retrieval
    rows=tasks()
    baseline=implementation_digest()
    require(baseline=="d1df5a303112e343917d20db5909eb1311d038266ae6b3398a823daba6c6f40a",
            "G6.0 offline release drift")
    receipt={}
    for path in sorted(ENTRY.glob("smoke-*/receipt.json")):
        receipt[path.parent.name]=sha(path)
    require(receipt.get("smoke-04")=="42269cb0e87e3140996cc42ba015360692a2c045d85927285cce731190872b9f",
            "real five-arm smoke test required")
    from verification import verify_cohort
    final_probe=ENTRY/"smoke-04"
    results=read(final_probe/"receipt.json")["results"]
    audit=verify_cohort(final_probe,results,{"LOCAL_VOLUME_FIXTURE":peers.demo_inputs()})
    require(audit["total"]["predictions"]==5 and audit["methods"]["cup_cascade"]["rankings_with_candidates"],
            "unverified release")
    for m in METHODS:
        require(audit["methods"][m]["attempted"]==1,"probe roster")
    identity=retrieval.identity()
    require(identity["offline"] and identity["dimensions"]==384,"vector requirement")
    registered=dict(id="G60-SCB-FIVE-001",authority="D018",scope="one update only, no query",
                    formal_sample="prior development exposure, all 50 v5 cases",runs=["r1"],
                    source=sha(SOURCE),implementation=baseline,adapter_sources=source_hashes(),
                    methods=list(METHODS),peer_implementation="local_reconstructions_only",
                    model=SETTINGS,vectors=identity,probe_receipts=receipt,
                    final_probe=audit,
                    release={k:dict(sha256=digest([*h,u]),history=len(h),blocks=slots(j))
                             for j,(k,(h,u)) in enumerate(rows.items())},
                    max_outstanding=NWORKERS,total_budget_nusd=LIMIT*len(rows)*len(METHODS),
                    metric="stratified Impact-F1 D1,D2,D3+ weighted 15/15/10, over/99, under/52",
                    primary="g60 vs cup_cascade, then stategraph, strict old-source bijection",
                    diagnostics="pairwise common coverage and bounds only when any failure",
                    errors="keep failed and original share. No semantic retries or label imputation.")
    return rows,registered


def submit(client,backend,folder,inputs,signal,group,cid):
    shared={} if len(group)>1 else None
    finished=[]
    for m in group:
        if signal.stopped.is_set():
            break
        history,update=deepcopy(inputs)
        record=execute(folder,m,cid,history,update,client,signal,
                       shared,backend if m=="cup_cascade" else None)
        finished.append(record)
        print(json.dumps(shown(record)),flush=True)
    return finished


def launch(plan_hash):
    import retrieval
    inputs,reg=plan()
    require(digest(reg)==plan_hash and reg==read(RUN/"plan.json"),"plan changed")
    folder=RUN/"ledgers"
    require(not folder.exists() and not (RUN/"seal.json").exists(),"no duplicate batches")
    backend=retrieval.build()
    require(retrieval.identity()==reg["vectors"],"retriever drift")
    signal=Signal()
    with provider.session() as client:
        confirmed=provider.access(client)
        folder.mkdir(mode=0o700)
        pending=[]
        rows=[]
        with ThreadPoolExecutor(NWORKERS) as pool:
            for key,source in inputs.items():
                for group in reg["release"][key]["blocks"]:
                    pending.append(pool.submit(submit,client,backend,folder,source,signal,group,key))
            for future in as_completed(pending):
                rows+=future.result()
    rows.sort(key=lambda r:(r["case_id"],r["method"]))
    require(reg==plan()[1],"post-run drift")
    ledger=dict(receipts=rows,plan=plan_hash,metadata=confirmed,stopped=signal.reason)
    destination=RUN/("partial.json" if len(rows)!=250 or signal.reason else "seal.json")
    fingerprint=write(destination,ledger)
    print(json.dumps(dict(records=len(rows),receipt=fingerprint,manifest=destination.name,
                          stopped=signal.reason)),flush=True)


def campaign(mode,args):
    if mode=="plan":
        _,data=plan()
        require(not (RUN/"ledgers").exists(),"already started")
        write(RUN/"plan.json",data)
        print(json.dumps(dict(plan=digest(data),cases=len(data["release"]),methods=data["methods"],
                              budget_USD=data["total_budget_nusd"]/1e9)))
    elif mode=="live":
        return launch(*args)
    elif mode in ("verify","score"):
        from verification import report
        report(mode,*args)

