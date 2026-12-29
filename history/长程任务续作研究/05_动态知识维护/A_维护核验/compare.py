"""Descriptive controls on exactly the same input. No model or inference."""
from collections import Counter
from itertools import product
from replay import OUT, batch_records, check_scope, read, require, save

SCOPE = ("S", "T", "all")
TYPES = ("tokens", "wall", "fields")
KEYS = [scope + "." + kind for scope, kind in product(SCOPE, TYPES)]


def add_one(counts, batch):
    """Ordinary sums, no dependency or version mechanism."""
    for x in batch:
        case, arm = x.run.split("/")
        require(x.value is not None, "本对照只定义于记录齐全的开发资料")
        for label in (case[0], "all"):
            metric = label + "." + x.metric
            if arm[0] != "M":
                counts[metric, "B"] += x.value
            if arm[0] != "B":
                counts[metric, "M"] += x.value
    return {key: (counts[key,"B"], counts[key,"M"]) for key in KEYS}


def full(history):
    """Rebuild from all available rows, one visit to each record in the prefix."""
    data = {key: [0,0] for key in KEYS}
    for arrival in history:
        for x in arrival:
            for domain in ["all", x.run[:1]]:
                sums = data[domain + "." + x.metric]
                if x.run.endswith("I0"):
                    sums[0] += x.value
                    sums[1] += x.value
                else:
                    sums[int(x.run[4] == "M")] += x.value
    return {key:tuple(value) for key, value in data.items()}


def relation(pair):
    b, m = pair
    return "多" if m > b else "少" if m < b else "相同"


def compare(out=OUT):
    manifest = check_scope()
    chain = None
    history, prior, cumulative = [], None, Counter()
    changes, incorrect, case_rows = [], [], []
    stats = {name: Counter() for name in ("last_valid", "latest_batch", "sum", "rebuild", "maintain")}
    source_sizes, records, encoded, trace_members = [], [], [], 0
    for t in range(1,7):
        rows, refs, chain = batch_records(t, chain, manifest)
        history.append(rows)
        records.append(len(refs))
        source_sizes.append(len(rows))
        path = out/f"批次{t}.json"
        encoded.append(path.stat().st_size)
        actual = read(path)
        require(actual["through"] == t and actual["signature"] == chain and actual["new"] == refs,
                f"第{t}批来源不一致")
        states = actual["state"]
        require(set(states) == set(KEYS), "状态总数或类别")
        current = full(history)
        batch_only = add_one(Counter(), rows)
        methods = {
            "last_valid": (prior if prior is not None else current),
            "latest_batch": batch_only,
            "sum": add_one(cumulative, rows),
            "rebuild": current,
            "maintain": {key: (v["B"], v["M"]) for key, v in states.items()}
        }
        for key in KEYS:
            gold = relation(current[key])
            old = None if prior is None else relation(prior[key])
            kind = ("新增" if old is None else "修订方向" if gold != old else "保持方向")
            view = states[key]
            require(view["direction"] == gold and view["change"] == kind, (t,key,kind))
            require(view["status"] == "可用" and not view["issues"], (t,key,"完整性"))
            require(methods["maintain"][key] == current[key] == methods["sum"][key], (t,key,"累计"))
            trace_members += len(view["trace"])
            if kind == "修订方向":
                changes.append(dict(through=t, key=key, prior=old, current=gold))
            case_rows.append(dict(through=t, key=key, B=current[key][0], M=current[key][1],
                                  direction=gold, previous=old, latest=relation(batch_only[key]),
                                  change=kind, support=view["source_count"]))
            for route, output in methods.items():
                status = stats[route]
                pred = relation(output[key])
                status["items"] += 1
                status["direction_ok"] += int(pred == gold)
                status["both_totals_ok"] += int(output[key] == current[key])
                if t > 1:
                    label = "changed" if old != gold else "stable"
                    status[label] += 1
                    status[label+"_ok"] += int(pred == gold)
                if pred != gold:
                    incorrect.append(dict(through=t, key=key, method=route, predicted=pred, correct=gold))
        prior = current
    return dict(states=case_rows, changes=changes, errors=incorrect, results=stats,
                accounting=dict(core_run_records=sum(records),
                                rebuilt_visits=sum(sum(records[:i]) for i in range(1,len(records)+1)),
                                append_visits=sum(records), input_cells=sum(source_sizes),
                                snapshot_bytes=encoded, trace_members_written=trace_members),
                interpretation="先看过结果的开发回放。方向判断与累计数值分列，完整成本和智能体效果均未检验。")


if __name__ == "__main__":
    d = compare()
    save(OUT/"对照结果.json", d)
    for k, v in d.items():
        if k not in ("states","interpretation"):
            print(k,v)
