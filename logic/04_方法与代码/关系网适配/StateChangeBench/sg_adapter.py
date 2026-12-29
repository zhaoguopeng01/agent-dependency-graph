"""RQ3 cut at the final propagate call. The prefix is tested verbatim against sg/replay.py."""
from copy import deepcopy
from sg.replay import stream, demand, _extract, _discover, _ask, rev, cas, alt
from common import digest, encode, project_sg

def replay(case):
    """Pull-based response replay. No gold access, action execution, or answer scoring."""
    event_iter=stream(case)
    history=[]
    for _ in case["history"]:
        history.extend((yield from _extract(next(event_iter))))
    demand(len(history)==len({n["state_id"] for n in history}),"Duplicate historical IDs")
    # Use a sentinel for the still-unseen observation. It is never included as history.
    context={"history":case["history"],"new_observation":{"id":None,"text":""}}
    prior,first=yield from _discover(history,context,set(),None)
    event=next(event_iter)
    new=yield from _extract(event)
    nodes=history+new
    index={n["state_id"]:n for n in nodes}
    demand(len(nodes)==len(index),"Duplicate canonical node")
    raw=yield from _ask("revise",rev.REVISION_SYSTEM_V3,rev.REVISION_SCHEMA_V3,
                        {"existing_states":history,"incoming_states":new,
                         "new_observation_text":event["observation_text"]})
    revised=rev.normalize_revision_output(raw,incoming_states=new,existing_states=history,
                                          source_text=event["observation_text"])
    direct={frozenset([d["incoming_state_id"],old]) for d in revised["decisions"]
            for old in d["existing_state_ids"]}
    incoming={n["state_id"] for n in new}
    extra,last=yield from _discover(nodes,{"history":case["history"],"new_observation":case["new_observation"]},
                                   direct,incoming)
    edges=prior+extra
    direct_only=cas.propagate(nodes,revised,[],{"assessments":[]})
    roots=set(direct_only["roots"]) | {r["state_id"] for r in direct_only["scoped_overrides"]}
    decisions=[]
    for target in sorted(alt.downstream(roots,edges)-roots):
        request=alt.support_request(target,nodes,edges,roots,direct_only["statuses"])
        response=yield from _ask("support",alt.ALTERNATIVE_SUPPORT_SYSTEM,
                                 alt.ALTERNATIVE_SUPPORT_SCHEMA,request)
        decision=alt.normalize_support(response,request)
        demand(decision["validation"]["passed"],"Invalid independent support assessment")
        decisions.append(decision)
    result=cas.propagate(nodes,revised,edges,{"assessments":decisions})
    return {"case_id":case["case_id"],"history_nodes":history,"incoming_nodes":new,
            "direct":revised,"edges":edges,"discovery":[first,last],"support":decisions,
            "cascade":result,"external_actions":0}

def native(case,run_id,reader):
    case=deepcopy(case)
    driver=replay(case)
    seen=[]
    request=next(driver)
    log=[]
    while True:
        fingerprint=request["request_sha256"]
        raw=encode(request)
        stage=request["stage"]
        if stage=="extract":
            seen.append(digest(encode(request["input"])))
        reply=reader(request,fingerprint)
        demand(type(reply) is dict and set(reply)=={"request_sha256","response"},
               "Unexpected SG reply")
        log.append(dict(stage=stage,request=fingerprint,reply=digest(encode(reply)),
                        request_bytes=len(raw),response_bytes=len(encode(reply))))
        try:
            request=driver.send(reply)
        except StopIteration as done:
            raw=done.value
            return dict(method="StateGraph",case_id=case["case_id"],event_sha256=seen,
                        prediction=project_sg(case,run_id,raw),native=raw,transcript_hashes=log,
                        query_sha256=digest(encode(case["query"])),external_actions=0)
