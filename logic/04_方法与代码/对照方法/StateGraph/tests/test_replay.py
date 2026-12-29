"""The callback here is a deterministic fixture limited to a made-up volume example."""
from copy import deepcopy
import json
import pytest
from sg.replay import replay, play
from sg.v3check import _CASE, _OBSERVATIONS, _extraction_fixture
from sg.inputs import stream, digest, encode, inspect_input, as_lines, IDS
from sg.workbench import appendix

def synthetic():
    events=[dict(id=key,text=t) for key,t,*_ in _OBSERVATIONS]
    return dict(case_id=_CASE,history=events[:-1],new_observation=events[-1],query="What is half the new capacity?")

def respond(request):
    key,x=request["stage"],request["input"]
    assert "gold_" not in json.dumps(x)
    if key=="extract":
        _,text,attr,value,basis=next(obs for obs in _OBSERVATIONS if obs[0]==x["observation_id"])
        return _extraction_fixture(text,attr,value,basis)
    if key=="candidates":
        nodes=x["states"]
        if len(nodes)>2:
            return {"pairs":[]}
        return {"pairs":[dict(state_id_a=nodes[0]["state_id"],state_id_b=nodes[1]["state_id"],
                               reason="Half capacity depends on capacity.")]}
    if key=="type":
        by_obs={n["provenance"]["observation_id"]:k for k,n in x["nodes"].items()}
        positive=set(by_obs)=={"initial","derived"}
        return dict(prerequisite=by_obs["initial"] if positive else "NONE",
                    dependent=by_obs["derived"] if positive else "NONE",
                    relation="DERIVED_FROM" if positive else "NONE",
                    confidence=1.0,evidence_refs=["A","B"],reason="Evaluate recorded input.",
                    prerequisite_removed_dependent_loses_support=positive,
                    dependent_removed_prerequisite_loses_support=False)
    if key=="verify":
        return dict(decision="STRICT_DEPENDENCY",direction_supported=True,
                    dependent_if_prerequisite_invalid="FAILS",confidence=1.0,
                    evidence_refs=["P","D"],reason="The stated formula needs capacity.")
    if key=="revise":
        return {"decisions":[dict(incoming_state_id=x["incoming_states"][0]["state_id"],
                  existing_state_ids=[x["existing_states"][0]["state_id"]],relation="UPDATE",
                  transition="MARK_HISTORICAL",scope_text=None,evidence_span=x["new_observation_text"],
                  reason="Capacity changed.",confidence=1.0)]}
    if key=="support":
        return dict(support_ids=[],independence_established=False,fully_supported=False,reason="Value changed.")
    if key=="intent":
        return dict(intent="CURRENT_QUERY",reason="Current capacity.")
    if key=="references":
        return dict(intent="CURRENT_QUERY",requested_ids=[x["nodes"][1]["state_id"]],premise_ids=[],
                    action_ids=[],reason="Asked for derived value.")
    if key=="recompute":
        return dict(status="COMPUTABLE",expression="E1 / 2",input_refs=["E1"],reason="Half capacity.")
    assert key=="answer"
    return dict(answer=x["verified_recomputation_results"][0]["value"],action_decision="NO_ACTION",
                used_evidence_refs=["E1"],replanned_actions=[])

def tape():
    case=synthetic()
    gen=replay(case)
    request=next(gen)
    replies=[]
    seen_update=False
    while True:
        seen_update |= request["input"].get("observation_id")=="update"
        if not seen_update:
            assert "24 liters" not in json.dumps(request)
        if request["stage"] not in {"intent","references","answer"}:
            assert case["query"] not in json.dumps(request)
        replies.append(dict(request_sha256=request["request_sha256"],response=respond(request)))
        try:
            request=gen.send(replies[-1])
        except StopIteration as done:
            assert done.value["answer"]["answer"]=="12"
            assert done.value["external_actions"]==0
            return replies

def test_tape_reproducible():
    records=tape()
    out=play(synthetic(),records)
    assert out["cascade"]["steps"][0]["effect"]=="STALE"
    assert out["recomputations"][0]["value"]=="12"
    assert out["edges"][0]["final_decision"]=="STRICT_DEPENDENCY"

def test_missing_wrong_extra_replies():
    t=tape()
    for bad in (t[:-1],t+t[-1:],t[1:]):
        with pytest.raises(ValueError):
            play(synthetic(),bad)

def test_forged_action_and_stale_evidence():
    for k,v in (("action_decision","EXECUTE"),("used_evidence_refs",["E99"])):
        t=tape()
        t[-1]["response"][k]=v
        with pytest.raises(ValueError):
            play(synthetic(),t)

def test_whitelist_and_future_isolation():
    s=synthetic()
    for bad in (dict(s,gold_answer="irrelevant"),dict(s,query_type="action"),
                dict(s,history=[dict(s["history"][0],gold_field="secret")]),
                dict(s,new_observation=s["history"][0])):
        with pytest.raises(ValueError): next(replay(bad))
    variant=deepcopy(s)
    variant["new_observation"]["text"]="Later correction."
    variant["query"]="Other question?"
    assert next(replay(s))==next(replay(variant))

def test_synthetic_batch_hash_and_coverage():
    rows=[dict(synthetic(),case_id=key) for key in IDS]
    raw=as_lines(rows)
    assert inspect_input(raw,digest(raw))["observation_count"]==150
    for data,h in [(raw,"wrong"),(as_lines(rows[:-1]),digest(as_lines(rows[:-1])))]:
        with pytest.raises(ValueError): inspect_input(data,h)

def test_paper_example():
    out=appendix()
    assert out["blocked_action_ids"]==["S4"]
    assert out["generated_action"] is None
