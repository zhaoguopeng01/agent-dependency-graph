"""Separate protocol diagnostic: replay first responses byte-for-byte, no model repair.
Only send never-before-issued requests, and only after reaching the end of the original tape.
"""
import sys,json,time,threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/"StateChangeBench正式评测"))
import scb
ROOT=scb.LAB/"G55-SCB-SOLO-001/原始记录"
FIRST=ROOT/"G55-only"
NEXT=ROOT/"native-continuation"
COMMAND=sys.argv[1] if len(sys.argv)>1 else "audit"
if COMMAND not in ("audit","continue","recheck"):raise SystemExit("Unknown action")
scb.setup("run" if COMMAND=="continue" else "preflight",ROOT)
sys.path.insert(0,str(BASE))
import formal_host,retained_host,wire,provider
from sg.inputs import demand,encode,digest,IDS
import evaluation as ev
from collections import Counter

LOCK=threading.RLock()
STOP=threading.Event()
ARM="G5.5"
RUN="G55-SCB-SOLO-001-R01"
POLICY=dict(snapshot=provider.MODEL,reasoning_effort="none",service_tier="default",store=False)
class NeedsMore(Exception):pass

def parse(packet,key,text,exceptions):
    try:return wire.read_response(ARM,packet,key,text)
    except ValueError:
        if packet["role"]!="basis":raise
    wire._bound(ARM,packet,key)
    data=json.loads(text,object_pairs_hook=wire._unique)
    encode(data)
    demand(set(data)=={"result"} and type(data["result"]) is dict,"Unexpected basis syntax")
    items=data["result"]
    ids={i["id"] for i in packet["start"]["items"]}
    demand(set(items)==ids,"Incomplete basis opinions")
    blanks=[]
    for item_id,r in items.items():
        if type(r) is dict and set(r)=={"mode","cite","reason"} and r["mode"]=="stable" and r["reason"]=="":
            demand(type(r["cite"]) is list and all(isinstance(x,str) and x in packet["start"]["sources"]
                   for x in r["cite"]),"Unknown cited ID")
            blanks.append(item_id)
        else:
            sub=packet["start"]|{"items":[x for x in packet["start"]["items"] if x["id"]==item_id]}
            wire._result({item_id:r},sub)
    demand(blanks,"No accepted stable-field variation")
    exceptions.append(dict(request=key,stable_with_empty_optional_reason=sorted(blanks)))
    # The model's entire object, including its original cites and blank reason, goes to the host.
    return dict(request_sha256=key,**data)

def transport_check(events):
    req=[e for e in events if e["event"]=="request"]
    reps=[e for e in events if e["event"]=="output"]
    bills=[e for e in events if e["event"]=="transport"]
    ok=[e for e in bills if e["outcome"]=="received"]
    # The original reader may stop at the last billed response before any
    # readable text exists. Keep this as a hard failure. Never try that call again.
    if (len(req)==len(ok)==len(reps)+1 and events[-2]["event"]=="failure" and
            events[-2]["category"]=="response" and events[-3]["event"]=="transport"):
        reps.append(dict(request=ok[-1]["request"],logical=ok[-1]["logical"],content=None))
    demand(len(req)==len(reps)==len(ok) and all(e["outcome"] in ("rate_limited","received") for e in bills),
           "Unconfirmed exchange")
    for q,r,b in zip(req,reps,ok,strict=True):
        demand(b["request"]==r["request"]==q["request"] and q["logical"]==r["logical"]==b["logical"]
               and q["wire_sha256"]==digest(encode(q["body"])) and provider.policy_returned(q["body"])==POLICY
               and q["body"]["max_output_tokens"]==provider.CAP and b["returned"]==POLICY
               and b["reasoning_tokens"]==0 and b["list_nusd"]==b["input_tokens"]*provider.INPUT_NUSD+
               b["output_tokens"]*provider.OUTPUT_NUSD,"Model or budget drift")
    return list(zip(req,reps)),bills

def read_ledger(folder,row):
    lines=ev.pinned(folder/(row["case_id"]+".jsonl"),row["ledger_sha256"]).splitlines()
    log=[json.loads(s) for s in lines]
    demand(log[-1]["event"]=="summary" and log[-1]["result"]=={k:v for k,v in row.items() if k!="ledger_sha256"},
           "Sealed ledger summary mismatch")
    demand(log[0]["case_id"]==row["case_id"] and row["run_id"]==RUN and row["method"]==ARM,
           "Incorrect case or run")
    tape,bills=transport_check(log)
    for item in ("input_tokens","output_tokens","list_nusd","cached_tokens","reasoning_tokens","unconfirmed_nusd"):
        demand(sum(e.get(item,0) for e in bills)==row[item],"Wrong accounting")
    demand(len(bills)==row["attempts"] and len(tape)==row["logical"],"Wrong number of messages")
    return log,tape

def source(pin):
    seal=json.loads(ev.pinned(FIRST/"seal.json",pin))
    first=json.loads((FIRST/"plan.json").read_bytes())
    cases=ev.registered()
    demand(digest(encode(first))==seal["plan_sha256"] and first["method"]==seal["method"]==ARM
           and first["launcher"]==digest((BASE/"solo.py").read_bytes())
           and first["host"]==ev.versions()[ARM] and first["registry"]==formal_host.REGISTRY_SHA256
           and first["model"]==provider.SETTINGS and [r["case_id"] for r in seal["rows"]]==IDS and
           seal["completed"]==50 and not seal["unattempted"],"Wrong primary receipt")
    code={f:digest((BASE/f).read_bytes()) for f in ("continuation.py","retained_host.py","solo_metrics.py")}
    data=[]
    for c,row in zip(cases,seal["rows"],strict=True):
        log,tape=read_ledger(FIRST,row)
        demand(log[0]["case_sha256"]==first["observations"][c["case_id"]]["case_sha256"]==digest(encode(c)),
               "Input mismatch")
        data.append((c,row,tape,log))
    return data,dict(first_seal=pin,source_plan=seal["plan_sha256"],resources=first["resources"],
                run_id=RUN,method=ARM,code=code,policy=POLICY,
                purpose="Post-hoc protocol sensitivity, not a second sample. Raw replies unedited. "
                        "Allow a stable opinion's blank optional reason and retain native rejected opinions. "
                        "No semantic change, retry, label input, resampling, or substitution.")

def replay(case,first,tape,source_log,limits,client=None,folder=None):
    cid=case["case_id"]
    start=time.monotonic_ns()
    previous_pairs=[]
    notices=[]
    emitted=[]
    f=None if folder is None else (folder/(cid+".jsonl")).open("xb")
    def emit(event):
        emitted.append(event)
        if f is not None:
            f.write(encode(event)+b"\n")
            f.flush()
    reader=provider.Reader(client,ARM,limit_nusd=limits["per_case_limit_nusd"]-first["list_nusd"],
                limit_calls=limits["per_case_request_limit"]-first["logical"],emit=emit)
    state=dict(case_id=cid,run_id=RUN,method=ARM)
    emit(dict(event="start",case_id=cid,source_log=first["ledger_sha256"]))
    pos=0
    here={}
    def serve(packet,key):
        nonlocal pos
        here.update(stage=packet["step"],role=packet["role"])
        if pos<len(tape):
            req,resp=tape[pos]
            demand(req["request"]==key and req["body"]==provider.payload(ARM,packet,key),
                   "Replay diverged from primary request")
            pos+=1
            demand(resp["content"] is not None,"No validated text in primary ledger")
            result=parse(packet,key,resp["content"],notices)
            previous_pairs.append((key,digest(encode(result))))
            return result
        if client is None:raise NeedsMore
        demand(first["status"]=="failed" and first.get("failure") in ("review","response"),
               "No extension allowed on this case")
        demand(key not in {r["request"] for r,_ in tape} and key not in {k for k,_ in reader.pairs},
               "Duplicate request")
        LOCK.release()
        try:
            try:return reader(packet,key)
            except provider.ProtocolFailure as exc:
                if not (str(exc)=="Rejected response, no repair" and emitted[-1]["event"]=="output"
                        and emitted[-1]["request"]==key):raise
                result=parse(packet,key,emitted[-1]["content"],notices)
                reader.pairs.append((key,digest(encode(result))))
                return result
        finally:LOCK.acquire()
    try:
        with LOCK:
            out=retained_host.native(case,RUN,serve)
            protocol=ev.paired.make_protocol([case],[RUN],model=provider.SETTINGS,resources=limits)
            pred=ev.check_output(case,RUN,ARM,out,False,protocol,previous_pairs+reader.pairs)
        demand(pos==len(tape),"Replay stopped early")
        if first["status"]=="prediction":
            demand(pred==source_log[-2]["output"]["prediction"] and not reader.calls,"Changed primary prediction")
        emit(dict(event="native",output=out))
        state.update(status="prediction",prediction_sha256=digest(encode(pred)))
    except NeedsMore:state.update(status="unissued")
    except Exception as e:
        code=str(e) if type(e) in (ValueError,provider.ProtocolFailure) else type(e).__name__
        if str(e) in ("Replay diverged from primary request","Changed primary prediction") or pos<len(tape):
            STOP.set()
            raise
        state.update(status="failed",failure=code[:140],where=here)
        emit(dict(event="failure",category=state["failure"],where=here))
        if isinstance(e,provider.ProtocolFailure) and str(e) not in ("No remaining request budget","Rejected response, no repair"):
            STOP.set()
    finally:
        if f is not None:f.flush()
    bills=[e for e in emitted if e["event"]=="transport"]
    state.update(replayed=pos,logical=reader.calls,attempts=reader.attempts,stable_exceptions=notices,
        wall_ns=time.monotonic_ns()-start,**{k:sum(e.get(k,0) for e in bills) for k in
        ("input_tokens","output_tokens","cached_tokens","reasoning_tokens","list_nusd","unconfirmed_nusd")})
    demand(first["list_nusd"]+state["list_nusd"]<=limits["per_case_limit_nusd"] and
           first["logical"]+state["logical"]<=limits["per_case_request_limit"],"Combined budget exceeded")
    emit(dict(event="summary",result=state))
    if f is not None:
        f.close()
        return state|dict(ledger_sha256=digest(Path(f.name).read_bytes()))
    return state

def audit(data,manifest):
    outcomes=[replay(*item,manifest["resources"]) for item in data]
    for (_,row,_,_),z in zip(data,outcomes):
        demand(z["replayed"]==row["logical"],"Incomplete primary tape")
        if z["status"]=="unissued":demand(row.get("failure") in ("response","review"),"Illegal extension")
    return dict(method=ARM,protocol=digest(encode(manifest)),primary_cases=len(outcomes),
                identical_requests=sum(x["replayed"] for x in outcomes),real_calls=0,
                cases_with_empty_optional_reason=sum(bool(x["stable_exceptions"]) for x in outcomes),
                states=dict(Counter(x["status"] for x in outcomes)))

def resume(data,manifest,pin):
    demand(pin==digest(encode(manifest)) and NEXT.resolve()==NEXT,"Plan mismatch")
    NEXT.mkdir(mode=0o700)
    ev.write(NEXT/"plan.json",manifest)
    finished={}
    def worker(item):
        if STOP.is_set():return None
        return replay(*item,manifest["resources"],client=client,folder=NEXT)
    with provider.session() as client:
        with ThreadPoolExecutor(max_workers=manifest["resources"]["concurrency"]) as pool:
            for future in as_completed([pool.submit(worker,x) for x in data]):
                result=future.result()
                if not result:continue
                finished[result["case_id"]]=result
                print(json.dumps({k:result[k] for k in ("case_id","status","logical","list_nusd")}),flush=True)
    demand(manifest==source(manifest["first_seal"])[1],"Release drift")
    token=ev.write(NEXT/"seal.json",dict(plan_sha256=pin,rows=[finished[k] for k in IDS if k in finished],
                     method=ARM,completed=len(finished),run_id=RUN,unattempted=[k for k in IDS if k not in finished]))
    print(json.dumps(dict(seal_sha256=token,cases=len(finished),predictions=sum(
          x["status"]=="prediction" for x in finished.values()))),flush=True)

if __name__=="__main__":
    data,manifest=source(sys.argv[2])
    if COMMAND=="audit":print(json.dumps(audit(data,manifest)))
    elif COMMAND=="continue":resume(data,manifest,sys.argv[3])

