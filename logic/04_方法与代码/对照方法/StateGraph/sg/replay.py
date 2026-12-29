"""Local reconstruction of the *single-update* driver, not the unpublished streaming_v3.
Only yields structured requests and consumes supplied replies. No transport or model client.
"""
from copy import deepcopy
from jsonschema import Draft202012Validator
from stategraph.state import (
    extraction_v3 as ext, revision_v3 as rev, dependency_candidates_v3 as cand,
    relation_typing_v3 as typ, counterfactual_verification_v3 as ver,
    alternative_support_v3 as alt, cascade_propagation_v3 as cas,
    premise_gate_v3 as gate, recomputation_v3 as calc,
)
from .inputs import stream, demand, encode, digest

def _ask(stage, system, schema, payload):
    request = {"stage":stage, "system":system, "schema":schema, "input":payload}
    # A reply must be bound to the exact input, stage, prompt and schema.
    fingerprint = digest(encode(request))
    reply = yield deepcopy(dict(request, request_sha256=fingerprint))
    demand(isinstance(reply,dict) and reply.get("request_sha256")==fingerprint,
           f"Unbound reply at {stage}")
    data=reply.get("response")
    Draft202012Validator(schema).validate(data)
    return deepcopy(data)

def _extract(event):
    raw=yield from _ask("extract",ext.EXTRACTION_SYSTEM_V3, ext.EXTRACTION_SCHEMA_V3, event)
    nodes=ext.parse_extraction_v3(raw,case_id=event["case_id"],
                                observation_id=event["observation_id"],source_text=event["observation_text"])
    return [x.to_dict() for x in nodes]

def _discover(nodes, source, exclude, fresh):
    if len(nodes)<2:
        return [],[]
    by_id={n["state_id"]:n for n in nodes}
    raw=yield from _ask("candidates",cand.CANDIDATE_SYSTEM_V3,cand.CANDIDATE_SCHEMA_V3,{"states":nodes})
    demand(len(raw["pairs"])<=64,"Oversized candidate response")
    proposals=cand.normalize_candidate_output(raw, states=nodes,excluded_direct_pairs=exclude)
    trace=[{"rejected":proposals["rejected_model_proposals"]}]
    edges=[]
    for pair in proposals["candidates"]:
        ids=pair["state_ids"]
        if fresh is not None and not set(ids).intersection(fresh):
            continue
        relevant={key:by_id[key] for key in ids}
        req={"nodes":dict(zip(("A","B"),relevant.values(),strict=True)),
             "source_semantic_links":typ.explicit_support_links(pair,relevant),
             "candidate_provenance":pair}
        resp=yield from _ask("type",typ.RELATION_TYPING_SYSTEM_V6,typ.RELATION_TYPING_SCHEMA_V6,req)
        choice=typ.normalize_relation_decision(resp,candidate=pair,nodes=relevant)
        trace.append({"pair":ids,"status":choice["status"]})
        if choice["status"]=="ACCEPTED":
            edge=choice["edge"]
            request=ver.verification_request(edge,by_id[edge["prerequisite"]],by_id[edge["dependent"]],source)
            influence=None
            if ver.needs_influence_assessment(request):
                influence=yield from _ask("influence",ver.INFLUENCE_SYSTEM,ver.INFLUENCE_SCHEMA,
                                          ver.influence_model_request(request))
                ver.validate_influence(influence)
            raw=yield from _ask("verify",ver.VERIFICATION_SYSTEM_V3,
                                ver.verification_response_schema(request,influence),
                                ver.verification_model_request(request))
            decision=ver.normalize_verification(raw,request)
            demand(decision["validation"]["passed"],"Unverified edge")
            trace.append({"verification":decision["final_decision"]})
            if decision["final_decision"]!="NO_DEPENDENCY":
                edges.append(decision)
    return edges,trace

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
    query=case["query"]
    intent=yield from _ask("intent",gate.INTENT_SYSTEM,gate.INTENT_SCHEMA,{"query":query})
    refs=yield from _ask("references",gate.QUERY_SYSTEM,gate.QUERY_SCHEMA,
                         {"query":query,"intent":intent["intent"],"nodes":nodes})
    demand(refs["intent"]==intent["intent"],"Changed intent")
    control=gate.gate(nodes,result,refs,edges,query_text=query)
    used=control["usable_current_evidence"]
    aliases={item["state_id"]:f"E{i}" for i,item in enumerate(used,1)}
    inputs=calc.numeric_inputs(used,aliases)
    answers=[]
    for obligation in control["recomputation_obligations"]:
        target=obligation["state"]
        proposal=yield from _ask("recompute",calc.FORMULA_SYSTEM,calc.FORMULA_SCHEMA,
                                  {"target":target,"current_numeric_inputs":inputs})
        answers.append(calc.normalize_formula(proposal,target,inputs))
    # Local choice: fail on overflow, do not invent an undocumented ranking/truncation rule.
    demand(len(nodes)<=10 and all(len(n["provenance"]["text"])<=480 for n in nodes),
           "Need verified answer-context selection for oversized evidence")
    context={"query":query,"runtime_gate":control,"verified_recomputation_results":answers,
             "evidence_aliases":{alias:key for key,alias in aliases.items()}}
    demand(len(encode(context).decode())<=64000,"Answer context overflow")
    final=yield from _ask("answer",gate.ANSWER_SYSTEM,gate.ANSWER_SCHEMA,context)
    demand(final["action_decision"] in control["allowed_action_decisions"],"Disallowed decision")
    demand(set(final["used_evidence_refs"])<=set(aliases.values()),"Non-current or unknown evidence")
    return {"case_id":case["case_id"], "mode":"local_v3_offline_replay",
            "history_nodes":history,"incoming_nodes":new,"direct":revised,"edges":edges,
            "discovery":[first,last],"support":decisions,"cascade":result,"gate":control,
            "recomputations":answers,"answer":final,"external_actions":0}

def play(case,replies):
    """Reject truncated, shifted, mismatched or extra response tapes."""
    driver=replay(case)
    request=next(driver)
    for i,reply in enumerate(replies):
        try:
            request=driver.send(reply)
        except StopIteration as end:
            demand(i+1==len(replies),"Extra response records")
            return end.value
    raise ValueError("Missing response at "+request["stage"])
