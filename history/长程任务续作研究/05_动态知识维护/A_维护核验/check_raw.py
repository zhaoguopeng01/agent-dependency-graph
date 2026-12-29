"""Read-only independent audit of the six original Sol-G screen batches (stdlib)."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1] / "04_第三阶段/开发实验_v3"
DEST = ROOT / "原件核对"
METRICS = ("tokens", "wall", "fields")
SCOPES = {"S": "software", "T": "meetings", "all": "all"}
CASES = ("I0", "B1", "B2", "B3", "M1", "M2", "M3")


def check(test, label):
    if not test:
        raise ValueError("原件核对未通过 · " + str(label))


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def stable(name, data):
    DEST.mkdir(exist_ok=True)
    target = DEST / name
    if isinstance(data, str):
        blob = data.encode()
    else:
        blob = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode()
    if target.is_file():
        check(blob == target.read_bytes(), f"{name} 与已存核对结果不同")
    else:
        with target.open("xb") as f:
            f.write(blob)


def ticks(seconds):
    d = Decimal(str(seconds)) * 10000
    check(abs(d-round(d)) < Decimal("0.000001"), "时间精度")
    return round(d)


def recover_usage(path):
    req = load(path / "request.json")
    usage = load(path / "usage.json")
    check([p.name for p in path.glob("try*")] == ["try1"] and usage["retries"] == 0, path)
    ans = load(path / "try1/answer.json")
    check(req["model"] == ans["raw"]["model"] == "gpt-6.2-sol", path)
    check(req["reasoning_effort"] == "medium", path)
    request_bytes = json.dumps(req, ensure_ascii=False, separators=(",", ":")).encode()
    check(sha256(request_bytes).hexdigest() == usage["request_sha256"], path)
    raw = ans["raw"]["usage"]
    derived = dict(input=raw["prompt_tokens"], output=raw["completion_tokens"],
                   reason=raw["completion_tokens_details"]["reasoning_tokens"],
                   cached=raw["prompt_tokens_details"]["cached_tokens"])
    for key, value in derived.items():
        check(usage[key] == value and type(value) is int and value >= 0, path)
    check(raw["total_tokens"] == derived["input"] + derived["output"], path)
    check(ans["wall"] == usage["wall"], path)
    derived["wall"] = ticks(usage["wall"])
    return derived


def batch_sources():
    """Recover observations from raw request data, without using replay paths or index values."""
    stamp = load(ROOT / "范围锁定.json")
    manifest_path = DATA / "sol-first/analysis/verified-files.json"
    check(sha(manifest_path) == stamp["checksums_sha256"], "历史摘要")
    manifest = load(manifest_path)
    check(sha(DATA / "priority.lock.json") == manifest["priority.lock.json"], "原批次安排")
    schedule = load(DATA / "priority.lock.json")["schedule"]
    rows, usages, keys = {}, {}, set()
    previous = None
    for batch in range(1, 7):
        name = f"sol-first/{batch}/checked.json"
        signed = load(DATA / name)
        check(sha(DATA / name) == manifest[name] and signed["previous"] == previous, name)
        previous = manifest[name]
        expected = {(f"{s}{batch:02d}", key) for s in "ST" for key in CASES}
        planned = [(c, k) for c, k in schedule[str(batch)]["G"] if k in CASES]
        check(len(planned) == 14 and set(planned) == expected, name)
        for code, key in sorted(expected, key=lambda pair: (pair[0], CASES.index(pair[1]))):
            run = f"{code}/{key}"
            directory = DATA / "runs/G" / run
            path = directory / "final.json"
            final = load(path)
            digest = sha(path)
            token = sha256(("first-sign-off|" + digest).encode()).hexdigest()[:10]
            check(token not in keys and token in signed["fields"], run)
            keys.add(token)
            check([final[x] for x in ("model", "code", "key", "status")] ==
                  ["G", code, key, "done"], run)
            parents = [] if key == "I0" else ["I0"] + [key[0]+str(i) for i in range(1, int(key[1]))]
            check(final["start"]["parents"] == [rows[code+"/"+p]["sha256"] for p in parents], run)
            steps = sorted(directory.glob("step*"))
            check(len(steps) == final["steps"] > 0, run)
            subtotal = Counter()
            for i, step in enumerate(steps, 1):
                check(step.name == f"step{i:03d}", run)
                subtotal.update(recover_usage(step))
                usages[str(step.relative_to(DATA))] = sha(step / "usage.json")
            cost = final["cost"]
            check(cost["invalid"] == cost["retries"] == 0, run)
            for field in ("input", "output", "cached", "reason"):
                check(subtotal[field] == cost[field], run)
            total = subtotal["input"] + subtotal["output"]
            check(total == cost["total"] and subtotal["wall"] == ticks(cost["wall"]), run)
            eligible = signed["fields"][token]["eligible"]
            check(type(eligible) is bool, run)
            rows[run] = dict(batch=batch, sha256=digest, key=token, steps=len(steps),
                             tokens=total, wall=subtotal["wall"],
                             fields=int(eligible) if key != "I0" else None)
    check(len(rows) == 84, "核心交接数")
    return rows, usages, manifest


def recompute(rows):
    """Recalculate each prefix from the beginning. Never carry over a score."""
    result = {}
    for n in range(1, 7):
        for scope in SCOPES:
            permitted = {k: r for k, r in rows.items() if r["batch"] <= n
                         and (scope == "all" or k[0] == scope)}
            for metric in METRICS:
                evidence = {k: r[metric] for k, r in permitted.items() if r[metric] is not None}
                totals = {arm: sum(v for k, v in evidence.items() if k[4] in (arm, "I")) for arm in "BM"}
                sample = {arm: len([k for k in evidence if k[4] == arm]) for arm in "BM"}
                check(sample["B"] == sample["M"] == (6 if scope == "all" else 3)*n, sample)
                difference = totals["M"] - totals["B"]
                direction = "多" if difference > 0 else "少" if difference < 0 else "相同"
                name = f"{scope}.{metric}"
                previous = result.get(f"{name}@{n-1}")
                updated = "新增" if n == 1 else "保持方向" if previous["direction"] == direction else "修订方向"
                result[f"{name}@{n}"] = dict(**totals, batch=n, direction=direction, change=updated,
                                               pairs=sample["B"], metric=metric, scope=scope, entries=evidence)
    return result


def raw_reference():
    rows, usages, manifest = batch_sources()
    facts = recompute(rows)
    stable("原件基准.json", dict(rows=rows, facts=facts, usage_sha256=usages))
    print(f"原件基准已核验，{len(rows)} 份交接、{len(usages)} 条请求、{len(facts)} 条判断。")
    return rows, usages, manifest, facts


def proof_path(run, certificate, row, batch, signed, index):
    basename = f"sol-first/{batch}/index-private.json#/"
    pointer = certificate["source"]
    num = pointer.removeprefix(basename)
    check(num.isascii() and num.isdecimal() and num == str(int(num)) and int(num)<len(index), pointer)
    entry = index[int(num)]
    expected = dict(batch=batch, sha256=row["sha256"], raw=f"runs/G/{run}/final.json",
                    source=basename+num, check=f"sol-first/{batch}/checked.json#/fields/{row['key']}/eligible",
                    steps=row["steps"])
    check(expected == certificate, run + " 引用不合")
    check(entry["code"] + "/" + entry["key"] == run and entry["token"] == row["key"], run)
    check(entry["steps"] == row["steps"] and entry["sha256"] == row["sha256"], run)
    check(entry["cost"]["total"] == row["tokens"] and ticks(entry["cost"]["wall"]) == row["wall"], run)
    final = load(DATA / expected["raw"])
    check(entry["cost"] == final["cost"] and entry["status"] == final["status"], run)
    if row["fields"] is not None:
        check(int(signed["fields"][row["key"]]["eligible"]) == row["fields"], run)


def verify_state(actual, tag, fact):
    refs = fact["entries"]
    expected = {k: v for k, v in fact.items() if k != "entries"}
    expected.update(status="可用", issues={}, source_count=len(refs), evidence=tag,
                    trace={run: dict(version=1, sources={run: v}) for run, v in refs.items()})
    # JSON comparison preserves the distinction between 0/1 and false/true.
    for field in sorted(expected):
        check(json.dumps(actual[field], sort_keys=True) == json.dumps(expected[field], sort_keys=True),
              f"{tag} 字段 {field}")
    check(set(expected) == set(actual), f"{tag} 额外字段")


def validate_replay(rows, manifest, facts):
    traces, verified, decisions = 0, set(), {}
    for k in range(1, 7):
        source = f"sol-first/{k}/"
        signed = load(DATA / source / "checked.json")
        index_path = DATA / source / "index-private.json"
        check(signed["subjects"] == sha(index_path) == manifest[source+"index-private.json"], k)
        index = load(index_path)
        doc = ROOT / f"回放/批次{k}.json"
        frame = load(doc)
        check(frame["through"] == k and frame["signature"] == manifest[source+"checked.json"], doc)
        expected = {id_ for id_, item in rows.items() if item["batch"] == k}
        check(set(frame["new"]) == expected, doc)
        for run in sorted(expected):
            proof_path(run, frame["new"][run], rows[run], k, signed, index)
            verified.add(run)
        expected_claims = {f"{scope}.{metric}" for scope in SCOPES for metric in METRICS}
        check(set(frame["state"]) == expected_claims, doc)
        for name, record in frame["state"].items():
            tag = f"{name}@{k}"
            verify_state(record, tag, facts[tag])
            check(set(record["trace"]) <= verified, "出现未到达来源 " + tag)
            traces += len(record["trace"])
            decisions[tag] = record["change"]
    check(set(verified) == set(rows) and set(decisions) == set(facts), "回放覆盖")
    return traces, decisions


def validate_published(rows, usages, manifest, facts):
    original = "sol-first/analysis/screen-summary.json"
    check(sha(DATA / original) == manifest[original], original)
    summary = load(DATA / original)
    check(summary["last"] == 6 and summary["chain"] == manifest["sol-first/6/checked.json"], original)
    for scope, block in SCOPES.items():
        for method in "BM":
            page = summary[block][method]
            values = {"tokens": page["cost"]["total"], "wall": ticks(page["cost"]["wall"]),
                      "fields": page["screen"]["yes"]}
            for metric, score in values.items():
                name = f"{scope}.{metric}@6"
                check(score == facts[name][method] and page["screen"]["n"] == facts[name]["pairs"], name)
    actual = summary["actual_core"]
    check(actual["n"] == len(rows) and actual["calls"] == len(usages), "实际笔数")
    check(actual["total"] == sum(v["tokens"] for v in rows.values()), "实际词元")
    check(ticks(actual["wall"]) == sum(v["wall"] for v in rows.values()), "实际请求时间")


def inspect():
    rows, usages, manifest, facts = raw_reference()
    traces, decisions = validate_replay(rows, manifest, facts)
    validate_published(rows, usages, manifest, facts)
    counts = Counter(decisions.values())
    transitions = [tag for tag, kind in decisions.items() if kind == "修订方向"]
    status = dict(handoffs=len(rows), requests=len(usages), states=len(facts), counts=counts,
                  evidence_occurrences=traces, changed=transitions, final_summary_checks=18,
                  raw_sha256=sha(DEST/"原件基准.json"),
                  replay_sha256={k:sha(ROOT/f"回放/批次{k}.json") for k in range(1, 7)})
    stable("核对结果.json", status)
    report = [
        "# A 段原件核对",
        "",
        f"六批进入核对的 {len(rows)} 份 Sol 核心交接、{len(usages)} 条实际请求、{len(facts)} 条分时点判断均相符。"
        f"其中首批建立 {counts['新增']} 条，随后 {counts['修订方向']} 次改变方向、{counts['保持方向']} 次维持方向。"
        f"核验了 {traces:,} 个判断与交接的引用关系，跨时点和范围有重复，不能按独立样本计数。",
        "",
        "按原批次计划从每个项目的建档和两组各三次续作出发，用交接文件摘要匹配原字段签收。"
        "逐请求核对请求摘要、模型、实际回答用量和请求秒数，用每期截至当时的全部原件直接加总。"
        "每项部署都计一次建档，实际总账只计一次，字段初核不计建档。累计时间单位为万分之一秒。",
        "",
        "程序先落盘[原件基准](原件基准.json)，然后才读取本次回放和原交接索引。"
        "逐项核对时点、范围、分母、数值、方向、变化和各条支持记录，"
        "追查新引用的原签收字段、索引行与交接原件。末期 18 个比较数值和实际总账与"
        "[原汇总](../../../04_第三阶段/开发实验_v3/sol-first/analysis/screen-summary.json)一致。",
        "",
        "## 方向修订",
        "",
    ]
    for tag in transitions:
        x = facts[tag]
        report.append(f"- {tag}　普通复核 {x['B']/10000:.4f} 秒，按交付复核 {x['M']/10000:.4f} 秒。"
                      f"按交付复核累计请求耗时更{x['direction']}。")
    report += ["", "上述项目采用原有字段签收。这里独立编码复算了统计和来源，未重新评定交付质量。"
               "相关变化只描述这批累计样本，不能证明方法具有稳定速度优势。",
               "", "从 A_维护核验 目录运行 `python3 -B check_raw.py`。"
               "仅需 Python 标准库。出现差异即报错，保留已存基准与[核对记录](核对结果.json)。", ""]
    stable("核对说明.md", "\n".join(report))
    print("原件、回放和旧汇总一致。", dict(counts), "支持项次", traces)


if __name__ == "__main__":
    inspect()

