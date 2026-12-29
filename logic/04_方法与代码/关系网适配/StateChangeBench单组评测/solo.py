"""G5.5 only, one preregistered pass through SCB v5. No gold reader here."""
import sys
from pathlib import Path
import json, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from tempfile import TemporaryDirectory
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/"StateChangeBench正式评测"))
import scb
ROOT=scb.LAB/"G55-SCB-SOLO-001"
BATCH=ROOT/"原始记录"/"G55-only"
MODE=sys.argv[1] if len(sys.argv)>1 else "plan"
if MODE not in {"plan","live","test"}:raise SystemExit("plan | test | live DIGEST")
scb.setup({"live":"run","plan":"plan","test":"tests"}[MODE],BATCH)
import evaluation as ev
from sg.inputs import IDS,digest,encode,demand,stream
import provider,formal_host
ARM="G5.5"
RUN="G55-SCB-SOLO-001-R01"
NUSD=500_000_000
MAX_REQUESTS=64
CONCURRENCY=6
# Serialize all local G operations, overlap only independent I/O.
graph_lock=threading.RLock()
halt=threading.Event()

def plan():
    versions=ev.versions()
    cases=ev.registered()
    roster={c["case_id"]:dict(case_sha256=digest(encode(c)),event_sha256=[digest(encode(x)) for x in stream(c)],
                query_sha256=digest(encode(c["query"]))) for c in cases}
    return cases,dict(method=ARM,run_id=RUN,scope="single_method_status_only",authority="D013",
        host=versions[ARM],launcher=digest(Path(__file__).read_bytes()),registry=formal_host.REGISTRY_SHA256,
        input_sha256=formal_host.SOURCE_SHA256,model=provider.SETTINGS,observations=roster,
        resources=dict(per_case_limit_nusd=NUSD,per_case_request_limit=MAX_REQUESTS,concurrency=CONCURRENCY,
                       total_limit_nusd=NUSD*len(cases),generation_repairs=0,semantic_retries=0),
        protocol="One pass. Retain all failures. No extrapolation or full score if any row is missing or ambiguous. "
                 "Publish coverage, conservative full-data bounds and aligned-only diagnostics. "
                 "Score only after all 50 attempts are sealed. External paper numbers are unpaired context.")

def reason(exc):
    codes={"No remaining request budget":"budget","Rejected response, no repair":"response",
           "Rate limit attempts exhausted":"rate_limit","Unconfirmed transport, stop without replay":"transport",
           "No confirmed token counts":"unknown_cost","ambiguous evidence alignment":"multi_anchor",
           "Wrong or ambiguous outcome anchor":"outcome_anchor","Incomplete final report":"missing_report",
           "Invalid final statement":"report_format","Host rejected review exchange":"review",
           "No current observation anchor":"bad_origin","the author did not receive the claimed evidence interval":"unread",
           "Invalid or out-of-scope reader message":"wire","contradictory status":"state_contradiction"}
    return codes.get(str(exc),type(exc).__name__)

def process_case(client,case,folder,*,fixture=False):
    cid=case["case_id"]
    path=folder/(cid+".jsonl")
    began=time.monotonic_ns()
    records=[]
    with path.open("xb") as output:
        def emit(e):
            output.write(encode(e)+b"\n")
            output.flush()
            records.append(e)
        reader=provider.Reader(client,ARM,limit_nusd=NUSD,limit_calls=MAX_REQUESTS,emit=emit)
        current={}
        def isolated(packet,key):
            current.update(stage=packet["step"],role=packet["role"])
            graph_lock.release()
            try:return reader(packet,key)
            finally:graph_lock.acquire()
        rec=dict(case_id=cid,run_id=RUN,method=ARM,fixture=fixture)
        emit(rec|{"event":"start","case_sha256":digest(encode(case))})
        try:
            with graph_lock:
                out=formal_host.native(case,RUN,isolated,fixture=fixture)
                proto=ev.paired.make_protocol([case],[RUN],model=provider.SETTINGS,
                      resources={"limit":NUSD,"calls":MAX_REQUESTS})
                pred=ev.check_output(case,RUN,ARM,out,fixture,proto,reader.pairs)
            emit(dict(event="native",output=out))
            rec.update(status="prediction",prediction_sha256=digest(encode(pred)))
        except Exception as exc:
            code=reason(exc)
            # Do not send provider diagnostics or failed drafts back to the model.
            trace=[]
            import traceback
            for x in traceback.extract_tb(exc.__traceback__):
                trace.append([Path(x.filename).name,x.lineno,x.name])
            rec.update(status="failed",failure=code,where=current)
            emit(dict(event="failure",category=code,where=current,trace=trace,
                      local_error=str(exc)[:240] if type(exc) in (ValueError,provider.ProtocolFailure) else None))
            if code in {"transport","rate_limit","unknown_cost"} or isinstance(exc,provider.ProtocolFailure) and code not in {"budget","response"}:
                halt.set()
            if any(e.get("returned") and e["returned"]!=dict(snapshot=provider.MODEL,reasoning_effort="none",
                        service_tier="default",store=False) for e in records):halt.set()
        transport=[e for e in records if e["event"]=="transport"]
        rec.update(logical=reader.calls,attempts=reader.attempts,wall_ns=time.monotonic_ns()-began,
                   **{field:sum(t.get(field,0) for t in transport) for field in
                   ("input_tokens","output_tokens","cached_tokens","reasoning_tokens","list_nusd","unconfirmed_nusd")})
        emit(dict(event="summary",result=rec))
    return rec|dict(ledger_sha256=digest(path.read_bytes()))

def run(cases,manifest,expect):
    demand(expect==digest(encode(manifest)) and len(cases)==50 and manifest["method"]==ARM,
           "Unexpected plan")
    demand(BATCH.resolve()==BATCH and not BATCH.exists(),"Refusing previous batch")
    BATCH.mkdir(mode=0o700)
    ev.write(BATCH/"plan.json",manifest)
    finished={}
    def worker(client,case):
        if halt.is_set():return None
        return process_case(client,case,BATCH)
    with provider.session() as client:
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
            futures=[pool.submit(worker,client,c) for c in cases]
            for f in as_completed(futures):
                r=f.result()
                if r is None:continue
                finished[r["case_id"]]=r
                print(json.dumps({k:r[k] for k in ("case_id","status","failure","where","attempts","list_nusd") if k in r}),flush=True)
    demand(manifest==plan()[1],"Changed release")
    seal=dict(plan_sha256=expect,method=ARM,run_id=RUN,completed=len(finished),
              rows=[finished[k] for k in IDS if k in finished],unattempted=[k for k in IDS if k not in finished])
    token=ev.write(BATCH/"seal.json",seal)
    print(json.dumps(dict(seal_sha256=token,cases=len(finished),halted=halt.is_set(),
          predictions=sum(z["status"]=="prediction" for z in finished.values()),
          list_nusd=sum(z["list_nusd"] for z in finished.values()))),flush=True)

def test():
    import fixture,httpx
    case=fixture.example().synthetic()
    def mock(req):
        data=json.loads(req.content)
        pkt=json.loads(data["input"][1]["content"])
        rep=fixture.read_fixture(pkt,digest(encode(pkt)))
        rep.pop("request_sha256")
        return httpx.Response(200,json=dict(object="response",model=provider.MODEL,service_tier="default",
                reasoning={"effort":"none"},store=False,status="completed",
                usage=dict(input_tokens=20,output_tokens=20,total_tokens=40),
                output=[dict(type="message",role="assistant",status="completed",
                             content=[dict(type="output_text",text=json.dumps(rep))])]))
    with provider.session(mock=mock) as client,TemporaryDirectory() as tmp:
        def one(i):
            p=Path(tmp)/str(i)
            p.mkdir()
            z=process_case(client,case,p,fixture=True)
            demand(z["status"]=="prediction" and z["attempts"]==12,str(z))
            return z["prediction_sha256"]
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
            pins=list(pool.map(one,range(CONCURRENCY)))
        demand(len(set(pins))==1,"Non-identical concurrency results")
    print(json.dumps(dict(verified=ARM,concurrent_fixture=CONCURRENCY,real_calls=0)))

if __name__=="__main__":
    if MODE=="test":test()
    elif MODE=="plan":
        cases,manifest=plan()
        print(json.dumps(dict(method=ARM,cases=len(cases),model=provider.MODEL,resources=manifest["resources"],
                              sha256=digest(encode(manifest))),sort_keys=True))
    else:
        try:run(*plan(),sys.argv[2])
        except Exception as exc:
            raise SystemExit("Stopped: "+type(exc).__name__) from None
