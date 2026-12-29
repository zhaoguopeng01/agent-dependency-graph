"""Three-event artificial volume example. Fixed callbacks for transport tests only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from importlib.util import module_from_spec, spec_from_file_location

from common import HERE, SG, ROOT, digest, encode, demand, project_sg, by_source
from g_adapter import native, admission_status, ENTRY_SHA
from paired import make_protocol, seal_native, evaluate_synthetic
from sg.replay import play
from sg_adapter import native as sg_native

PRIOR=ROOT/"05_实验记录/SG-ENV-001/原始记录"

def example():
    path=SG/"tests/test_replay.py"
    recorded=json.loads((PRIOR/"integrity.json").read_bytes())["local_sha256"]
    demand(digest(path.read_bytes())==recorded["tests/test_replay.py"],"Unknown SG fixture")
    spec=spec_from_file_location("local_sg_synthetic",path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def use(i,*paths):
    return dict(first=i,last=i,purpose="internal",action="assess",
                origins=[dict(path=p,first=1,last=1) for p in paths])

def read_fixture(packet,key):
    """All language decisions are hard-coded for this example, never used on SCB."""
    demand(packet["case_id"]=="LOCAL_VOLUME_FIXTURE","Wrong fixture")
    role,t=packet["role"],packet["step"]
    src,work=f"inputs/{t:04d}.md","work/claims-0001.md"
    start=packet["start"]
    files={p:k for k,(p,_,kind,_) in start["sources"].items() if kind=="current"}
    if not packet["turns"]:
        return dict(request_sha256=key,read=[["full",k] for k in files.values()])
    if role=="action":
        result=[dict(id=i["id"],status="keep" if t==2 else "change",
                cite=[files["inputs/0001.md" if t==2 else src]],
                reason="Capacity still stands." if t==2 else "Capacity changed.")
                for i in start["items"]]
    elif role=="basis":
        result={i["id"]:dict(mode="stable") for i in start["items"]}
    elif t==1:
        result=dict(text="Orchid capacity is 18 liters.",uses=[use(1,src)])
    elif t==2:
        result=dict(text="Half of Orchid capacity is 9 liters.",uses=[use(1,src,work)])
    else:
        outputs=[dict(path=p,line=1,status="HISTORICAL" if p==work else "STALE",invalidated=True)
                 for p in start["drafts"]]
        result=dict(text="\n".join(json.dumps(o) for o in outputs),
                    uses=[use(i,o["path"],src) for i,o in enumerate(outputs,1)])
    return dict(request_sha256=key,result=result)

def _reference(case):
    return case|dict(benchmark_version="StateChangeBench-v5",depth_stratum="D1",
        gold_topology=dict(root_state_id="r",structural_depth=1,stratum="D1"),
        old_states=[dict(state_id="r",evidence_id="initial"),dict(state_id="x",evidence_id="derived")],
        new_states=[dict(state_id="n",evidence_id="update")],
        root_revisions=[dict(old_state_id="r",new_state_id="n",effect="invalidate")],
        gold_direct_invalidated_states=["r"],gold_propagated_invalidated_states=["x"],
        gold_invalidated_states=["r","x"],gold_keep_states=[],gold_uncertain_states=[],
        gold_downweighted_states=[],gold_scoped_override_states=[],
        gold_status_after=dict(r="historical",x="stale"),
        dependency_edges=[dict(edge_id="e",prerequisite="r",dependent="x",relation="DERIVED_FROM",strength="STRICT")],
        gold_propagation=[dict(state_id="r",depth=0,effect="historical"),
            dict(state_id="x",depth=1,effect="stale",via_prerequisite="r",relation="DERIVED_FROM")])

def integration():
    f=example()
    case=f.synthetic()
    protocol=make_protocol([case],["local"],model={"enabled":False},resources={"requests":0})
    g=native(case,"local",read_fixture,component=True)
    tape=f.tape()
    sg=play(case,tape)
    iterator=iter(tape)
    cutoff=sg_native(case,"local",lambda req,key:next(iterator))
    demand(all(sg[k]==v for k,v in cutoff["native"].items()),"Diverged from full SG replay")
    demand(cutoff["query_sha256"]==g["query_sha256"] and
           {r["stage"] for r in cutoff["transcript_hashes"]}.isdisjoint(
               {"intent","references","recompute","answer"}),"Different cutoff")
    a,b=g["prediction"],cutoff["prediction"]
    demand(by_source(a)==by_source(b)=={"initial":("HISTORICAL",True),"derived":("STALE",True)},
           "Unexpected lifecycle projection")
    demand(len(g["stages"])==3 and g["stages"][1]["trace"]["called"]["basis"]==["d1"] and
           set(g["stages"][2]["trace"]["called"]["action"])=={"d1","d2"},"Missing native reviews")
    common=[HERE/"common.py",HERE/"paired.py",HERE/"fixture.py",PRIOR/"integrity.json"]
    versions={m:digest(encode([digest(p.read_bytes()) for p in common+extra])) for m,extra in
              [("G5.5",[HERE/"g_adapter.py"]),("StateGraph",[SG/"sg/replay.py",HERE/"sg_adapter.py"])]}
    with TemporaryDirectory() as tmp:
        batch=Path(tmp)/"pair"
        receipts=seal_native(batch,protocol,versions,{"G5.5":[g],"StateGraph":[cutoff]})
        assessed=evaluate_synthetic(batch,protocol,versions,receipts,lambda:[_reference(case)])
        scores=assessed["scores"]
        demand(scores and scores["G5.5"]==scores["StateGraph"] and
               scores["G5.5"]["by_depth"]["D1"]["tp"]==1,"Misaligned synthetic readout")
    return dict(scope="synthetic_callback_test_only",admission=admission_status(),entry=ENTRY_SHA,
                model_calls=0,actual_benchmark_predictions=0,g=g,sg_prediction=b,
                sg_prefix=cutoff["transcript_hashes"],sg_tape_sha256=digest(encode(tape)),sg_cascade=sg["cascade"],
                protocol=protocol,versions=versions,receipts=receipts,aligned=not assessed["alignment_errors"],
                identical_fixture_counts=True)

