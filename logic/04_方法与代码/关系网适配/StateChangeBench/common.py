"""StateChangeBench RQ3 boundary. No model, label loading or cross-method reasoning."""
from pathlib import Path
from sg.inputs import encode, digest, demand, validate_source, stream, as_lines

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SG=ROOT/"04_方法与代码/对照方法/StateGraph"
G=ROOT/"01_关系网复用/原始文件/05_动态知识维护/关系网主线"
VALID={"CURRENT","STALE","NEEDS_RECOMPUTE","HISTORICAL","UNCERTAIN","DOWNWEIGHT"}

def paper_events(case):
    """The unmodified SG input adapter, used by sg.replay."""
    yield from stream(case)

def g_stages(case):
    """Independent lossless transport to the full-snapshot interface."""
    validate_source(case)
    files={}
    ids={}
    for t,event in enumerate([*case["history"],case["new_observation"]],1):
        path=f"inputs/{t:04d}.md"
        # No alias inference, in-place replacement, implicit state IDs or linking.
        files[path]=event["text"]
        ids[path]=event["id"]
        yield {"t":t,"case_id":case["case_id"],"delta":path,
               "files":files.copy(),"ids":ids.copy(),"update":t>len(case["history"])}

def unpack_stage(frame):
    path=frame["delta"]
    return dict(case_id=frame["case_id"],observation_id=frame["ids"][path],
                observation_text=frame["files"][path])

def status_row(case, run_id, entries):
    """Strictly old-state scope. Retain the origin ID, never substitute a label."""
    validate_source(case)
    historical={e["id"] for e in case["history"]}
    states,source,removed={},{},[]
    demand(type(run_id) is str and run_id.strip()==run_id and run_id,"bad run id")
    for local,observation,status,invalid in entries:
        demand(type(local) is str and local.strip()==local and local and local not in states,
               "duplicate or empty state ID")
        demand(observation in historical,"nonhistorical source")
        demand(status in VALID and type(invalid) is bool,"bad outcome")
        demand((not invalid or status in {"STALE","HISTORICAL","NEEDS_RECOMPUTE"})
               and (invalid or status not in {"STALE","NEEDS_RECOMPUTE"}),"contradictory status")
        states[local]=status
        source[local]=observation
        if invalid: removed.append(local)
    # These cases cannot silently be compressed to one atom per observation.
    demand(len(set(source.values()))==len(source),"ambiguous evidence alignment")
    demand(states,"empty historical output")
    return dict(case_id=case["case_id"],run_id=run_id,statuses=states,
                observations=source,invalidated=sorted(removed),alt_support=None)

def project_sg(case,run_id,result):
    """Use the snapshot's post-update lifecycle. Never infer it from the answer text."""
    demand(result["case_id"]==case["case_id"] and result["external_actions"]==0,"wrong SG case")
    cascade=result["cascade"]
    statuses=cascade["statuses"]
    old=result["history_nodes"]
    nodes=old+result["incoming_nodes"]
    demand(len(nodes)==len({x["state_id"] for x in nodes}) and
           {x["state_id"] for x in nodes}==set(statuses),"missing or extra SG state")
    invalid=cascade["invalidated_state_ids"]
    demand(len(set(invalid))==len(invalid) and set(invalid)<=statuses.keys(),"SG invalid IDs")
    down=set(cascade["downweighted_state_ids"])
    demand(down<=statuses.keys(),"SG downweight IDs")
    selected=[]
    for n in old:
        key=n["state_id"]
        state=statuses[key]
        demand(n["case_id"]==case["case_id"] and n["provenance"]["observation_id"] in
               {x["id"] for x in case["history"]},"Unbound SG node")
        original=n["source_status"]
        if state=="CURRENT" and key in down:
            state="DOWNWEIGHT"
        # A recompute obligation on a weak edge is not an invalidation.
        if state=="RECOMPUTE":
            demand(key in cascade["uncertain_state_ids"] and key not in invalid,
                   "SG recompute not classified as unresolved")
            state="UNCERTAIN"
        lost=key in invalid
        if state=="HISTORICAL":
            demand(lost==(original!="HISTORICAL"),"SG historical transition mismatch")
        selected.append((key,n["provenance"]["observation_id"],state,lost))
    return status_row(case,run_id,selected)

def by_source(row):
    return {obs:(row["statuses"][key],key in row["invalidated"])
            for key,obs in row["observations"].items()}

def check_inputs(cases,prior):
    """Compare transport from each encoded frame, not the arrays before conversion."""
    from sg.replay import replay
    details=[]
    demand(len(prior["per_case"])==len(cases),"wrong prior roster")
    for case,p in zip(cases,prior["per_case"],strict=True):
        left=list(g_stages(case))
        events=list(paper_events(case))
        demand(len(left)==len(events) and left[-1]["update"],"wrong event count")
        for i,f in enumerate(left):
            demand(f["t"]==i+1 and f["update"]==(i==len(events)-1),"wrong stage order")
            demand(f["delta"]==list(f["files"])[-1] and
                   list(f["ids"])==list(f["files"]) and
                   list(f["ids"].values())==[e["observation_id"] for e in events[:i+1]]
                   and list(f["files"].values())==[e["observation_text"] for e in events[:i+1]],
                   "prefix mismatch")
        a,b=as_lines(map(unpack_stage,left)),as_lines(events)
        demand(a==b and digest(a)==p["payload_sha256"],"source drift")
        demand(p["case_id"]==case["case_id"] and len(left)==p["writes"],"case drift")
        driver=replay(case)
        try:
            req=next(driver)
            demand(req["stage"]=="extract" and req["input"]==events[0]
                   and req["request_sha256"]==p["first_request_sha256"],"SG request drift")
        finally: driver.close()
        query=digest(encode(case["query"]))
        demand(query==p["query_sha256"],"query drift")
        details.append(dict(case_id=case["case_id"],writes=len(left),
                            g_sha256=digest(a),sg_sha256=digest(b),query_sha256=query))
    return dict(cases=len(details),writes=sum(d["writes"] for d in details),
                queries=len(details),per_case=details,model_calls=0,real_predictions=0)
