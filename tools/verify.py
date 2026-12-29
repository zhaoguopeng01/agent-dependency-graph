"""Public readout. Standard library only. Never import experiment runtimes or call providers."""
import argparse
import csv
import hashlib
import json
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


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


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
        names.add(name)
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
    check(sum(int(x["net_nusd"]) for x in rows) == cost["net_nusd"], "net budget")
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
    print("Common across five arms 0. No full score or ranking. Net metered USD",
          cost["net_nusd"] / 1e9)
    pairs, predictions, direct, propagated = 0,0,0,0
    for c in sorted(cases):
        g,e = [ledger_index[c,arm] for arm in ("g60","edge_cascade")]
        for stage in ("request","decoded"):
            a,b = [[v["content_sha256"] for v in ev if v["event"] == stage] for ev in (g,e)]
            check(a == b, (stage,c))
            if stage == "request":
                pairs += len(a)
        check(g[-1].get("prediction") == e[-1].get("prediction"), ("output",c))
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


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--files", action="store_true", help="also hash the public archive")
    if args.parse_args().files:
        files()
    handoff()
    solo()
    five()
