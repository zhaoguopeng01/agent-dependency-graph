"""Source-only runner and two-stage paired verification for SCB RQ3."""
import csv
import json
from pathlib import Path
from time import monotonic_ns
from common import ROOT, G, HERE as PRIOR, SG, demand, encode, digest, project_sg
from sg.inputs import SOURCE, as_lines, IDS, stream
import formal_host as host
import g_adapter as ga
import paired
import provider
import sg_adapter

HOME=Path(__file__).resolve().parent
SOURCE_LOCK="b9bc16b9e30cbc54304ba353c7a7832b9e0486e9367a4b9fb218abd004e915f5"
METHODS=paired.METHODS
SCOPE="SCB-v5-RQ3-independent"
ARTIFACTS=ROOT/"05_实验记录"

def pinned(path,expected):
    data=path.read_bytes()
    demand(path.resolve()==path and digest(data)==expected,"Changed source: "+path.name)
    return data

def versions():
    d=json.loads(pinned(HOME/"dependencies.json",SOURCE_LOCK))
    old=ARTIFACTS/"G55-SCB-ENV-001/原始记录/summary.json"
    prior=json.loads(pinned(old,d["prior"]))["files_sha256"]
    summary=ARTIFACTS/"SG-ENV-001/原始记录/integrity.json"
    sg_files=json.loads(pinned(summary,d["sg_local"]))["local_sha256"]
    for base,pins in [(PRIOR,prior),(SG,sg_files),(SG/"paper_snapshot/stategraph/state",d["v3"])]:
        for f,h in pins.items():pinned(base/f,h)
    table=pinned(ROOT/"01_关系网复用/迁移清单.csv",d["registry"]).decode("utf-8-sig")
    entries=list(csv.DictReader(table.splitlines()))
    demand(len(entries)==163,"Incorrect frozen snapshot")
    for row in entries:pinned(ROOT/row["目标相对路径"],row["副本SHA256"])
    host._registry()
    host._release()
    code={p.name:digest(p.read_bytes()) for p in sorted(HOME.glob("*.py")) if not p.name.startswith("test_")}
    return {method:digest(encode([method,code,SOURCE_LOCK,host.REGISTRY_SHA256])) for method in METHODS}

def registered():
    raw=pinned(SOURCE,host.SOURCE_SHA256)
    cases=[json.loads(row) for row in raw.splitlines()]
    demand([r["case_id"] for r in cases]==IDS and as_lines(cases)==raw,"Wrong roster")
    for case in cases:host._selection(case,"preflight",False)
    return cases

def preflight():
    from sg.replay import _extract
    stamps=versions()
    cases=registered()
    report=host.preflight(cases)
    class Boundary(Exception):pass
    first=total=0
    for case,item in zip(cases,report["per_case"],strict=True):
        requests=[]
        for event in stream(case):
            gen=_extract(event)
            try:
                packet=next(gen)
                body=provider.payload("StateGraph",packet,packet["request_sha256"])
                requests.append(json.loads(body["input"][1]["content"]))
            finally:gen.close()
        demand(digest(as_lines(requests))==item["stream_sha256"],"Mismatched external inputs")
        total+=len(requests)
        def stop(packet,key):
            demand(packet["case_id"]==case["case_id"] and packet["step"]==1 and
                   packet["role"]=="author" and not packet["turns"],"Wrong G reader boundary")
            item["first_request_sha256"]=digest(encode(provider.payload("G5.5",packet,key)))
            raise Boundary
        try:host.native(case,"preflight",stop)
        except Boundary:first+=1
        else:raise ValueError("Reached unexpectedly past first reader")
    demand(first==50 and total==256 and report["restored"]==206 and stamps==versions(),"Incomplete verification")
    return report|dict(implementations=stamps,sg_extraction_envelopes=total,
                    g_formal_stops_before_first_response=first,network_requests=0,verified_G_copies=163)

def known_bounds(cases):
    # Each history author must both read the new source and return its use.
    # For SG, all extractions and a revision are required. Dynamic calls add cost.
    from sg.replay import _extract
    minimum=max(max(2*len(c["history"])+1,len(c["history"])+2) for c in cases)
    reservations=[]
    class Stop(Exception):pass
    def first(packet,key):
        reservations.append(provider.reserve_nusd(provider.payload("G5.5",packet,key)))
        raise Stop
    for c in cases:
        try:host.native(c,"plan-check",first)
        except Stop:pass
        else:raise ValueError("No G reader")
        for e in stream(c):
            gen=_extract(e)
            try:
                packet=next(gen)
                reservations.append(provider.reserve_nusd(provider.payload("StateGraph",packet,packet["request_sha256"])))
            finally:gen.close()
    return minimum,max(reservations)

def plan(cases,runs,per_arm_cents,calls,*,fixture=False):
    demand(all(type(x) is int and x>0 for x in (runs,per_arm_cents,calls)),"Explicit positive limits required")
    demand(host.FIXTURE==cases[0]["case_id"] and len(cases)==1 if fixture else
           [c["case_id"] for c in cases]==IDS,"Incomplete scope")
    for c in cases:host._selection(c,"plan",fixture)
    if not fixture:
        required,largest=known_bounds(cases)
        demand(calls>=required and per_arm_cents*10**7>=largest,"Known request exceeds budget")
    policy=dict(per_method_case_run_nusd=per_arm_cents*10**7,logical_calls_per_method_case_run=calls,
                total_limit_cents=per_arm_cents*len(cases)*runs*2,ordering="alternate_by_case_and_run",
                failure="retain_and_stop_both",cutoff="after_update_before_query",synthetic=fixture)
    protocol=paired.make_protocol(cases,["round-%03d"%(r+1) for r in range(runs)],
              model=provider.SETTINGS|{"transport":"mock" if fixture else "OpenAI"},
              resources=policy,source_sha256=None if fixture else host.SOURCE_SHA256)
    return dict(scope=SCOPE,protocol=protocol,implementations=versions(),registry_sha256=host.REGISTRY_SHA256)

def write(path,value):
    blob=encode(value)+b"\n"
    with path.open("xb") as f:f.write(blob)
    return digest(blob)

def order(i,r):
    return METHODS if (i+r)%2==0 else METHODS[::-1]

def check_output(case,run,method,out,synthetic,protocol,pairs):
    row=out["prediction"]
    src=protocol["observations"][case["case_id"]]
    paired._require_prediction(row,protocol,False)
    demand(out["method"]==method and out["case_id"]==case["case_id"]==row["case_id"] and
           run==row["run_id"] and out["event_sha256"]==src["event_sha256"] and
           out["query_sha256"]==src["query_sha256"] and out["external_actions"]==0 and
           [(e["request"],e["reply"]) for e in out["transcript_hashes"]]==pairs and pairs,
           "Unbound native record")
    if method=="G5.5":
        expected=host._selection(case,run,synthetic)
        demand(all(out[k]==v for k,v in expected.items()),"Wrong G admission")
        demand([s["source_hash"] for s in out["stages"]]==src["event_sha256"],"Changed readback")
        anchors={}
        for f,s in zip(host.g_stages(case),out["stages"],strict=True):
            trace=s["trace"]
            demand(s["stage"]==f["t"]==trace["t"] and trace["mode"]==host.MODE and
                   trace["project"]==host.PROJECT and not trace["comparative"] and
                   trace["authorizations"]==0,"Wrong G session")
            if not f["update"]:ga.capture_history(f,"work/claims-%04d.md"%f["t"],s,anchors)
        original=ga.project_g(case,run,out["stages"][-1],anchors)
    else:
        demand(all(r["stage"] in {"extract","revise","support","candidates","verify","influence","type"}
                   for r in out["transcript_hashes"]),"Query-stage request")
        original=project_sg(case,run,out["native"])
    demand(row==original,"Prediction changed after readout")
    return row

def execute(folder,cases,job,*,mock=None):
    """All methods get the same HTTP policy, no conversation reuse, one sealed result per arm."""
    synthetic=mock is not None
    prot=job["protocol"]
    res=prot["resources"]
    limit=res["per_method_case_run_nusd"]
    calls=res["logical_calls_per_method_case_run"]
    demand(job==plan(cases,len(prot["run_ids"]),limit//10**7,calls,fixture=synthetic),
           "Unregistered plan or mixed transport")
    folder=Path(folder)
    folder.mkdir(mode=0o700,exist_ok=False)
    plan_pin=write(folder/"plan.json",job)
    predictions={m:[] for m in METHODS}
    meter=[]
    hashes={}
    cursor={}
    try:
        with provider.session(mock=mock) as client:
            if not synthetic:provider.access(client)
            for r,run in enumerate(prot["run_ids"]):
                for i,c in enumerate(cases):
                    for method in order(i,r):
                        cursor=dict(method=method,case_id=c["case_id"],run_id=run)
                        tag="%03d-%03d-%s"%(r+1,i+1,method)
                        path=folder/(tag+".jsonl")
                        with path.open("xb") as log:
                            def emit(event):
                                log.write(encode(event)+b"\n")
                                log.flush()
                            reader=provider.Reader(client,method,limit_nusd=limit,limit_calls=calls,emit=emit)
                            start=monotonic_ns()
                            out=(host.native(c,run,reader,fixture=synthetic) if method=="G5.5"
                                 else sg_adapter.native(c,run,reader))
                            elapsed=monotonic_ns()-start
                            row=check_output(c,run,method,out,synthetic,prot,reader.pairs)
                            emit(dict(event="native",output=out))
                        hashes[path.name]=digest(path.read_bytes())
                        predictions[method].append(row)
                        meter.append(cursor|dict(calls=reader.calls,attempts=reader.attempts,
                                                list_nusd=reader.charged,wall_ns=elapsed))
        demand(job["implementations"]==versions(),"Changed implementation")
        receipts=paired.seal_pair(folder/"paired",prot,job["implementations"],predictions)
        paired.verify_pair(folder/"paired",prot,job["implementations"],receipts)
        seal=dict(scope=SCOPE,plan_file=plan_pin,approved_plan_sha256=digest(encode(job)),ledger_sha256=hashes,receipts=receipts,
                  accounting=meter,synthetic=synthetic)
        return write(folder/"seal.json",seal)
    except Exception as exc:
        write(folder/"failure.json",dict(stopped_at=cursor,completed=meter,
                    error_type=type(exc).__name__,scores=None,remaining="not_run"))
        raise

def verify(folder,pin,*,synthetic):
    folder=Path(folder)
    seal=json.loads(pinned(folder/"seal.json",pin))
    job=json.loads(pinned(folder/"plan.json",seal["plan_file"]))
    p=job["protocol"]
    demand(digest(encode(job))==seal["approved_plan_sha256"],"Plan digest mismatch")
    demand(not (folder/"failure.json").exists() and seal["scope"]==job["scope"]==SCOPE and
           seal["synthetic"] is synthetic and p["resources"]["synthetic"] is synthetic
           and p["model"]==provider.SETTINGS|{"transport":"mock" if synthetic else "OpenAI"}
           and job["implementations"]==versions() and job["registry_sha256"]==host.REGISTRY_SHA256,
           "Wrong receipt scope")
    expected={"%03d-%03d-%s"%(r+1,i+1,m) for r,_ in enumerate(p["run_ids"])
              for i,_ in enumerate(p["case_ids"]) for m in METHODS}
    demand(set(seal["ledger_sha256"])=={k+".jsonl" for k in expected}
           and len(seal["accounting"])==len(expected),"Incomplete ledger")
    sealed=paired.verify_pair(folder/"paired",p,job["implementations"],seal["receipts"])
    lookup={(m,x["case_id"],x["run_id"]):x for m in METHODS for x in sealed[m]}
    sequence=[(r,i,m,case,run) for r,run in enumerate(p["run_ids"])
              for i,case in enumerate(p["case_ids"]) for m in order(i,r)]
    for stat,(r,i,m,case,run) in zip(seal["accounting"],sequence,strict=True):
        demand((stat["method"],stat["case_id"],stat["run_id"])==(m,case,run),"Wrong accounting order")
        f="%03d-%03d-%s.jsonl"%(r+1,i+1,m)
        events=[json.loads(s) for s in pinned(folder/f,seal["ledger_sha256"][f]).splitlines()]
        demand(events[-1]["event"]=="native","Missing native record")
        out=events[-1]["output"]
        row=out["prediction"]
        demand(out["method"]==m and set(row)==paired._FIELDS and
               all(lookup[m,case,run][k]==v for k,v in row.items()),"Mismatched prediction ledger")
        requests=[x for x in events if x["event"]=="request"]
        replies=[x for x in events if x["event"]=="output"]
        costs=[x for x in events if x["event"]=="transport"]
        observed=[x for x in costs if x["outcome"]=="received"]
        demand(len(requests)==len(replies)==len(observed)==len(out["transcript_hashes"])==stat["calls"]
               and len(costs)==stat["attempts"] and stat["calls"]<=p["resources"]["logical_calls_per_method_case_run"]
               and sum(x["list_nusd"] for x in observed)==stat["list_nusd"]<=p["resources"]["per_method_case_run_nusd"],
               "Mismatched accounting")
        for index,(req,rep,bill,record) in enumerate(zip(requests,replies,observed,out["transcript_hashes"],strict=True),1):
            body=req["body"]
            demand(req["logical"]==rep["logical"]==bill["logical"]==index and
                   req["request"]==record["request"]==rep["request"]==bill["request"] and
                   digest(encode(body))==req["wire_sha256"] and
                   provider.policy_returned(body)==bill["returned"]==
                     dict(snapshot=provider.MODEL,reasoning_effort="none",store=False,service_tier="default")
                   and body["max_output_tokens"]==provider.CAP and bill["reasoning_tokens"]==0 and
                   bill["list_nusd"]==bill["input_tokens"]*provider.INPUT_NUSD+bill["output_tokens"]*provider.OUTPUT_NUSD,
                   "Wrong model policy or charges")
            value=json.loads(rep["content"])
            reply={"request_sha256":req["request"]}
            if m=="G5.5":reply.update(value)
            else:reply["response"]=value
            demand(digest(encode(reply))==record["reply"],"Unbound reader response")
    return job,seal

def score(folder,pin):
    """CLI isolates this offline phase. No reference access before verifying both arms."""
    job,seal=verify(folder,pin,synthetic=False)
    demand(job["protocol"]["case_ids"]==IDS and
           job["protocol"]["source_sha256"]==host.SOURCE_SHA256,"Wrong benchmark")
    return paired.evaluate_pair(Path(folder)/"paired",job["protocol"],job["implementations"],seal["receipts"])

