"""Post-run descriptive evidence only. Reuses registered scores without rematching."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import json
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT/"05_实验记录/G60-SCB-FIVE-001"


def require(ok):
    if not ok:
        raise ValueError("Inconsistent audit records")


def read(name):
    return json.loads((RUN/name).read_bytes())


def checks(rows):
    # Flag INDEPENDENT candidates failing at least one property of the guard.
    # Multiple proposals do not imply multiple rejections, or identify the first one.
    # Use only when the actual native error is that specific guard.
    req = {e["stage"]:e["raw"]["input"] for e in rows if e["event"]=="request"}
    stage = {e["call"]:e["stage"] for e in rows if e["event"]=="request"}
    res = {stage[e["call"]]:e["output"] for e in rows if e["event"]=="decoded"}
    prior = {x["target"]:x for x in req["forward"]["dependencies"]}
    claims = {x["id"]:x for x in req["check"]["targets"]}
    reverse = {x["target"]:x for x in res["reverse"]["checks"]}
    direct = {x["target"]:x for x in res["forward"]["changes"]}
    for item in res["check"]["findings"]:
        if item["result"]!="INDEPENDENT":
            continue
        k = item["target"]
        rev = reverse[k]
        missing = []
        if k not in prior: missing.append("no_prior_binding")
        elif prior[k]["formula"]: missing.append("has_formula")
        if rev["parents"]: missing.append("named_parents")
        if rev["direct"]: missing.append("reverse_direct")
        if rev["finding"]!="HOLDS": missing.append("reverse_"+rev["finding"])
        if item["old_quote"]!=claims[k]["quote"]: missing.append("short_quote")
        if k in direct and not rev["direct"]:
            continue
        if missing:
            yield k+"="+",".join(missing)


def structure(deps):
    # g60/graph.py:evaluate merges all non-singleton alternatives in the edge control.
    shapes = [[len(r) for r in b["routes"]] for b in deps]
    return dict(bindings=len(deps),strong_links=sum(sum(s) for s in shapes),
                weak_links=sum(len(b["weak"]) for b in deps),
                any_conjunction=any(any(n>1 for n in s) for s in shapes),
                any_alternative=any(len(s)>1 for s in shapes),
                alternative_conjunctions=any(sum(n>1 for n in s)>1 for s in shapes))


def main(token):
    require(hashlib.sha256((RUN/"seal.json").read_bytes()).hexdigest()==token)
    sealed = read("seal.json")
    score, ledger = read("assessment.json"), read("accounting.json")
    require(score["seal"]==token==ledger["seal"] and sealed["stopped"] is None)
    info = {}
    csv_rows = []
    by_case = defaultdict(dict)
    opportunity = {}
    for method,cov in score["coverage"].items():
        stats = ledger["methods"][method]
        ok = {d["case_id"]:d for d in cov["detail"]}
        bad = {f["case_id"]:f for f in cov["failures"]}
        require(len(ok)==cov["aligned"] and len(ok)+len(bad)==50 and not (ok.keys()&bad.keys()))
        why, steps, ranks, all_calls = Counter(),Counter(),Counter(),Counter()
        issues = defaultdict(list)
        examples = {}
        for r in sealed["receipts"]:
            if r["method"]!=method: continue
            name, cid, cost = r["path"],r["case_id"],r["metrics"]
            data = (RUN/"ledgers"/name).read_bytes()
            require(hashlib.sha256(data).hexdigest()==r["sha256"])
            rows = list(map(json.loads,data.splitlines()))
            calls = [x for x in rows if x["event"]=="request"]
            for s in set(x["stage"] for x in calls): all_calls[s]+=1
            rk = [x for x in rows if x["event"]=="rank"]
            ranks["all"]+=len(rk)
            ranks["has_candidates"]+=sum(bool(x["pool"]) for x in rk)
            ranks["cases_with_candidates"]+=int(any(x["pool"] for x in rk))
            ranks["multiple_candidates"]+=sum(len(x["pool"])>1 for x in rk)
            failed = [x for x in rows if x["event"]=="failure"]
            orig = failed[0] if failed else {}
            reason = orig.get("reason","")
            stage = orig.get("stage","")
            if failed:
                steps[stage]+=1
                why[reason]+=1
                examples.setdefault(reason,cid)
                if reason=="independent warrant not established":
                    issues[cid].extend(checks(rows))
            d,f = ok.get(cid,{}),bad.get(cid,{})
            require(bool(failed)==(f.get("stage")=="execution"))
            if method=="g60":
                old = [e for e in calls if e["stage"]=="forward"]
                record = {"aligned":bool(d), "prediction":r["prediction"] is not None}
                if old:
                    record["before"]=structure(old[0]["raw"]["input"]["dependencies"])
                if r["prediction"] is not None:
                    trace = next(e["details"]["trace"] for e in rows if e["event"]=="native")
                    record["after"]=structure(trace["reviewed_graph"]["dependencies"])
                    record["edit_count"]=len(trace["edits"])
                    record["changed_invalidated"]=trace["forward"]["invalidated"]!=trace["final"]["invalidated"]
                    record["unresolved"]=len(trace["unresolved"])
                opportunity[cid]=record
            by_case[cid][method]=(r["prediction"],stage,reason,
                 [x["key"] for x in calls],[x["output"] for x in rows if x["event"]=="decoded"])
            line=dict(case_id=cid,method=method,depth=d.get("bucket",f.get("depth")),
                      prediction=int(r["prediction"] is not None),aligned=int(cid in ok),
                      outcome=f.get("stage","aligned"),error=f.get("code",""),
                      last_stage=r["stage"],reason=reason,log="ledgers/"+name,
                      source_missing="|".join(f.get("missing_sources",[])),
                      source_extra="|".join(f.get("extra_sources",[])),
                      source_duplicate="|".join(f.get("duplicate_sources",[])),
                      calls=cost.get("calls",0),billed=cost.get("billed",0),reuse=cost.get("shared",0),
                      nominal_tokens=cost.get("nominal_tokens",0),nominal_nusd=cost.get("nominal_nusd",0),
                      net_nusd=cost.get("net_nusd",0),rank_nonempty=sum(bool(x["pool"]) for x in rk))
            for key in ("targets","tp","fp","fn","preserved","over","exact_downstream_set"):
                line[key]=d.get(key,"")
            csv_rows.append(line)
        require(sum(steps.values())==50-stats["predictions"])
        require(ranks["has_candidates"]==stats["rankings_with_candidates"])
        info[method] = dict(predictions=stats["predictions"],aligned=len(ok),outcomes=cov["failure_counts"],
            execution_failure_stage=steps,reason=why,first_example=examples,requested_in_cases=all_calls,
            independent_candidates=dict(issues),ranking=ranks,
            observed={k:sum(d[k] for d in ok.values()) for k in ("tp","fp","fn","over","targets","preserved")},
            all_f1_bounds=score["bounds"][method]["all_f1"],
            max_single_case={k:max(x[k] for x in csv_rows if x["method"]==method)
                             for k in ("calls","nominal_tokens","nominal_nusd")})
    pair = Counter()
    for cid, data in by_case.items():
        a,b = data["g60"],data["edge_cascade"]
        pair.update(dict(same_all_requests=int(a[3]==b[3]),same_all_decoded=int(a[4]==b[4]),
                         same_failure=int(bool(a[1]) and a[1:3]==b[1:3]),
                         both_predictions=int(bool(a[0] and b[0])),
                         identical_prediction=int(bool(a[0]) and a[0]==b[0]),
                         same_invalidated=int(bool(a[0] and b[0]) and
                                              set(a[0]["invalidated"])==set(b[0]["invalidated"]))))
    require(len(csv_rows)==len(set((x["case_id"],x["method"]) for x in csv_rows))==250)
    with (RUN/"逐题核对.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=csv_rows[0].keys())
        writer.writeheader()
        writer.writerows(sorted(csv_rows,key=lambda x:(x["case_id"],x["method"])))
    with (RUN/"diagnostics.json").open("x",encoding="utf-8") as f:
        json.dump(dict(seal=token,methods=info,graph_pair=pair,g60_structure=opportunity,changes_scores=False),
                  f,ensure_ascii=False,indent=2,sort_keys=True)
        f.write("\n")


if __name__=="__main__":
    main(sys.argv[1])

