"""Phase-separated reproduction utilities. All operations are local."""
from collections import Counter
from importlib import util, metadata
from pathlib import Path
import json
import platform
import sys

from .inputs import BASE, BANK, SOURCE, IDS, digest, encode, as_lines, demand, validate_source

SETTINGS = json.loads((BASE/"settings.json").read_text())
PAPER_SHA = "77d9c6c90e01a5bc5c1838d64cf523bd828c9a88c6f13711586409b976f60725"
NAME = "statechangebench_cases_001_050_v5.jsonl"
RELEASE = BASE/"freeze/data/benchmarks"/NAME
ORIGINAL = BANK/"原始材料/StateChangeBench-v5"/NAME
GOLD = BANK/"答案与解析/StateChangeBench-v5/impact.jsonl"
ANNOTATIONS = GOLD.with_name("annotations.jsonl")
MANIFEST = BANK/"划分清单/StateChangeBench-v5.json"
# This file is the only input pin made available to the preflight worker.
INPUT_PIN = BASE/"source.sha256"

def frozen_helpers():
    path = BASE/"freeze/evaluation_protocol/agent_memory_comparison_common.py"
    spec=util.spec_from_file_location("frozen_scb_common",path)
    helper=util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper

def fixed_write(path, data, create):
    if not path.exists() and create:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    demand(path.read_bytes()==data,"Mismatch, refusing to replace "+str(path))

def revisions():
    from importlib import import_module
    matched={}
    root=BASE/"paper_snapshot/stategraph/state"
    for p in sorted(root.glob("*_v3.py"))+[root/"canonical_state.py"]:
        other=BASE/"research_snapshot/stategraph/state"/p.name
        demand(p.read_bytes()==other.read_bytes(),"Divergent module "+p.name)
        m=import_module("stategraph.state."+p.stem)
        demand(Path(m.__file__).resolve()==p.resolve(),"Module shadowing: "+p.name)
        matched[p.name]=digest(p.read_bytes())
    demand(len(matched)==10,"Expected canonical state and nine v3 modules")
    return matched

def verify_env():
    demand(sys.version_info[:2]==(3,12),"Use CPython 3.12")
    demand(SETTINGS["model_access"] is False and SETTINGS["network"] is False,"Offline only")
    wheels={digest(f.read_bytes()) for f in (BASE/".cache/wheels").glob("*.whl")}
    pinned={}
    for line in (BASE/"requirements.lock").read_text().splitlines():
        if not line.strip() or line.startswith("#"):continue
        nv,h=line.split(" --hash=sha256:")
        name,ver=nv.split("==")
        demand(metadata.version(name)==ver and h in wheels,"Dependency mismatch: "+name)
        pinned[name]=ver
    return {"python":platform.python_version(),"machine":platform.machine(),"macOS":platform.mac_ver()[0],
            "dependencies":pinned,"dependency_lock":digest((BASE/"requirements.lock").read_bytes()),
            "same_modules_sha256":revisions(),"inference_model":None,"network":False}

def materialize(create=False):
    from .gold import make_gold
    raw=RELEASE.read_bytes()
    demand(digest(raw)==PAPER_SHA==SETTINGS["paper_gold_sha256"],"Wrong annotation release")
    rows=[json.loads(s) for s in raw.splitlines()]
    demand([r["case_id"] for r in rows]==IDS,"Check 50 cases and order")
    helpers=frozen_helpers()
    public=[helpers.statechangebench_runtime_case(r) for r in rows]
    for original,filtered in zip(rows,public):
        validate_source(filtered)
        demand(all(filtered[k]==original[k] for k in filtered),"Unexpected input transform")
    evaluator=[{k:v for k,v in r.items() if k=="case_id" or k not in src}
               for r,src in zip(rows,public)]
    gold=make_gold(rows)
    depth=Counter(x["depth"] for x in gold)
    demand(depth=={0:10,1:15,2:15,3:10},"Unexpected v5 depth strata")
    files={ORIGINAL:raw,SOURCE:as_lines(public),ANNOTATIONS:as_lines(evaluator),GOLD:as_lines(gold)}
    for path,data in files.items():
        fixed_write(path,data,create)
    fixed_write(INPUT_PIN,(digest(files[SOURCE])+"\n").encode(),create)
    stats={"n":len(rows),"structural_depth_counts":{str(k):v for k,v in sorted(depth.items())},
           "n_impact_strata":sum(d>0 for d in (x["depth"] for x in gold)),
           "nonempty_downstream_cases":sum(bool(x["targets"]) for x in gold),
           "nonempty_by_depth":dict(Counter(str(x["depth"]) for x in gold if x["targets"])),
           "n_action_consequence":sum(r["gold_behavior"]["action_consequence"] for r in rows),
           "hard_negative_tag_count":sum(len(r["hard_negative_types"]) for r in rows),
           "cases_with_hard_negative_tag":sum(bool(r["hard_negative_types"]) for r in rows),
           "history_items":sum(len(r["history"]) for r in rows),
           "fields":{field:sum(len(g[field]) for g in gold)
                     for field in ("states","roots","direct_roots","targets","preserved","edges","strict_pairs")}}
    manifest={"dataset":"StateChangeBench-v5","ids":IDS,"scope":"full 50, no resampling",
              "source_repo":SETTINGS["sources"]["freeze"],"paper":SETTINGS["paper"],
              "paper_sha256":PAPER_SHA,"development_exposure":["SCB_006"],
              "other_exposure":"Programmatic schema and aggregate checks for all cases. Early preview set stored separately.",
              "statistics":stats,"sha256":{str(k.relative_to(BANK)):digest(v) for k,v in files.items()}}
    fixed_write(MANIFEST,encode(manifest)+b"\n",create)
    return manifest

def source_check():
    from .inputs import inspect_input
    from .replay import replay
    # In this independent worker the input bank is readable only through the source-only file.
    def guard(event,args):
        if event!="open" or not args or not isinstance(args[0],(bytes,str)):return
        path=Path(args[0] if isinstance(args[0],str) else args[0].decode()).resolve()
        if (path.is_relative_to(BANK) and path!=SOURCE.resolve()) or any(
                path.is_relative_to(BASE/name) for name in ("freeze","research_snapshot","upstream")):
            raise PermissionError("Labels and original materials are not available at runtime")
    sys.addaudithook(guard)
    for restricted in (ORIGINAL,GOLD,RELEASE,MANIFEST):
        try:
            sys.audit("open",str(restricted),"r",0)
        except PermissionError:
            continue
        raise RuntimeError("Runtime file guard is inactive")
    raw=SOURCE.read_bytes()
    report=inspect_input(raw,INPUT_PIN.read_text().strip())
    for line, row in zip(raw.splitlines(),report["per_case"],strict=True):
        worker=replay(json.loads(line))
        try:
            first=next(worker)
            demand(first["stage"]=="extract" and first["input"]["case_id"]==row["case_id"],
                   "Bad first request")
            row["first_request_sha256"]=first["request_sha256"]
        finally:
            worker.close()
    report["label_guard_probes"]=4
    report["stopped_at"]="first extraction request; no response supplied"
    return report

def diagnose():
    from stategraph.state.stateframe import materialize_frame,resolve_change,ChangeOperation
    from stategraph.state.change_authorization import DeterministicLocalChangeAuthorizationJudge
    from stategraph.tests.stateframe_fixtures import candidate,registry
    reg=registry()
    base=materialize_frame(candidate("Vale likes fennel.",subject="Vale",predicate="likes",
                                     value="fennel"),reg)
    results=[]
    for text in ("Fennel is no longer a preference of Vale.","Vale no longer likes Fennel."):
        item=candidate(text,subject="Vale",predicate="likes",value="Fennel",seq=1,
                       operation="REMOVE",polarity="NEGATED")
        permission=DeterministicLocalChangeAuthorizationJudge().judge(
            item,(base,),base.cardinality,ChangeOperation.REMOVE)
        result=resolve_change((base,),item,reg)
        results.append(dict(local_decision=permission.value,status=result.status,reason=result.reason))
    return {"upstream_test":"test_grounded_negative_member_postcondition",
            "original_then_direct_wording":results}

def appendix():
    """Manually supplied dependencies from paper D.1. No dataset file is opened."""
    from .cascade import propagate
    edges=[dict(src="S"+str(i),dst="S"+str(i+1),relation=rel,strength="STRICT")
           for i,rel in enumerate(["DEPENDS_ON","DERIVED_FROM","AFFECTS_ACTION"],1)]
    states={f"S{i}":"CURRENT" for i in range(1,6)}
    states["S1"]="STALE"
    replay=propagate(states,["S1"],edges,[],query=dict(intent="ACTION_REQUEST",
                 requested_ids=[],premise_ids=["S1"],action_ids=["S4"]))
    gate=replay["gate"]
    demand(replay["invalidated"]==["S1","S2","S3","S4"] and replay["statuses"]["S5"]=="CURRENT"
           and [e["depth"] for e in replay["trace"]]==[1,2,3],"D.1 cascade mismatch")
    demand(gate["original_action_execution_allowed"] is False and
           "REVISE_PLAN" in gate["allowed_action_decisions"],"Unexpected action policy")
    return {"case_id":"SCB_006","mode":"Appendix D.1 supplied dependencies and root, no model",
            "excluded_from_independent_evidence":True,"input_edges":edges,"statuses":replay["statuses"],
            "trace":replay["trace"],"blocked_action_ids":gate["blocked_original_action_ids"],
            "allowed_decisions":gate["allowed_action_decisions"],"generated_action":None}

def offline_check():
    from .v3check import run_check
    facts=run_check()
    demand(facts["passed"],"Synthetic transaction failure")
    helper=frozen_helpers()
    limits=SETTINGS["paper_reference_only"]
    cfg={"context":{"max_items":limits["answer_max_items"],"max_characters":limits["context_characters"]}}
    demand(len(helper.bounded_context(["x"]*11,cfg)[0])==10,"Answer item cap mismatch")
    demand(helper.bounded_context(["x"*63999,"yz"],cfg)[0][-1]=="y","Answer char cap mismatch")
    return {"environment":verify_env(),"data":materialize(False),"model_calls":0,
            "v3_synthetic":facts,"appendix":appendix(),"answer_helper_caps":[10,64000],
            "missing_from_code_release":["streaming_v3.py","paper run manifest and per-run predictions"],
            "paper_scores_reproduced":False}

def run(command,args):
    if args:
        raise SystemExit("This offline command takes no additional arguments")
    actions={"prepare":lambda:materialize(True),"inputs":source_check,"check":offline_check,
             "appendix":appendix,"env":verify_env,"diagnose":diagnose}
    if command not in actions:
        raise SystemExit("Offline only. Choose prepare, check, inputs, appendix, diagnose, env or tests.")
    print(json.dumps(actions[command](),ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False))
