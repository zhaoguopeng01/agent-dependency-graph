"""Only fabricated records. Even cases whose semantics are hard-coded must pass the native hosts."""
from copy import deepcopy
import json
import pytest
from common import SG, HERE, status_row, by_source, project_sg, g_stages, digest, encode
from fixture import example, integration, read_fixture
from g_adapter import native, admission_status, EMPTY, transport_probe
from sg.replay import play, cas
from sg_adapter import native as run_sg

@pytest.fixture
def sample():
    return example().synthetic()

def run(case,reader=read_fixture):
    return native(case,"unit",reader,component=True)

def test_whole_native_pair():
    r=integration()
    assert r["aligned"] and r["identical_fixture_counts"]
    stages=r["g"]["stages"]
    assert all(not s["trace"]["comparative"] and not s["trace"]["authorizations"] for s in stages)
    focus=stages[-1]["trace"]["route"]["focus"]
    assert "downstream" in focus["d2"] and "no-scope-contract" in focus["d1"]
    assert stages[-1]["trace"]["called"]["basis"]==[]
    assert len(set(s["seal"] for s in stages))==3
    assert all(not s["inspection"]["errors"] for s in stages)
    assert [r["action"] for r in r["g"]["review_to_report"]]==["change","change"]

def test_native_registry_stops_before_callbacks(sample):
    assert admission_status()["registered"] is False
    with pytest.raises(ValueError,match="unregistered task"):
        native(sample,"unit",lambda *_:pytest.fail("No real execution"))
    with pytest.raises(ValueError,match="synthetic"):
        run(sample|{"case_id":"FOREIGN"})

def test_native_plain_transport(sample):
    from sg.inputs import as_lines,stream
    pins,material=transport_probe(sample)
    assert len(pins)==3 and material==digest(as_lines(stream(sample)))

def test_sg_unchanged_prefix():
    file=(SG/"sg/replay.py").read_text()
    body=file[file.index("def replay(case):"):file.index('    query=case["query"]')]
    adapted=(HERE/"sg_adapter.py").read_text()
    assert adapted[adapted.index("def replay(case):"):adapted.index('    return {"case_id":case')]==body

def test_both_query_blind_and_historical_prefix_unchanged(sample):
    other=deepcopy(sample)
    other["query"]="UNRELEASED_FOLLOW_UP?"
    a,b=run(sample),run(other)
    assert a["transcript_hashes"]==b["transcript_hashes"] and a["query_sha256"]!=b["query_sha256"]
    f=example()
    def tape(case):
        def reader(req,k):
            assert case["query"] not in json.dumps(req)
            return dict(request_sha256=k,response=f.respond(req))
        return run_sg(case,"unit",reader)
    sa,sb=tape(sample),tape(other)
    assert sa["transcript_hashes"]==sb["transcript_hashes"]
    assert sa["prediction"]==sb["prediction"] and sa["query_sha256"]!=sb["query_sha256"]
    other["new_observation"]["text"]="HIDDEN_FUTURE_CAPACITY_36"
    other["new_observation"]["id"]="LATER_SOURCE"
    class ReachedUpdate(Exception):pass
    before=[]
    def reader(packet,key):
        if packet["step"]==3:raise ReachedUpdate
        assert all(x not in json.dumps(packet) for x in ("UNRELEASED_FOLLOW_UP","HIDDEN_FUTURE","LATER_SOURCE",
                                                        "gold_","old_states","depth_stratum"))
        before.append(key)
        return read_fixture(packet,key)
    with pytest.raises(ReachedUpdate):run(other,reader)
    assert before==[r["request"] for r in a["transcript_hashes"] if r["stage"]<3]
    before.clear()
    def sg_reader(req,key):
        if req["input"].get("observation_id")=="LATER_SOURCE":raise ReachedUpdate
        assert "HIDDEN_FUTURE" not in json.dumps(req)
        before.append(key)
        return dict(request_sha256=key,response=f.respond(req))
    with pytest.raises(ReachedUpdate):run_sg(other,"unit",sg_reader)
    assert before and before==[r["request"] for r in sa["transcript_hashes"][:len(before)]]

def test_denies_hidden_fields_and_duplicate_observations(sample):
    extras=[sample|{"old_states":[]},sample|{"depth":2},
            sample|{"history":[sample["history"][0]|{"label":"x"}]},
            sample|{"new_observation":sample["history"][0]}]
    for bad in extras:
        with pytest.raises(ValueError):list(g_stages(bad))
        with pytest.raises(ValueError):run_sg(bad,"unit",lambda *_:pytest.fail("Unexpected request"))

def test_g_only_native_tools_and_separate_basis(sample):
    def reader(p,k):
        assert k==digest(encode(p)) and "graph" not in p["start"]
        if p["role"]=="basis":
            assert all(x not in json.dumps(p) for x in ("Capacity still stands.","advice","queues"))
        return read_fixture(p,k)
    log=run(sample,reader)["transcript_hashes"]
    assert {x["role"] for x in log}=={"action","basis","author"}

def test_mismatched_replies_neither_side(sample):
    bad=lambda *args:{"request_sha256":"0"*64,"response":{}}
    with pytest.raises(ValueError,match="mismatched"):run(sample,bad)
    with pytest.raises(ValueError,match="Unbound"):run_sg(sample,"unit",bad)

@pytest.mark.parametrize("fault",["unchecked_citation","swap_anchor","duplicate_field","missing_result",
                                  "wrong_origin","missing_basis","unread","invalid_action"])
def test_invalid_native_exchanges_not_silently_repaired(sample,fault):
    def reader(p,k):
        rep=read_fixture(p,k)
        if fault=="unread" and p["step"]==1 and not p["turns"]:
            return read_fixture(p|{"turns":[True]},k)
        if "result" not in rep:return rep
        r=rep["result"]
        if p["step"]==2:
            if p["role"]=="basis" and fault=="missing_basis":rep["result"]={}
            if p["role"]=="author" and fault=="wrong_origin":
                r["uses"][0]["origins"][0]["path"]="inputs/0001.md"
        if p["step"]==3 and p["role"]=="action":
            if fault=="unchecked_citation":r[0]["cite"]=["UNOPENED"]
            if fault=="invalid_action":r[0]["status"]="delete"
        if p["step"]==3 and p["role"]=="author":
            if fault=="swap_anchor":r["uses"].reverse(); r["uses"][0]["origins"]=r["uses"][1]["origins"]
            if fault=="duplicate_field":r["text"]=r["text"].replace('{"path"','{"path":"extra","path"',1)
            if fault=="missing_result":
                r["text"]=r["text"].splitlines()[0]
                r["uses"]=r["uses"][:1]
        return rep
    with pytest.raises(ValueError):run(sample,reader)

def test_no_assertion_requires_explicit_history_answer(sample):
    sample["history"][1]["text"]="Intermission."
    def reader(p,k):
        reply=read_fixture(p,k)
        if p["role"]=="author" and "result" in reply:
            r=reply["result"]
            if p["step"]==2:
                r["text"]=EMPTY
                r["uses"][0]["origins"]=r["uses"][0]["origins"][:1]
            if p["step"]==3:
                r["text"]=r["text"].splitlines()[0]
                r["uses"]=r["uses"][:1]
        return reply
    r=run(sample,reader)
    assert r["stages"][1]["record"]==EMPTY
    assert len(r["stages"][2]["trace"]["called"]["action"])==2
    assert by_source(r["prediction"])=={"initial":("HISTORICAL",True)}

def test_replacement_and_uncertainty_never_imply_invalidation(sample):
    sample["history"][0]["text"]="Permit A authorizes shipping."
    sample["history"][1]["text"]="Permit B independently authorizes shipping for now."
    sample["new_observation"]["text"]="A is withdrawn. B is under review."
    def reader(p,k):
        rep=read_fixture(p,k)
        if "result" not in rep:return rep
        role,t=p["role"],p["step"]
        if role=="author" and t<3:
            rep["result"]["text"]="Shipping authorized." if t==1 else "B may be used."
            rep["result"]["uses"][0]["origins"]=rep["result"]["uses"][0]["origins"][:1]
        if t<3:return rep
        paths={x[0]:i for i,x in p["start"]["sources"].items() if x[2]=="current"}
        cite=[paths["inputs/0003.md"],paths["inputs/0002.md"]]
        if role=="action":
            rep["result"]=[dict(id="d1",status="replace",cite=cite,reason="B still independently suffices."),
                           dict(id="d2",status="uncertain",cite=cite,reason="Review pending.")]
        if role=="basis":
            assert [i["id"] for i in p["start"]["items"]]==["d1"]
            rep["result"]=dict(d1=dict(mode="replace",cite=cite,reason="B remains in force."))
        if role=="author":
            out=rep["result"]
            out["text"]="\n".join(json.dumps(json.loads(s)|dict(status=v,invalidated=False))
                         for s,v in zip(out["text"].splitlines(),("CURRENT","UNCERTAIN"),strict=True))
            for u in out["uses"]:u["origins"].append(dict(path="inputs/0002.md",first=1,last=1))
        return rep
    r=run(sample,reader)
    assert r["stages"][-1]["trace"]["status"]=={"d1":["replace","replace"],"d2":["uncertain","uncertain"]}
    assert by_source(r["prediction"])=={"initial":("CURRENT",False),"derived":("UNCERTAIN",False)}

@pytest.mark.parametrize("transition,weak,first,second",[
    ("RECOMPUTE",False,("UNCERTAIN",False),("UNCERTAIN",False)),
    ("MARK_HISTORICAL",True,("HISTORICAL",True),("DOWNWEIGHT",False)),
    ("MARK_STALE",False,("STALE",True),("STALE",True)),
    ("MARK_UNCERTAIN",False,("UNCERTAIN",False),("UNCERTAIN",False)),
])
def test_sg_original_invalidation_set_exact(sample,transition,weak,first,second):
    f=example()
    raw=play(sample,f.tape())
    raw["direct"]["decisions"][0]["transition"]=transition
    if weak:raw["edges"][0]["final_decision"]="WEAK_DEPENDENCY"
    raw["cascade"]=cas.propagate(raw["history_nodes"]+raw["incoming_nodes"],raw["direct"],raw["edges"],
                                 {"assessments":raw["support"]})
    row=project_sg(sample,"unit",raw)
    assert by_source(row)=={"initial":first,"derived":second}
    assert set(row["invalidated"])==set(raw["cascade"]["invalidated_state_ids"])
    if weak:assert raw["cascade"]["needs_recompute"]

def test_ambiguous_anchor_and_ingress_rejected(sample):
    first=("a","initial","CURRENT",False)
    for bad in [("b","initial","CURRENT",False),("b","update","STALE",True),
                ("b","derived","STALE",False),("a","derived","CURRENT",False)]:
        with pytest.raises(ValueError):status_row(sample,"unit",[first,bad])


def test_native_records_must_match_protocol_on_both_sides(sample,tmp_path):
    from paired import seal_native, make_protocol, PairError
    protocol=make_protocol([sample],["unit"],model={"enabled":False},resources={"requests":0})
    g=run(sample)
    it=iter(example().tape())
    sg=run_sg(sample,"unit",lambda *_:next(it))
    outputs={"G5.5":[g],"StateGraph":[sg]}
    versions={m:digest(encode(m)) for m in outputs}
    for m in outputs:
        for field,val in (("event_sha256",list(reversed(g["event_sha256"]))),
                          ("method","unbound"),("query_sha256","f"*64),("external_actions",1)):
            wrong=deepcopy(outputs)
            wrong[m][0][field]=val
            with pytest.raises(PairError,match="actual_transport_mismatch"):
                seal_native(tmp_path/"reject",protocol,versions,wrong)
            assert not (tmp_path/"reject").exists()
    seal_native(tmp_path/"ok",protocol,versions,outputs)
