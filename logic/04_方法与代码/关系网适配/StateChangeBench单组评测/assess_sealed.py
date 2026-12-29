"""Offline only. Never imports a real prediction driver from the single-run launcher."""
from pathlib import Path
import json,sys
from collections import Counter
BASE=Path(__file__).resolve().parent
sys.path[:0]=[str(BASE),str(BASE.parent/"StateChangeBench正式评测")]
import scb
scb.setup("score",None)
from sg.inputs import IDS,encode,digest,as_lines,demand
from sg.workbench import ORIGINAL,PAPER_SHA
from sg.gold import make_gold
from solo_metrics import assess
from evaluation import pinned,versions,write,registered

LOC=scb.LAB/"G55-SCB-SOLO-001"
SOURCE=LOC/"原始记录"

def check_seals(readout):
    for phase,field in [("G55-only","first_seal"),("native-continuation","continuation_seal")]:
        folder=SOURCE/phase
        seal=json.loads(pinned(folder/"seal.json",readout[field]))
        plan=json.loads((folder/"plan.json").read_bytes())
        demand(digest(encode(plan))==seal["plan_sha256"] and [x["case_id"] for x in seal["rows"]]==IDS,
               "Source or plan mismatch")
        demand(seal["method"]==plan["method"]=="G5.5" and seal["run_id"]==readout["run_id"],
               "Unapproved method or round")
        for row in seal["rows"]:pinned(folder/(row["case_id"]+".jsonl"),row["ledger_sha256"])
    demand(readout["metrics_sha256"]==digest((BASE/"solo_metrics.py").read_bytes()) and
           readout["construction_sha256"]==digest((BASE/"readout.py").read_bytes()),"Readout implementation drift")
    demand(len(readout["logs"])==50 and [m["case_id"] for m in readout["logs"]]==IDS and
           set(readout["views"])=={"strict","native","explicit_text"},"Incomplete coverage record")
    seen={}
    for layer in ("strict","native","explicit_text"):
        rows=readout["views"][layer]
        new={row["case_id"]:row for row in rows}
        demand(len(new)==len(rows) and all(new.get(k)==v for k,v in seen.items()),"Changed previous answer")
        seen=new

def main(pin):
    payload=json.loads(pinned(SOURCE/"sealed_readout.json",pin))
    versions()
    check_seals(payload)
    cases=registered()
    # First reference read. All manifests, method and both response sets are sealed above.
    rows=[json.loads(s) for s in pinned(ORIGINAL,PAPER_SHA).splitlines()]
    demand([{k:r[k] for k in ("case_id","history","new_observation","query")} for r in rows]==cases,
           "Wrong reference roster")
    gold={g["case_id"]:g for g in make_gold(rows)}
    panels={}
    for name,pred in payload["views"].items():
        panel=assess(rows,pred,payload["run_id"])
        details=panel["scores"] or panel["aligned_diagnostics"]
        resolved=[] if not details else details["detail"]
        panel["counts_by_target"]=dict(aligned_with_targets=sum(bool(gold[x["case_id"]]["targets"]) for x in resolved),
            aligned_positive_depth=sum(x["depth"]>0 for x in resolved),
            exact_impact_set=sum(not x["fp_ids"] and not x["fn_ids"] for x in resolved),
            nonempty_target_exact=sum(bool(gold[x["case_id"]]["targets"]) and not x["fp_ids"] and not x["fn_ids"] for x in resolved),
            known_tp=sum(len(x["tp_ids"]) for x in resolved),known_fp=sum(len(x["fp_ids"]) for x in resolved),
            known_fn=sum(len(x["fn_ids"]) for x in resolved))
        panels[name]=panel
    logs=payload["logs"]
    summary=dict(strict_outcomes=dict(Counter(x["first"] for x in logs)),
        retained_outcomes=dict(Counter(x["native"] for x in logs)),
        text_outcomes=dict(Counter(x.get("diagnostic_failure","parsed") for x in logs)),
        rejected_review_opinions=dict(Counter(d["native_reason"] for x in logs for d in x["rejected"])),
        cases_with_rejected_reviews=sum(bool(x["rejected"]) for x in logs),
        continued_cases=sum(x["new_requests"]>0 for x in logs),
        syntactic_variants=sum(bool(x.get("syntax_diagnostic")) for x in logs),
        report_inspected=sum(bool(x.get("at_report")) for x in logs))
    expenses={k:payload["primary_cost"][k]+payload["incremental_cost"][k] for k in payload["primary_cost"]}
    demand(not expenses["unconfirmed_nusd"] and not expenses["reasoning_tokens"] and expenses["logical"]==
           payload["confirmed_original_prompts"],"Unknown charges or missing requests")
    expenses["estimated_usd_after_cache"]=(expenses["list_nusd"]-1575*expenses["cached_tokens"])/1e9
    probe=json.loads((SOURCE/"generation.json").read_bytes())
    expenses["probe_list_usd"]=probe["usage"]["list_nusd"]/1e9
    refs=json.loads((BASE/"paper_reference.json").read_bytes())
    outside=[]
    for m in refs["methods"]:
        matches={}
        for name,panel in panels.items():
            if panel["complete"]:
                matches[name]=dict(actual_difference_pp=panel["scores"]["all_f1"]-m["all_f1"])
            else:
                bounds=panel["bounds"]["all_f1"]
                matches[name]="overlap" if bounds["lower"]<=m["all_f1"]<=bounds["upper"] else (
                    "below" if bounds["upper"]<m["all_f1"] else "above")
        outside.append(dict(paper_method=m["method"],all_f1=m["all_f1"],scope="context_only",relations=matches))
    result=dict(run=payload["run_id"],sealed_readout_sha256=pin,source_sha256=PAPER_SHA,
            code_sha256=digest(Path(__file__).read_bytes()),summary=summary,expenses=expenses,
            scores=panels,paper_reference=outside,independent_replication=False)
    path=LOC/"offline-assessment.json"
    if path.exists():
        demand(json.loads(path.read_bytes())==result,"Refusing to overwrite earlier results")
    else:write(path,result)
    print(json.dumps(dict(summary=summary,expenses=expenses),ensure_ascii=False))
    for name,p in panels.items():
        a=p["scores"] or p["aligned_diagnostics"]
        print(name,p["coverage"]["aligned"],p["counts_by_target"],"subset",(a and a["all_f1"]),
              "bounds",[(k,p["bounds"][k]) for k in ("all_f1","over_inv","under_inv")] if p["bounds"] else None)

if __name__=="__main__":main(sys.argv[1])
