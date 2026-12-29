"""Read-only independent arithmetic and linkage audit of signed B v1 results. Stdlib only."""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = "FSLR"
LOCK = "c85ecb2a5af85ddc44f4f836c759c95e4959a52a7b9a85c119f8d9c266edc395"
SUM = "passed semantic_pass no_scope no_early_close judges_agree critical calls input output total reason cached retries wall elapsed".split()


def verify(ok, where):
    if not ok:
        raise ValueError(f"独立复算不一致 · {where}")


def load(p):
    return json.loads((ROOT/p).read_bytes(), parse_float=Decimal)


def digest(p):
    return sha256((ROOT/p).read_bytes()).hexdigest()


def receipts(t, m, task, blind, settings):
    p = Path(f"runs/{m}/{t}")
    delivery = load(p/"final.json")
    verify(delivery["handoff"] == blind and (ROOT/p/"handoff.md").read_bytes() == (blind+"\n").encode(), p)
    verify((delivery["method"],delivery["stage"],delivery["month"]) ==
           (m,t,settings["periods"][t-1]), p)
    seen, bill, lengths = set(), Counter(), []
    pages = [load(p/"opening.json")] if m == "R" else []
    calls = sorted((ROOT/p).glob("step*"))
    verify(len(calls) == delivery["steps"] > 0, p)
    for i, step in enumerate(calls, 1):
        verify(step.name == f"step{i:03d}", step)
        text = load(step/"request.json")["messages"][0]["content"]
        verify(text.startswith(task+"\n"), step)
        for page in pages:
            verify(page["text"] in text, step)
            seen.update(tuple(x) for x in page["seen"])
        pages = [load(step/"observation.json")] if (step/"observation.json").exists() else []
        answer, = step.glob("try*/answer.json")
        x = load(answer)["raw"]
        v = x["usage"]
        verify(v["prompt_tokens"]+v["completion_tokens"] == v["total_tokens"], step)
        lengths.append(v["prompt_tokens"])
        bill.update({"input":v["prompt_tokens"], "output":v["completion_tokens"], "total":v["total_tokens"],
                     "reason":v["completion_tokens_details"]["reasoning_tokens"],
                     "cached":v["prompt_tokens_details"]["cached_tokens"],"retries":0})
        for attempt in (*step.glob("try*/transport.json"),answer):
            bill["wall"] += load(attempt)["wall"]
            bill["retries"] += int(attempt != answer)
    verify(not pages and bill == delivery["cost"], p)
    valid = (delivery["status"] == "done" and bool(blind.strip()) and
             bill["total"] <= settings["tokens"] and bill["wall"] <= settings["request_seconds"])
    if valid:
        verify(json.loads(x["choices"][0]["message"]["content"])["handoff"] == blind, p)
    start, end = (datetime.fromisoformat(delivery[k]) for k in ("started","finished"))
    return valid, dict(bill, calls=len(calls), elapsed=Decimal(str((end-start).total_seconds())),
                       max_prompt=max(lengths), files=len({k for k,_ in seen}), lines=len(seen),
                       notes_chars=len(delivery["notes"]), handoff_chars=len(blind))


def verdict(valid, items, critical):
    if not valid or critical:
        return "fail"
    if any(x["semantic"] not in ("ok","unclear") or x["trace"] not in ("supported","unclear")
           for x in items.values()):
        return "fail"
    if any("unclear" in (x["semantic"],x["trace"]) for x in items.values()):
        return "unresolved"
    return "pass"


def derive(end, settings, rubric):
    handoffs, judgments, past = [], [], {}
    for t in range(1, end+1):
        month = settings["periods"][t-1]
        rule = rubric["periods"][month]
        required = set(rule["required"])
        new, keep = set(rule["new"]), set(rule["keep"])
        verify(not (new & keep) and required == new | keep == set(rule["rules"]), month)
        alias = load(f"blind/private/{t}.json")
        docs = load(f"blind/{t}.json")["answers"]
        a,b = [load(f"ratings/{r}/{t}.json") for r in "AB"]
        decision = load(f"ratings/裁定/{t}.json")
        verify(decision["stage"] == t, (t, "裁定期次"))
        edits = decision["decisions"]
        resolved = load(f"qc/resolved{t}.json")
        verify(set(alias) == set(METHODS) and len(docs) == 4 and
               set(alias.values()) == set(a) == set(b) == set(docs), month)
        for method in METHODS:
            tag = alias[method]
            valid, cost = receipts(t, method, rubric["request"], docs[tag], settings)
            meta = dict(stage=t, period=month, method=method, identifier=tag)
            ra, rb = a[tag], b[tag]
            verify(set(ra["items"]) == set(rb["items"]) == required, tag)
            override = edits.pop(tag+".critical", None)
            verify(bool(ra["critical"]) == bool(rb["critical"]) or override, tag)
            critical = (override or ra)["critical"]
            chosen = {}
            for key in rule["required"]:
                role = "initial" if t == 1 else ("keep" if key in rule["keep"] else "update")
                prior = past.get((method,key))
                if role == "keep":
                    verify(prior and prior["stage"] == t-1, (tag,key,"缺前期"))
                ia, ib = ra["items"][key], rb["items"][key]
                agree = {f"agree_{k}":int(ia[k] == ib[k]) for k in ("semantic","trace")}
                over = edits.pop(tag+"."+key, None)
                verify(over or all(agree.values()), (tag,key,"缺分歧裁定"))
                item = chosen[key] = over or ia
                verify(all(g[k] in rubric["values"][k] for g in (ia,ib,item)
                           for k in ("semantic","trace")), (tag,key,"评价词表"))
                ok = int(item["semantic"] == "ok")
                row = dict(meta, role=role, key=key, semantic=item["semantic"], trace=item["trace"],
                           ok=ok, grounded=ok*int(item["trace"] == "supported"),
                           prior_grounded=prior["grounded"] if prior else "",
                           prior_semantic=prior["semantic"] if prior else "",
                           reason=item["why"], **agree)
                judgments.append(row)
                past[method,key] = row
            verify(chosen == resolved["decisions"][tag]["items"] and
                   critical == resolved["decisions"][tag]["critical"], f"{tag} 裁定")
            status = verdict(valid, chosen, critical)
            ratings = [verdict(valid, r["items"], r["critical"]) for r in (ra,rb)]
            def without(label):
                keep = {k:v for k,v in chosen.items() if rule["rules"][k] != label}
                return int(verdict(valid, keep, critical) == "pass")
            semantic = int(valid and not critical and all(x["semantic"]=="ok" for x in chosen.values()))
            handoffs.append(dict(meta, status=status, passed=int(status=="pass"), semantic_pass=semantic,
                                 critical=int(bool(critical)), judges_agree=int(ratings[0]==ratings[1]),
                                 no_scope=without("scope"), no_early_close=without("close_early"), **cost))
        verify(not edits, (t,"未知裁定键",list(edits)))
    return handoffs, judgments


def aggregate(h, j):
    out = {name:sum(x[name] for x in h) for name in SUM}
    out.update(n=len(h),max_prompt=max(x["max_prompt"] for x in h))
    for role in ("all","initial","keep","update"):
        part = [x for x in j if role == "all" or x["role"] == role]
        out[role] = dict(n=len(part), **{k:sum(x[k] for x in part)
                                        for k in ("ok","grounded","agree_semantic","agree_trace")})
    for label, criterion in (("semantic","ok"),("grounded",1)):
        pairs = Counter((x["prior_"+label] == criterion, x[label] == criterion)
                        for x in j if x["role"] == "keep")
        out[label+"_retention"] = dict(eligible=pairs[True,True]+pairs[True,False],
                                      lost=pairs[True,False], already_missing=pairs[False,False]+pairs[False,True],
                                      recovered=pairs[False,True])
    out["categories"] = {k:dict(Counter(x["semantic"]+"/"+x["trace"] for x in j if x["key"]==k))
                         for k in ("scope","stage","review","close","construct")}
    return out


def compare(path, expected, actual):
    if isinstance(expected,dict):
        verify(set(actual)==set(expected), (path,"栏目",set(actual)^set(expected)))
        for k,v in expected.items():
            compare(path+"/"+k,v,actual[k])
    elif isinstance(expected,Decimal):
        verify(expected == Decimal(actual), (path,expected,actual))
    else:
        verify(str(expected) == str(actual), (path,expected,actual))


def recount(n):
    verify(1 <= n <= 5 and digest("protocol.lock.json") == LOCK, "锁定协议")
    for t in range(1,n+1):
        verify((ROOT/f"qc/release{t}.json").is_file(), f"第{t}批尚未签收")
        release = load(f"qc/release{t}.json")
        verify(release["status"]=="verified" and release["stage"]==t, f"第{t}批未签收")
    for t in range(1,n+1):
        for p,h in load(f"qc/release{t}.json")["files"].items():
            verify(digest(p) == h, p)
        # Use only original file digests from the technical audit, not its totals.
        for m, row in load(f"audit/results/批次{t}.json")["methods"].items():
            for p, h in row["files"].items():
                verify(Path(p).is_relative_to(f"runs/{m}/{t}") and digest(p) == h, p)
    settings = load("protocol.lock.json")["settings"]
    for path in ("rubric/key.json", "rubric/验收规则.md", "执行约定.md"):
        verify(settings["files"][str((ROOT/path).relative_to(ROOT.parents[1]))] == digest(path), path)
    rubric = load("rubric/key.json")
    handoffs, judgments = derive(n, settings, rubric)
    results = ROOT/f"results/至第{n}批"
    for name, items in (("handoffs",handoffs), ("judgments",judgments)):
        with (results/f"{name}.csv").open(encoding="utf-8-sig",newline="") as file:
            rows = list(csv.DictReader(file))
        key = lambda row: (int(row["stage"]),row["method"],row.get("key",""))
        verify(len(rows)==len(items)==len({key(r) for r in rows}), (name,"数量或重复"))
        for expected, actual in zip(sorted(items,key=key),sorted(rows,key=key)):
            compare(f"{name}/{key(expected)}", expected,actual)
    groups = {m:aggregate([x for x in handoffs if x["method"]==m],
                          [x for x in judgments if x["method"]==m]) for m in METHODS}
    totals = aggregate(handoffs,judgments)
    compare("summary", dict(stage=n,groups=groups,total=totals),load(results/"summary.json"))
    print("逐组逐期复算通过",n,"期",len(handoffs),"交接",len(judgments),"判断")
    for m,v in [*groups.items(),("总计", totals)]:
        print(m,"通过",v["passed"],"保留",v["keep"]["grounded"],"更新",v["update"]["grounded"],
              "前次有据后丢失",v["grounded_retention"]["lost"],"调用",v["calls"],"词元",v["total"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="签收后离线复算，不改动结果")
    p.add_argument("stage",type=int,choices=range(1,6))
    recount(p.parse_args().stage)
