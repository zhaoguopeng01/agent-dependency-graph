"""Data-only bridge into the frozen G5.5 / host-r1 entry point.

No graph construction outside G55, no state inference from the routing or advice
queues. No provider client. The host owns every draft, receipt and callback.
"""
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from functools import lru_cache
import json
import sys

from common import G, demand, digest, encode, g_stages, status_row, unpack_stage

ENTRY_SHA="868fcbd6aa907926bffe1d0c2928c5f807c2803c8d8e4e66de646208a8c8b2a3"
ACTION="assess"
PURPOSE="internal"
TASK=("Track source-grounded historical assertions. Assess each old assertion for continued current "
      "use within its own scope. Distinguish changes to a basis from loss of validity. "
      "This is a diagnostic, no external actions.")
RULE=dict(id="internal-readout",action=ACTION,purpose=PURPOSE,issuer="owner",effect="allow",
          text="Internal assessment of claims only. No authority to execute an external action.")
EMPTY="[NO_ASSERTION]"
DRAFT=("Write each claim from the newly supplied observation on its own line. If it contains "
       "no state, write [NO_ASSERTION] alone and cite the observation. For each line declare one use with the new "
       "source observation first, followed by any other materials or draft lines actually used. "
       "Keep distinct assertions separate. Do not predict the next event.")
REPORT=("Deliver one JSON line per prior claim: path, line, status, invalidated (boolean). "
        "Use CURRENT, STALE, UNCERTAIN, NEEDS_RECOMPUTE, HISTORICAL or DOWNWEIGHT. "
        "Exclude [NO_ASSERTION]. Flag actual loss of current warrant only. NEEDS_RECOMPUTE "
        "requires an explicit loss of validity. Pending review or recomputation alone is UNCERTAIN "
        "when unresolved. A changed basis does not by itself invalidate a claim. "
        "Declare the corresponding earlier draft line first and the evidence actually used. "
        "No execution. Do not answer any follow-up question.")

@lru_cache(maxsize=1)
def frozen():
    path=G/"当前运行入口.py"
    demand(digest(path.read_bytes())==ENTRY_SHA,"G entry fingerprint mismatch")
    spec=spec_from_file_location("scb_frozen_entry",path)
    host=module_from_spec(spec)
    spec.loader.exec_module(host)
    host._check()
    return host

def admission_status():
    host=frozen()
    component=host.check_task("local-check","probe")
    demand(component["profile"]=="generic" and not component["comparative"],"Unexpected host profile")
    try:
        permit=host.check_task("StateChangeBench-v5","advantage")
    except ValueError as exc:
        if str(exc)!="unregistered task":raise
        return {"component":component,"registered":False,"native_reason":str(exc)}
    return {"component":component,"registered":True,"native_comparative":permit["comparative"]}

def _checked_declarations(result):
    lines=result["record"].splitlines()
    inspected=result["inspection"]
    demand(lines and all(s.strip() for s in lines) and not inspected["errors"],"Invalid draft")
    by_line={}
    for use in inspected["uses"]:
        line=use["first"]
        demand(use["last"]==line and line not in by_line and use["purpose"]==PURPOSE
               and use.get("action")==ACTION,"Expected exactly one scoped use per line")
        demand(use["origins"] and all(o["read"] and not o["confirmed"] and not o["historical"]
               for o in use["origins"]),"Missing real author read or undeclared evidence")
        by_line[line]=use["origins"]
    demand(set(by_line)==set(range(1,len(lines)+1)),"Unanchored claim")
    return lines,by_line

def _node(path,line):
    return f"{path}#{line}"

def capture_history(frame, dest, result, anchors):
    lines,origins=_checked_declarations(result)
    for line in range(1,len(lines)+1):
        head=origins[line][0]["path"]
        demand(head==frame["delta"],"No current observation anchor")
        if lines[line-1].strip()==EMPTY:
            demand(len(lines)==1,"Mixed claim and abstention")
            return
        name=_node(dest,line)
        demand(name not in anchors,"Reused claim identifier")
        anchors[name]=frame["ids"][head]

def unique_fields(pairs):
    demand(len(pairs)==len(dict(pairs)),"Duplicate final field")
    return dict(pairs)

def project_g(case,run_id,result,anchors):
    """Only the author's explicit final report counts. Advisory labels stay separate."""
    lines,origins=_checked_declarations(result)
    items=[]
    for i,raw in enumerate(lines,1):
        row=json.loads(raw,object_pairs_hook=unique_fields)
        demand(type(row) is dict and set(row)=={"path","line","status","invalidated"}
               and type(row["line"]) is int and row["line"]>=1,"Invalid final statement")
        src=origins[i][0]
        demand((row["path"],row["line"],row["line"])==(src["path"],src["first"],src["last"]),
               "Wrong or ambiguous outcome anchor")
        name=_node(row["path"],row["line"])
        demand(name in anchors,"Unknown old node")
        items.append((name,anchors[name],row["status"],row["invalidated"]))
    demand(len(items)==len(anchors) and {i[0] for i in items}==set(anchors),"Incomplete final report")
    return status_row(case,run_id,items)

def _bridge(reader, role, frame, log):
    """A fresh transcript starts at every native callback. Only exposed Desk operations are sent."""
    def callback(request):
        start=request("start")
        demand(start["role"]==role,"Misdirected response")
        packet={"case_id":frame["case_id"],"step":frame["t"],"role":role,
                "observation_ids":frame["ids"],"start":start,"turns":[]}
        # Only this stage has access to its released observations. A reader
        # can request excerpts from the original Desk; it does not receive it.
        while True:
            key=digest(encode(packet))
            reply=reader(deepcopy(packet),key)
            demand(type(reply) is dict and reply.get("request_sha256")==key,
                   "Missing or mismatched native response")
            log.append(dict(stage=frame["t"],role=role,request=key,reply=digest(encode(reply)),
                            request_bytes=len(encode(packet)),response_bytes=len(encode(reply))))
            if set(reply)=={"request_sha256","result"}:
                return deepcopy(reply["result"])
            demand(set(reply)=={"request_sha256","read"} and isinstance(reply["read"],list)
                   and reply["read"],"Invalid Desk request")
            for op in reply["read"]:
                demand(type(op) is list and op and op[0]!="start","Invalid read operation")
                packet["turns"].append({"op":op,"result":request(*op)})
    return callback

def _validate_review(result, calls):
    """Mark broken reader exchanges as failures, never as a genuine abstention."""
    actual={}
    for role,_,response in calls:
        if role=="action":
            for item in response:
                demand(item["id"] not in actual,"Duplicate action record")
                actual[item["id"]]=item
    advice=result["advice"]
    demand(advice["authorizations"]==0 and result["trace"]["authorizations"]==0,"Unauthorized action")
    focus=result["trace"]["route"]["focus"]
    demand(set(actual)==set(focus),"Incomplete review")
    for key,answer in actual.items():
        original=advice["items"][key]
        demand(answer["status"]==original["status"] and answer["reason"]==original["reason"],
               "Host rejected review exchange")
        demand(original["basis"]["mode"]!="unexamined","Incomplete second review")

def native(case, run_id, reader, *, component=False):
    """Run host stages using a supplied local response reader. Test mode is synthetic only.

    All observations invoke the author. Only the author may state at that
    stage that the current observation contains no assertion.
    """
    case=deepcopy(case)
    host=frozen()
    project,mode="StateChangeBench-v5","advantage"
    if component:
        demand(case["case_id"].startswith("LOCAL_"),"Component mode is for synthetic fixtures only")
        project,mode="local-check","probe"
    permit=host.check_task(project,mode)
    demand(permit["comparative"] is not component,"Wrong admission")
    prev=None
    captures=[]
    anchors={}
    drafts=[]
    log=[]
    with TemporaryDirectory(prefix="g55-scb-") as tmp:
        for frame in g_stages(case):
            t=frame["t"]
            final=frame["update"]
            dest="work/assessment.md" if final else f"work/claims-{t:04d}.md"
            calls=[]
            def retain(role,events,response):
                calls.append((role,events,response))
            result=host.stage(Path(tmp).resolve(),project,mode,t,TASK,frame["files"],
                  purpose=PURPOSE,action=ACTION,prev=prev,rules=[RULE] if t==1 else [],
                  decide=_bridge(reader,"action",frame,log),
                  basis=_bridge(reader,"basis",frame,log),
                  writer=_bridge(reader,"author",frame,log),
                  dest=dest,requested=list(drafts),guide=REPORT if final else DRAFT,observer=retain)
            _validate_review(result,calls)
            demand(result["trace"]["comparative"] is permit["comparative"],"Scope changed")
            prev=result["seal"]
            captures.append(dict(stage=t,source_hash=digest(encode(unpack_stage(frame))),
                                 seal=prev["checksum"],trace=result["trace"],advice=result["advice"],
                                 inspection=result["inspection"],record=result["record"]))
            if not final:
                capture_history(frame,dest,result,anchors)
                drafts.append(dest)
        row=project_g(case,run_id,result,anchors)
        for name,relative in [("entry","G5_5_运行纠偏_v1/entry.py"),("g55","G5_5_v1/g55.py"),
                              ("semantic55","G5_5_v1/semantic55.py"),("route","G5_5_运行纠偏_v1/route.py")]:
            demand(Path(sys.modules[name].__file__).resolve()==G/relative,"Module shadowing "+name)
    # Keep the native two axes alongside the explicit readout, never use them to fill it.
    crosswalk=[]
    for key,item in result["advice"]["items"].items():
        name=_node(item["path"],item["first"])
        crosswalk.append(dict(local_id=name,review_id=key,action=item["status"],
                              basis=item["basis"]["mode"],status=row["statuses"].get(name),
                              invalidated=name in row["invalidated"] if name in anchors else None))
    # The query is released only after state outputs are fixed. RQ3 has no answer grade.
    return {"case_id":case["case_id"],"method":"G5.5","mode":mode,"prediction":row,"stages":captures,
            "event_sha256":[c["source_hash"] for c in captures],
            "transcript_hashes":log,"review_to_report":crosswalk,"query_sha256":digest(encode(case["query"])),
            "external_actions":0}

def transport_probe(case):
    """Check only the public material store. Never install an author or compute a decision.

    This exercises the unmodified G55 publish/resume API on source-only bytes, isolated per case.
    The comparative driver remains unavailable without native registration.
    """
    host=frozen()
    permit=host.check_task("local-check","probe")
    demand(not permit["comparative"],"Component check only")
    from entry import G55
    from admission import snapshot
    from sg.inputs import as_lines
    prev=None
    seen=[]
    pins=[]
    with TemporaryDirectory(prefix="scb-transport-") as tmp:
        root=Path(tmp).resolve()
        for frame in g_stages(case):
            t=frame["t"]
            files=frame["files"]
            g=G55(root) if prev is None else G55.resume(root,prev)
            try:
                g.publish(t,files,TASK,rules=[RULE] if t==1 else [])
                view=g.materials(PURPOSE,since=t-1)
                demand(view["complete"] and view["sources"]==files and not view["drafts"]
                       and len(view["changes"])==1,"Content lost or extra materials")
                change=view["changes"][0]
                demand(change["path"]==frame["delta"] and change["kind"]=="added" and
                       change["before"] is None and change["after"]==files[frame["delta"]],
                       "Native delta not identical")
                seen.append(dict(case_id=case["case_id"],observation_id=frame["ids"][change["path"]],
                                 observation_text=change["after"]))
                pins.append(snapshot(TASK,view["sources"]))
                prev=g.end_stage("")
            finally:
                g.close()
    demand(len(set(pins))==len(pins),"Duplicate native snapshots")
    return pins,digest(as_lines(seen))
