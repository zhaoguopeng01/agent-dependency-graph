"""Post-hoc, source-only readout. Independently verify raw ledgers before opening any references."""
from pathlib import Path
import sys,json,re
from tempfile import TemporaryDirectory
from collections import Counter
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
import continuation as c
from sg.inputs import demand,encode,digest,IDS
import retained_host as h
import g_adapter as ga
import evaluation as ev
import provider
from common import g_stages

# Only exact arity, literal path/line and explicit, unchanged status/boolean.
CSV=re.compile(r'(work/claims-[0-9]{4}\.md), *([1-9][0-9]*), *([A-Z_]+), *(true|false)')
TSV=re.compile(r'(work/claims-[0-9]{4}\.md)\t([1-9][0-9]*)\t([A-Z_]+)\t(true|false)')
COLON=re.compile(r'(work/claims-[0-9]{4}\.md):([1-9][0-9]*) +([A-Z_]+) +(?:invalidated=)?(true|false)')
def project(raw):
    try:
        o=json.loads(raw,object_pairs_hook=ga.unique_fields)
        demand(type(o) is dict,"Not a record")
        return o
    except json.JSONDecodeError:
        match=CSV.fullmatch(raw) or TSV.fullmatch(raw) or COLON.fullmatch(raw)
        demand(match is not None,"Unparsed final syntax")
        path,line,status,invalid=match.groups()
        return dict(path=path,line=int(line),status=status,invalidated=invalid=="true")

def check_native(log,row,case,tape):
    demand(row["method"]=="G5.5" and row["case_id"]==case["case_id"],"Method mismatch")
    if row["status"]!="prediction":
        demand(log[-2]["event"]=="failure","No failure retained")
        return None
    out=log[-2]["output"]
    proto=ev.paired.make_protocol([case],[c.RUN],model=provider.SETTINGS,resources={"limit":500000000})
    pairs=[]
    for req,reply in tape:
        model_reply=json.loads(reply["content"],object_pairs_hook=ga.unique_fields)
        pairs.append((req["request"],digest(encode(model_reply|dict(request_sha256=req["request"])))))
    pred=ev.check_output(case,c.RUN,c.ARM,out,False,proto,pairs)
    demand(row["prediction_sha256"]==digest(encode(pred)),"Changed prediction")
    return pred

def raw_replay(case,tape,meta):
    selection=h._selection(case,c.RUN,False)
    prev=None
    log,paths,anchors,notices=[],[],{},[]
    pos=0
    def reader(packet,key):
        nonlocal pos
        demand(pos<len(tape),"Missing model record")
        req,reply=tape[pos]
        demand(key==req["request"] and provider.payload(c.ARM,packet,key)==req["body"],"Prompt mismatch")
        pos+=1
        demand(reply["content"] is not None,"Missing validated response text")
        return c.parse(packet,key,reply["content"],notices)
    meta.update(rejected=[],stable_replies=[],requests=0)
    try:
        with TemporaryDirectory() as tmp:
            for frame in g_stages(case):
                result,prev,dest,_=h._stage(Path(tmp).resolve(),case,frame,selection,prev,reader,paths,log)
                meta["rejected"]+=result["rejected_reviews"]
                if not frame["update"]:
                    ga.capture_history(frame,dest,result,anchors)
                    paths.append(dest)
            demand(pos==len(tape),"Extra model record")
            # Check the actual draft and receipts before extracting the optional text-only view.
            lines,_=ga._checked_declarations(result)
            meta["at_report"]=True
            try:
                return ga.project_g(case,c.RUN,result,anchors)
            except json.JSONDecodeError:
                meta["syntax_diagnostic"]=True
                objects=[project(line) for line in lines]
                demand(all(set(o)=={"path","line","status","invalidated"} for o in objects),
                       "Unexpected text fields")
                # Parsing changes delimiters only in this evaluation copy. The inspected source stays sealed.
                view=result|dict(record="\n".join(json.dumps(obj) for obj in objects))
                return ga.project_g(case,c.RUN,view,anchors)
    finally:
        meta["requests"]=pos
        meta["stable_replies"]=notices

def cost(rows):
    return {k:sum(r[k] for r in rows) for k in
        ("attempts","logical","list_nusd","input_tokens","cached_tokens","output_tokens","reasoning_tokens","unconfirmed_nusd")}

def read_extension(row):
    if row.get("failure")!="Rejected response, no repair":
        return c.read_ledger(c.NEXT,row)
    raw=ev.pinned(c.NEXT/(row["case_id"]+".jsonl"),row["ledger_sha256"])
    log=[json.loads(line) for line in raw.splitlines()]
    demand(log[-1]["event"]=="summary" and log[-1]["result"]=={k:v for k,v in row.items()
           if k!="ledger_sha256"} and log[-2]["event"]=="failure" and
           log[-2]["category"]==row["failure"] and row["method"]==c.ARM and row["run_id"]==c.RUN,
           "Unrecorded terminal failure")
    # Normalize only the error-code spelling used to flag an absent final reply.
    # The reply remains missing. A billed response is never resampled.
    events=log[:-2]+[dict(log[-2],category="response"),log[-1]]
    tape,bills=c.transport_check(events)
    for k in ("input_tokens","output_tokens","list_nusd","cached_tokens","reasoning_tokens","unconfirmed_nusd"):
        demand(sum(e.get(k,0) for e in bills)==row[k],"Call accounting mismatch")
    demand(len(tape)==row["logical"] and len(bills)==row["attempts"],"Attempt discrepancy")
    return log,tape

def collect(pin1,pin2):
    originals,expect=c.source(pin1)
    extended=json.loads(ev.pinned(c.NEXT/"seal.json",pin2))
    job=json.loads((c.NEXT/"plan.json").read_bytes())
    demand(job==expect and digest(encode(job))==extended["plan_sha256"],"Changed continuation plan")
    demand(extended["completed"]==50 and not extended["unattempted"] and
           [r["case_id"] for r in extended["rows"]]==IDS,"Incomplete continuation roster")
    views={"strict":[],"native":[],"explicit_text":[]}
    records=[]
    for (case,first,tape,primary),second in zip(originals,extended["rows"],strict=True):
        log,extra=read_extension(second)
        demand(log[0]["source_log"]==first["ledger_sha256"] and second["replayed"]==len(tape)
               and len(tape)+len(extra)<=64 and first["list_nusd"]+second["list_nusd"]<=500000000,
               "Changed phase correspondence")
        demand(not {x["request"] for x,_ in tape}.intersection(x["request"] for x,_ in extra),
               "Duplicated primary inference")
        for idx,(req,_) in enumerate(extra,1):demand(req["logical"]==idx,"Bad extension order")
        a=check_native(primary,first,case,tape)
        b=check_native(log,second,case,tape+extra)
        if a is not None:
            demand(a==b and not extra,"Previous answer changed")
            views["strict"].append(a)
        if b is not None:views["native"].append(b)
        meta=dict(case_id=case["case_id"],first=first.get("failure","ok"),
                  native=second.get("failure","ok"),new_requests=len(extra))
        try:
            extra_view=raw_replay(case,tape+extra,meta)
        except Exception as err:
            if b is not None or meta["requests"]!=len(tape)+len(extra) or str(err) in (
                    "Missing model record","Prompt mismatch","Extra model record"):
                raise
            meta["diagnostic_failure"]=str(err)[:120] if type(err) is ValueError else type(err).__name__
        else:
            demand(extra_view==b or (b is None and meta.get("syntax_diagnostic")),
                   "Unexpected loss or recovery")
            views["explicit_text"].append(extra_view)
        demand(meta["stable_replies"]==second["stable_exceptions"],"Different exception list")
        records.append(meta)
    return dict(run_id=c.RUN,method=c.ARM,model=provider.MODEL,first_seal=pin1,continuation_seal=pin2,
         views=views,logs=records,confirmed_original_prompts=sum(r["requests"] for r in records),
         primary_cost=cost([row for _,row,_,_ in originals]),incremental_cost=cost(extended["rows"]),
         construction_sha256=digest(Path(__file__).read_bytes()),metrics_sha256=expect["code"]["solo_metrics.py"])

if __name__=="__main__":
    if sys.argv[1]=="audit":
        assert project("work/claims-0001.md, 1, CURRENT, false")==project("work/claims-0001.md:1 CURRENT invalidated=false")
        for x in ("work/claims-0001.md:1 CURRENT","CURRENT true","work/claims-0001.md,1,STALE,true,more",
                  "work/claims-0001.md:1 CURRENT,1 DOWNWEIGHT,true"):
            try:project(x)
            except ValueError:continue
            raise AssertionError("Ambiguous row accepted")
        print("Offline syntax checks OK")
    else:
        obj=collect(sys.argv[2],sys.argv[3])
        target=c.ROOT/"sealed_readout.json"
        if target.exists():
            demand(ev.pinned(target,sys.argv[4])==encode(obj)+b"\n","Readout changed")
            pin=sys.argv[4]
        else:pin=ev.write(target,obj)
        print(json.dumps(dict(pin=pin,primary=obj["primary_cost"],extra=obj["incremental_cost"],
              n={k:len(v) for k,v in obj["views"].items()},all_requests=obj["confirmed_original_prompts"],
              failures=dict(Counter(x.get("diagnostic_failure") for x in obj["logs"])))))

