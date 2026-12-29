"""Local verification only. Use the pinned CPython 3.12 with -ISB."""
import os
from pathlib import Path
import sys

HOME=Path(__file__).resolve().parent
ROOT=HOME.parents[2]
BASE=ROOT/"04_方法与代码/对照方法/StateGraph"
BANK=ROOT/"03_题库与标注"
PRIOR=ROOT/"05_实验记录/SG-ENV-001/原始记录"
INPUT=BANK/"题面/StateChangeBench-v5.jsonl"
ORIGINAL=BANK/"原始材料/StateChangeBench-v5/statechangebench_cases_001_050_v5.jsonl"
MODES=("inputs","alignment","integration","paired","tests")

def isolate(mode):
    if not (sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode and __debug__):
        raise SystemExit("CPython 3.12 -ISB required by the frozen host")
    keep={k:v for k,v in os.environ.items() if k in {"TMPDIR","LANG","LC_ALL","TZ"}}
    os.environ.clear()
    os.environ.update(keep,PATH="/usr/bin:/bin",PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                      OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    permitted={"inputs":INPUT,"alignment":ORIGINAL}.get(mode)
    def audit(event,args):
        if event in {"socket.connect","socket.getaddrinfo","socket.sendto","os.system",
                     "os.posix_spawn","os.exec","subprocess.Popen"}:
            raise RuntimeError("No transport in verification")
        if event=="open" and isinstance(args[0],(str,bytes)):
            path=Path(os.fsdecode(args[0])).resolve()
            if (path.is_relative_to(BANK) and path!=permitted or
                    any(path.is_relative_to(BASE/name) for name in ("freeze","upstream","research_snapshot"))
                    or (path.is_relative_to(BASE/"paper_snapshot") and
                        not path.is_relative_to(BASE/"paper_snapshot/stategraph"))
                    or (path.is_relative_to(ROOT/"05_实验记录") and path not in
                        {PRIOR/"integrity.json",PRIOR/"inputs-final.json"})):
                raise PermissionError("Read outside declared phase: "+str(path))
    sys.addaudithook(audit)
    sys.path[:0]=[str(HOME),str(BASE/"paper_snapshot"),str(BASE),
                  str(BASE/".venv/lib/python3.12/site-packages")]
    for f in (BANK/"答案与解析/StateChangeBench-v5/impact.jsonl",BASE/"freeze/data/benchmarks"/ORIGINAL.name,
              INPUT if mode!="inputs" else ORIGINAL):
        try:sys.audit("open",str(f),"r",0)
        except PermissionError:continue
        raise RuntimeError("Unexpected data access")
    try:sys.audit("socket.connect",None,None)
    except RuntimeError:pass
    else:raise RuntimeError("Missing network guard")

def check(mode):
    import json
    from common import encode, as_lines, demand, digest, check_inputs, g_stages
    from sg.inputs import IDS, SOURCE
    prior=json.loads((PRIOR/"integrity.json").read_bytes())
    for path,expected in prior["local_sha256"].items():
        demand(digest((BASE/path).read_bytes())==expected,"Changed SG file "+path)
    if mode=="inputs":
        from paired import make_protocol
        from g_adapter import admission_status, transport_probe
        raw=SOURCE.read_bytes()
        baseline=json.loads((PRIOR/"inputs-final.json").read_bytes())
        demand(INPUT==SOURCE and digest(raw)==baseline["source_sha256"]==
               (BASE/"source.sha256").read_text().strip(),"Input pin")
        cases=[json.loads(line) for line in raw.splitlines()]
        demand([r["case_id"] for r in cases]==IDS,"Unexpected case IDs")
        comparison=check_inputs(cases,baseline)
        demand(comparison["writes"]==baseline["observation_count"]==256,"Wrong writer count")
        protocol=make_protocol(cases,["preflight"],model={"enabled":False},resources={"requests":0},
                               source_sha256=digest(raw))
        status=admission_status()
        from sg.replay import _extract
        from sg.inputs import stream
        for case,detail in zip(cases,comparison["per_case"],strict=True):
            pins,material_hash=transport_probe(case)
            detail["host_snapshots"]=pins
            detail["restored_g_sha256"]=material_hash
            requests=[]
            for e in stream(case):
                worker=_extract(e)
                try:
                    requests.append(next(worker))
                finally:worker.close()
            demand(all(r["stage"]=="extract" for r in requests) and
                   digest(as_lines(r["input"] for r in requests))==material_hash==detail["sg_sha256"],
                   "G55 materials differ from actual SG extraction payload")
            detail["sg_extract_requests"]=[r["request_sha256"] for r in requests]
        return comparison|dict(history_observations=comparison["writes"]-len(cases),updates=len(cases),
              admission=status,source_sha256=digest(raw),protocol_sha256=digest(encode(protocol)),
              scope="source_transport_only",comparative_stages_run=0,
              g55_material_snapshots=256,sg_extraction_requests=256)
    if mode=="alignment":
        from sg.workbench import ORIGINAL as official, PAPER_SHA
        from sg.gold import make_gold
        from collections import Counter
        raw=ORIGINAL.read_bytes()
        demand(official==ORIGINAL and digest(raw)==PAPER_SHA,"Incorrect v5 annotation file")
        rows=[json.loads(line) for line in raw.splitlines()]
        demand([r["case_id"] for r in rows]==IDS,"Wrong annotation roster")
        visible=[{k:r[k] for k in ("case_id","history","new_observation","query")} for r in rows]
        pin=digest(as_lines(visible))
        demand(pin==(BASE/"source.sha256").read_text().strip(),"Evaluator inputs differ")
        gold=make_gold(rows)
        unused=old=0
        for r in rows:
            hist={x["id"] for x in r["history"]}
            origins=[x["evidence_id"] for x in r["old_states"]]
            demand(len(hist)==len(r["history"]) and len(origins)==len(set(origins)) and
                   set(origins)<=hist and r["new_observation"]["id"] not in hist and
                   all(v["evidence_id"]==r["new_observation"]["id"] for v in r["new_states"]),
                   "Non-unique observation mapping")
            old+=len(origins)
            unused+=len(hist-set(origins))
        positive=[g for g in gold if g["depth"]>0]
        return dict(scope="reference_structure_only",cases=len(rows),old_states=old,unique_old_anchors=old,
            history_observations_without_old_state=unused,positive_depth=len(positive),
            empty_positive=sum(not g["targets"] for g in positive),depth_counts=dict(Counter(x["depth"] for x in gold)),
            source_sha256=pin,reference_sha256=digest(raw),model_calls=0,actual_benchmark_predictions=0)
    if mode=="integration":
        from fixture import integration
        return integration()
    if mode=="paired":
        from paired import synthetic_check
        return synthetic_check()
    import pytest
    raise SystemExit(pytest.main(["-q","-p","no:cacheprovider","--import-mode=importlib",
                                 "--tb=short",str(HOME)]))

if __name__=="__main__":
    if len(sys.argv)!=2 or sys.argv[1] not in MODES:raise SystemExit("Choose one of "+str(MODES))
    mode=sys.argv[1]
    isolate(mode)
    import json
    print(json.dumps(check(mode),sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False))

