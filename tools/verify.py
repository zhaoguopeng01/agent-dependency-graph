"""Public readout. Standard library only. Never import experiment runtimes or call providers."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "history/长程任务续作研究/05_动态知识维护/关系网主线"
RUNS = ROOT / "logic/05_实验记录"
FIVE = RUNS / "G60-SCB-FIVE-001"
SOLO = RUNS / "G55-SCB-SOLO-001"
REVIEWS = ROOT / "logic/06_证据与结论/分析与复核"
ATTR = REVIEWS / "G60-SCB-FIVE-001-归因复核"
ARMS = ["g60", "cup_cascade", "stategraph", "full_context", "edge_cascade"]


def check(test, what):
    if not test:
        raise ValueError(what)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t" if path.suffix == ".tsv" else ","))


def files():
    catalog = table(ROOT / "evidence/inventory.tsv")
    names = set()
    for item in catalog:
        name = item["path"]
        p = ROOT / name
        check(name not in names and p.resolve() == p and
              p.resolve().is_relative_to(ROOT) and p.is_file(), name)
        data = p.read_bytes()
        check(len(data) == int(item["bytes"]) and
              hashlib.sha256(data).hexdigest() == item["public_sha256"], name)
        if p.suffix in (".json", ".jsonl", ".ndjson"):
            for line in ([data] if p.suffix == ".json" else data.splitlines()):
                if line.strip():
                    try:
                        json.loads(line, object_pairs_hook=unique)
                    except ValueError as exc:
                        raise ValueError(f"{name}: {exc}") from exc
        names.add(name)
    actual = {q.relative_to(ROOT).as_posix() for directory in ("history","logic")
              for q in (ROOT/directory).rglob("*") if q.is_file() and q.name != ".DS_Store"
              and "__pycache__" not in q.parts}
    check(names == actual and len(names)==15225, "unexpected inventory coverage")
    print("Archive checksums verified", len(names))


def handoff():
    comparison = read(GRAPH / "G5_5_实际任务验证_v1/logs/comparison6.json")
    t = comparison["totals"]
    phases = comparison["stages"]
    check([v["phase"] for v in phases] == list(range(1, 7)), "six phases")
    for k in ("G", "R", "rows", "declared", "referred", "author", "action", "basis",
              "change_found", "explicit_change", "same_action", "same_both", "reviewed"):
        check(sum(v.get(k, 0) for v in phases) == t[k], k)
    check(t["G"] == t["action"] + t["basis"] + t["author"] == 1185648 and
          t["R"] == 261621, "token accounting")
    independent = GRAPH / "G5_5_实际任务验证_v1/supervision"
    cost = read(independent/"08_cost.json")
    support = read(independent/"08_audit.json")["reference"]
    check([s["files"] for s in phases] == [23,44,57,72,86,90], "source timeline")
    check(all(t[m] == cost[m]["requested_tokens"] for m in ("G","R")), "independent cost")
    check(support["exact_origins"]==741 and all(t[k]==v for k,v in support.items() if k!="exact_origins"),
          "independent review counts")
    check([t[k] for k in ("reviewed","explicit_change","change_found","extra_change","deferred",
                          "same_action","same_both","rows","referred")] == [251,17,17,10,3,238,225,360,1062],
          "six-stage report")
    methods = read(GRAPH/"G5_独立局部验证_v1/summary.json")["combined"]["methods"]
    check([methods[k]["miss"] for k in ("direct","G5","journal","content")] == [19,0,0,0],
          "seven-project comparison")
    replay = GRAPH / "G5_5_运行纠偏_v1/results"
    rows = read(replay / "six.json")
    audit = read(replay / "audit.json")
    check(len(rows) == 6 and len(audit["by_stage"]) == 5, "replay phases")
    totals = audit["total"]
    for k in ("labels_changed", "labels_refresh", "labels_rule", "stable_in_review", "deferred"):
        check(sum(x["counts"][k] for x in audit["by_stage"]) == totals[k], k)
    for mode in ("all_rows", "materials"):
        for metric in ("input", "rows"):
            recomputed = sum(v[mode][role][metric] for v in rows[1:] for role in ("action", "basis"))
            check(recomputed == totals[f"{mode}_{metric}"], mode + metric)
    check([totals[k] for k in ("all_rows_rows","materials_rows","stable_in_review","deferred",
                                "labels_changed","labels_rule","labels_refresh")] == [475,385,138,45,17,1,50],
          "replay review scope")
    registry = read(GRAPH/"登记快照_v31.json")
    original = read(GRAPH/"登记快照_v30.json")
    check([original[x] for x in ("期数","G交付","R交付","重做答卷")] == [6,6,6,0], "v30 delivery")
    check(registry["模型新交付"]==registry["新增模型调用"]==0 and not registry["当前准入综合优势项目"], "v31 scope")
    old, new = totals["all_rows_input"], totals["materials_input"]
    check((old, new) == (672974, 620003), "review inputs")
    check(read(replay / "acceptance.json")["superiority"] is None, "unsupported conclusion")
    print(f"G5.5 visible tokens G/R = {t['G']}/{t['R']} ({t['G']/t['R']:.3f}x). "
          f"Replay review input only {old} -> {new} ({(new/old-1)*100:.2f}%).")


def solo():
    rows = table(REVIEWS / "G55-SCB-SOLO-001-归因复核/逐题覆盖.csv")
    kinds = Counter(x["纳入口径"] for x in rows)
    check(len({x["题号"] for x in rows}) == len(rows) == 50, "solo cases")
    recount = read(SOLO / "recount.json")
    total = 0
    for name in ("strict", "native", "explicit_text"):
        total += kinds[name]
        check(total == recount[name]["all"]["aligned"], name)
    diag = read(SOLO / "offline-assessment.json")["scores"]["explicit_text"]["aligned_diagnostics"]
    check((kinds["strict"], kinds["native"], kinds["explicit_text"]) == (4, 5, 16), "solo cumulative coverage")
    stats = recount["explicit_text"]["all"]
    check((stats["tp"], stats["fn"]) == (9, 16), "diagnostic targets")
    print(f"G5.5 SCB same 50 cases, cumulative 4 / 9 / 25. Diagnostic subset only, "
          f"Impact-F1 {diag['all_f1']:.1f}%, missed {stats['fn']}/25.")


def ledger(case, method):
    path = FIVE / "ledgers" / f"{case}-{method}.jsonl"
    events = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    check(events[0]["case_id"] == case and events[0]["method"] == method and
          events[-1]["event"] == "finish" and
          all(z["row"] == j+1 and z["seq"] == j for j,z in enumerate(events)), str(path))
    return events


def five():
    rows = table(FIVE / "逐题核对.csv")
    ledger_index = {}
    scores = read(FIVE / "assessment.json")
    check(scores["eligible"] is False and scores["scores"] == {}, "full ranking must be absent")
    cases = {f"SCB_{i:03}" for i in range(1, 51)}
    check(len(rows) == 250 and {(x["case_id"],x["method"]) for x in rows} ==
          {(c, arm) for c in cases for arm in ARMS}, "case/method grid")
    counts = Counter()
    for x in rows:
        key = (x["case_id"], x["method"])
        ev = ledger(*key)
        ledger_index[key] = ev
        counted = Counter(z["event"] for z in ev)
        counts.update(counted)
        check((counted["request"],counted["received"],counted["reuse"],counted["native"]) ==
              tuple(int(x[f]) for f in ("calls","billed","reuse","prediction")), key)
        check((x["outcome"] == "aligned") == (x["aligned"] == "1"), key)
    cost = read(FIVE / "accounting.json")["total"]
    check(counts["request"] == counts["received"] + counts["reuse"] == cost["calls"] == 3512,
          "logical calls")
    check(counts["received"] == cost["billed"] == 3267, "billed calls")
    check(sum(int(x["net_nusd"]) for x in rows) == cost["net_nusd"] == 15457156750, "net budget")
    groups = {}
    print("SCB coverage            attempted stopped returned rejected aligned hit/target")
    for method in ARMS:
        arm = [x for x in rows if x["method"] == method]
        aligned = [x for x in arm if x["aligned"] == "1"]
        cover = scores["coverage"][method]
        groups[method] = {x["case_id"] for x in aligned}
        check(groups[method] == {x["case_id"] for x in cover["detail"]}, method)
        for field in ("tp", "fp", "fn", "targets", "preserved", "over"):
            check(sum(int(x[field]) for x in aligned) ==
                  sum(x[field] for x in cover["detail"]), (method, field))
        n = sum(int(x["prediction"]) for x in arm)
        h, t = [sum(int(x[k]) for x in aligned) for k in ("tp","targets")]
        print(f"{method:24s} {len(arm):5d} {50-n:8d} {n:8d} {n-len(aligned):8d} "
              f"{len(aligned):7d} {h:4d}/{t}")
    check(sum(map(len,groups.values())) == 40 and len(set.union(*groups.values())) == 29 and
          not set.intersection(*groups.values()) and scores["common"]["cases"] == 0, "paired coverage")
    check([len(groups["g60"] & groups[a]) for a in ARMS[1:]] == [0,2,1,4], "G pairs")
    print("Common across five arms 0. No full score or ranking. Estimated net USD",
          cost["net_nusd"] / 1e9)
    pairs, predictions, direct, propagated = 0,0,0,0
    for c in sorted(cases):
        g,e = [ledger_index[c,arm] for arm in ("g60","edge_cascade")]
        for stage in ("request","decoded"):
            a,b = [[v["content_sha256"] for v in ev if v["event"] == stage] for ev in (g,e)]
            check(a == b and len(a)==sum(v["event"]=="request" for v in g), (stage,c))
            if stage == "request":
                pairs += len(a)
        check(g[-1].get("prediction") == e[-1].get("prediction") and
              ("prediction" in g[-1]) == any(v["event"]=="native" for v in g), ("output",c))
        for event in g:
            if event["event"] != "native":
                continue
            predictions += 1
            final = event["final"]
            lost = set(final["invalidated"])
            direct += len(lost & set(final["direct_ids"]))
            propagated += len(lost - set(final["direct_ids"]))
    check((pairs, predictions, direct, propagated) == (245,12,9,0), "propagation trace")
    before = [d["before"] for d in read(FIVE / "diagnostics.json")["g60_structure"].values() if "before" in d]
    check(len(before)==26 and not any(v["alternative_conjunctions"] for v in before), "history topology")
    attr = table(ATTR / "250题次取证.csv")
    check(len(attr)==250 and sum(x["去向"]=="历史写入" for x in attr if x["方法"]=="G6.0")==24,
          "write stops")
    peers = [v for (c,m),ev in ledger_index.items() if m in ("stategraph","cup_cascade")
             for v in ev if v["event"]=="native"]
    check(len(peers)==15 and all(v["edge_count"]==0 for v in peers), "baseline outputs")
    downstream = table(ATTR / "52项下游追踪.csv")
    nominated = [x for x in downstream if x["反查同向提名"] and not x["历史同向路线"]]
    check(len(downstream)==52 and len(nominated)==6 and all(x["距根"]=="1" for x in nominated),
          "additional nominations")
    check([x["题号"] for x in downstream if x["本轮正式该项"]=="漏改"] ==
          ["SCB_019","SCB_019","SCB_035","SCB_035"],"aligned misses")
    print("G6 vs edge control", pairs, "matching request pairs. Final direct / propagated",
          direct, "/", propagated, ". Additional reverse nominations", len(nominated))


def b_trials():
    root = GRAPH.parent
    snap = read(root / "B_第三批_准备_v1/checks/independent_logs.json")["snapshots"]
    counts = {k:len(v["files"]) for k,v in snap.items()}
    check(counts == {"3d0d5d2":6, "7c24bc0":28, "ca81d64":108, "d700b87":8}, "snapshot file keys")
    trial = read(root / "B_第三批_执行_v1/reports/T5-contrast.json")["contrast"]["trial"]
    for group in ("old", "new"):
        g = trial[group]
        rows = list(g["data"].values())
        check(len(rows) == g["stats"]["n"] == 6, group)
        losses = [v["loss"] for v in rows]
        for x,y in [(statistics.mean(losses), g["stats"]["mean"]),
                    (statistics.stdev(losses), g["stats"]["sample_sd"]),
                    (statistics.mean(v["time_ms"] for v in rows), g["mean_ms"])]:
            check(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-10), (group,x,y))
    print("B trial file keys", counts, "T5 matched both six-record summaries.")


def diagnostic55():
    d = read(SOLO / "offline-assessment.json")["scores"]["explicit_text"]["aligned_diagnostics"]
    folder = REVIEWS / "G55-SCB-SOLO-001-归因复核"
    rows = table(folder / "逐题覆盖.csv")
    check({r["题号"] for r in rows if r["纳入口径"] != "未纳入"} ==
          {r["case_id"] for r in d["detail"]}, "G5.5 readable set")
    check(len(d["detail"]) == 25, "G5.5 diagnostic rows")
    scores = []
    for depth,n in zip(("D0","D1","D2","D3+"), (6,7,7,5)):
        group = [x for x in d["detail"] if x["bucket"] == depth]
        totals = d["by_depth"][depth]
        check(len(group) == totals["cases"] == n, depth)
        tp, fp, fn = (sum(len(x[k+"_ids"]) for x in group) for k in ("tp","fp","fn"))
        check([tp,fp,fn] == [totals[k] for k in ("tp","fp","fn")], depth)
        if depth != "D0":
            f1 = 200*tp / (2*tp + fp + fn)
            check(math.isclose(f1, totals["f1"]), depth)
            scores.append((n, f1))
    score = sum(n*v for n,v in scores) / sum(n for n,v in scores)
    check(math.isclose(score, d["all_f1"]) and round(score,1)==35.7, "G5.5 weighted F1")
    check([sum(len(x[k+"_ids"]) for x in d["detail"]) for k in ("tp","fp","fn","over")]
          == [9,2,16,2], "G5.5 targets")
    check(Counter(r["正文逐字一致"] for r in table(folder/"历史写入.csv")) ==
          {"是":174, "否":4, "":28}, "copy")
    deps = [r for r in table(folder/"参考依赖核对.csv")
            if r["前提草稿可见"] == r["下游历史有后续记录"] == "是"]
    check((len(deps), sum(x["登记前提草稿"]=="是" for x in deps),
           sum(x["登记前提原件"]=="是" for x in deps)) == (69,0,1), "dependency evidence")
    check(Counter(r["独立依据调更新"] for r in rows) == {"否":27, "是":10, "":13}, "basis review")
    print("G5.5 diagnostic F1 weighted by 7, 7, 5 positive-depth cases:", round(score,4))


def attribution():
    names = {"G6.0":"g60", "CUPMem+C":"cup_cascade", "StateGraph":"stategraph",
             "全文":"full_context", "逐边":"edge_cascade"}
    rows = table(ATTR/"250题次取证.csv")
    grid = {(v["case_id"], v["method"]):v for v in table(FIVE/"逐题核对.csv")}
    check(len(grid) == len(rows) == 250 and set(grid) ==
          {(v["题号"], names[v["方法"]]) for v in rows}, "audit grid")
    for r in rows:
        other = grid[r["题号"], names[r["方法"]]]
        for a,b in [("正式对齐","aligned"),("预测","prediction"),("逻辑请求","calls"),
                    ("实发","billed"),("共享","reuse"),("实发折后纳美元","net_nusd")]:
            check(r[a] == other[b], (r["题号"],r["方法"],a))
    check(Counter(r["阶段"] for r in rows) == {"历史":101,"更新后":149},"update coverage")
    check(Counter(r["error"] for r in grid.values()) ==
          {"validation":157,"ambiguous_source":4,"budget":1,"duplicate_source":43,
           "incomplete_alignment":5,"":40}, "failure codes")
    g = [r for r in rows if r["方法"]=="G6.0"]
    check(Counter(r["最后调用"] for r in g if r["预测"]=="0") ==
          {"write":24,"forward":2,"reverse":1,"check":11}, "G stops")
    check(sum(r["去向"]=="直接修订键" and r["方法"]=="StateGraph" for r in rows)==18, "StateGraph")
    check(sum(int(r["向量非空"]) for r in table(ATTR/"两种对照100题次.csv"))==517, "vector calls")
    reviews = table(ATTR/"58项旧文核查.csv")
    check(len(reviews)==58 and len(table(ATTR/"全文组87个对齐旧项.csv"))==87, "diagnostic rows")
    targets = table(ATTR/"52项下游追踪.csv")
    need = {r["题号"] for r in targets}
    aligned = {r["case_id"] for r in grid.values() if r["aligned"]=="1"}
    check((len(need),len(aligned),len(need & aligned))==(29,29,16), "distinct sets of 29")
    print("Cases with targets / any alignment / intersection:", len(need), len(aligned), len(need & aligned))
    available = [r for r in targets if r["所在题去向"]!="未完成历史"]
    check((len(available), sum(bool(r["历史同向路线"]) for r in available),
           sum(bool(r["反查同向提名"]) for r in available),
           sum(bool(r["历史同向路线"] and r["反查同向提名"]) for r in available)) == (25,11,16,10),
          "retrieved source pairs")
    misses = {(r["题号"],r["目标来源节点"]) for r in targets if r["本轮正式该项"]=="漏改"}
    skipped = {(r["题号"],r["目标"]) for r in reviews if r["静态复核"]=="有前向动作，无反查直接动作，跳过"}
    check(misses == {(c,k) for c in ("SCB_019","SCB_035") for k in ("c2","c3")}
          and misses <= skipped, "four misses and recorded arbitration")
    for c,k in misses:
        native = next(v for v in ledger(c,"g60") if v["event"]=="native")
        check(k in native["unresolved"] and native["final"]["statuses"][k]=="UNCERTAIN", (c,k))
    print("G6.0: 101 stopped before the update request, 149 reached it. Four aligned misses match the static audit.")


def check_predictions(reference):
    """Reconstruct the archived decisions. Do not change a label or create a missing prediction."""
    rows = table(FIVE/"逐题核对.csv")
    grid = {(r["case_id"], r["method"]):r for r in rows}
    exported = table(ROOT/"evidence/predictions.tsv")
    observed = {}
    for r in exported:
        key = (r["case_id"],r["method"])
        seq = observed.setdefault(key,[])
        check(len(seq)+1 == int(r["position"]) and r["invalidated"] in ("0","1")
              and r["source"] in {"E1","E2","E3","E4","E5","E6"}
              and r["status"] in {"CURRENT","HISTORICAL","UNCERTAIN","STALE","DOWNWEIGHT","NEEDS_RECOMPUTE"},
              ("projection",key))
        seq.append((r["source"],r["status"],r["invalidated"]=="1"))
    check(len(exported)==447 and len(observed)==88 and set(observed)==
          {k for k,v in grid.items() if v["prediction"]=="1"}, "88 returned predictions")
    check(hashlib.sha256((ROOT/"evidence/predictions.tsv").read_bytes()).hexdigest() ==
          "69f8c2aaa758fea580f35806a81a901b57779d25d1c85e7f051d000d7075ef74", "public prediction projection digest")
    report = read(FIVE/"assessment.json")
    detail = {}
    failed = {}
    sets = {}
    for method,group in report["coverage"].items():
        for x in group["detail"]:
            detail[x["case_id"], method] = x
        for x in group["failures"]:
            failed[x["case_id"], method] = x
        sets[method] = {x["case_id"] for x in group["detail"]}
    check(len(detail)==40 and len(failed)==210 and not detail.keys() & failed.keys()
          and detail.keys() | failed.keys() == grid.keys(), "250 outcomes")
    for k,fail in failed.items():
        check((fail["code"],fail["stage"])==(grid[k]["error"],grid[k]["outcome"]), ("failure",k))
    check(len(report["pairs"])==10, "pair count")
    for pair, saved in report["pairs"].items():
        a,b = pair.split("__")
        check(set(saved["case_ids"]) == sets[a] & sets[b], pair)
    for key,values in observed.items():
        row = grid[key]
        src = [v[0] for v in values]
        check((len(set(src))!=len(src)) == (row["error"]=="duplicate_source"), ("source count",key))
        if key in detail:
            d = detail[key]
            expected = [(m["source"],d["statuses"][m["state"]],m["state"] in d["invalidated"])
                        for m in d["mapping"]]
            check(sorted(values)==sorted(expected), ("state projection",key))
            for k in ("tp","fp","fn","over","targets","preserved"):
                check(int(row[k])==d[k], (key,k))
            for k in ("tp","fp","fn","over"):
                check(len(set(d[k+"_ids"]))==d[k], (key,k))
            check(d["tp"]+d["fn"]==d["targets"], ("target denominator",key))
    print("447 node decisions in 88 returned predictions. Matched 40 aligned outputs and all ten pair intersections.")
    if reference is None:
        print("No external v5 file supplied. Independent checks against the reference were skipped.")
        return
    pin = "77d9c6c90e01a5bc5c1838d64cf523bd828c9a88c6f13711586409b976f60725"
    check(reference.is_file() and reference.stat().st_size < 100_000_000, "expected a local v5 file")
    raw = reference.read_bytes()
    check(hashlib.sha256(raw).hexdigest()==report["reference_sha256"]==pin, "unexpected v5 digest")
    cases = {x["case_id"]:x for x in map(json.loads,raw.splitlines())}
    check(len(cases)==50 and set(cases)=={k[0] for k in grid}, "v5 roster")
    check([sum(len(g[k]) for g in cases.values()) for k in
           ("history","old_states","gold_propagated_invalidated_states","gold_keep_states")] ==
          [206,205,52,99], "v5 denominators")
    check(sum(g["depth_stratum"]!="D0" and not g["gold_propagated_invalidated_states"]
              for g in cases.values())==11, "empty positive-depth cases")
    gold_targets = {(c,s) for c,g in cases.items() for s in g["gold_propagated_invalidated_states"]}
    check(gold_targets == {(x["题号"],x["目标"]) for x in table(ATTR/"52项下游追踪.csv")}, "target identities")
    for key,values in observed.items():
        g = cases[key[0]]
        by_source = {v["evidence_id"]:v["state_id"] for v in g["old_states"]}
        check(len(by_source)==len(g["old_states"]), "nonunique reference evidence")
        ids = [src for src,status,flag in values]
        # The original scorer checks duplicates before checking a missing or extra source.
        reason = ("duplicate_source" if len(set(ids))!=len(ids) else
                  "incomplete_alignment" if set(ids)!=set(by_source) else "")
        check(reason==grid[key]["error"], ("v5 alignment",key))
        if reason:
            continue
        d = detail[key]
        statuses = {by_source[src]:status for src,status,flag in values}
        invalid = {by_source[src] for src,status,flag in values if flag}
        roots = {v["old_state_id"] for v in g["root_revisions"]}
        keep = set(g["gold_keep_states"])
        targets = set(g["gold_propagated_invalidated_states"])
        predicted = invalid-roots
        over = (invalid | {s for s in roots if statuses[s] in ("STALE","NEEDS_RECOMPUTE")}) & keep
        check(statuses == d["statuses"] and invalid == set(d["invalidated"]) and
              roots == set(d["root_ids"]) and len(keep)==d["preserved"]
              and g["depth_stratum"].replace("3_PLUS","3+")==d["bucket"], ("v5 mapping",key))
        for field,s in [("tp",predicted & targets),("fp",predicted-targets),("fn",targets-predicted),("over",over)]:
            check(s==set(d[field+"_ids"]), ("v5",key,field))
    print("External v5 verified. Recomputed 88 source matches and all 40 sets of aligned decisions. No ranking.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", action="store_true", help="verify inventory and structured records")
    parser.add_argument("--reference", type=Path, help="optional local StateChangeBench v5 JSONL with a pinned digest")
    args = parser.parse_args()
    if args.files:
        files()
    b_trials()
    handoff()
    solo()
    diagnostic55()
    five()
    attribution()
    check_predictions(args.reference)
