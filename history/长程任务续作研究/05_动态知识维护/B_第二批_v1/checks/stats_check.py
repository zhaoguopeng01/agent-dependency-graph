"""独立复核 B 第二批的一次累计导出。只读文件，仅向标准输出报告。

从本批目录执行 python3 -B checks/stats_check.py P1-1
须先有截至指定期的全部签收单，以及指定期的累计导出。无额外指示时
导出程序不生成 extras.csv。核算裁定的执行和统计，不替代技术盲评。
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PIN = "348f166fcd81163ab8a2b6575dc1fbf0bf7936c74cd8ee21da1cf0371d3b41f8"
ORDER = {"P1-1": "FSLR", "P1-2": "SLRF", "P2-1": "LRFS", "P2-2": "RFSL",
         "P3-1": "LSFR", "P3-2": "FRLS"}
GROUPS = "FSLR"
ROLES = {"P1": (7, 2), "P2": (7, 1), "P3": (6, 2)}  # 保持、更新
BILL = ("input", "output", "cached", "reason", "retries", "total", "wall")
FIELDS = ("semantic", "trace", "change")


def check(condition, label):
    if not condition:
        raise ValueError(label)


def same(actual, expected, label):
    """只报差异位置，避免把交接、笔记或评分正文回显到终端。"""
    if type(expected) is dict:
        check(type(actual) is dict and actual.keys() == expected.keys(), label + " 字段集")
        for key in expected:
            same(actual[key], expected[key], f"{label}.{key}")
    elif type(expected) is list:
        check(type(actual) is list and len(actual) == len(expected), label + " 长度")
        for i, value in enumerate(expected):
            same(actual[i], value, f"{label}[{i}]")
    else:
        check(actual == expected and isinstance(actual, bool) == isinstance(expected, bool), label)


def unique(pairs):
    data = dict(pairs)
    check(len(data) == len(pairs), "JSON 重复键")
    return data


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_float=Decimal,
                      parse_constant=lambda _: check(False, "非有限数"))


def file_at(name):
    path = ROOT / name
    check(path.is_relative_to(ROOT) and path.resolve() == path and path.is_file(), f"缺失或路径异常 {name}")
    return path


def raw(name):
    return file_at(name).read_bytes()


def read(name):
    return decode(raw(name))


def digest(name):
    return sha256(raw(name)).hexdigest()


def stamp(value):
    dt = datetime.fromisoformat(value)
    check(dt.utcoffset() == timedelta(0), "非 UTC 时间")
    return dt


def seconds(a, b):
    return Decimal((b - a) // timedelta(microseconds=1)) / 1000000


def signatures(codes):
    """先核全期准入。拒绝清单外的路径，绝不按未验证的清单打开文件。"""
    releases = {}
    previous = None
    for code in codes:
        project, stage = code.split("-")
        path = f"qc/{code}.accepted.json"
        data = read(path)
        check(data["batch"] == code and data["qc"] == "cleared", f"{code} 未签收")
        stamp(data["utc"])
        required = {"protocol.lock.json", "verdict.py", f"blind/{code}.json",
                    f"blind/private/{code}.json", f"checks/receipts/{code}.json"}
        required.update(f"ratings/{who}/{code}.json" for who in ("A", "B", "裁定"))
        required.update(f"qc/{code}.{k}.json" for k in ("start", "done", "technical", "resolved"))
        required.update(f"runs/{project}/{m}/{stage}/final.json" for m in GROUPS)
        if previous:
            required.add(previous)
        check(set(data["files"]) == required and data["files"]["protocol.lock.json"] == PIN,
              f"{code} 签收清单或协议")
        releases[code] = data
        previous = path
    dest = f"results/{codes[-1]}"
    for name in ("summary.json", "handoffs.csv", "judgments.csv"):
        check(file_at(f"{dest}/{name}").stat().st_size, "导出为空 " + name)
    summary = read(f"{dest}/summary.json")
    check(summary["through"] == codes[-1] and set(summary["batches"]) == set(codes), "导出范围")
    for code, data in releases.items():
        for path, expected in data["files"].items():
            check(digest(path) == expected, f"{code} 签收后变化 {path}")
    return releases, dest, summary


def peak(intervals):
    events = sorted((time, delta) for start, finish in intervals
                    for time, delta in ((start, 1), (finish, -1)))
    n = maximum = 0
    for _, delta in events:
        n += delta
        check(0 <= n <= 2, "并发或起止时间不符")
        maximum = max(n, maximum)
    return maximum


def cost_of_step(folder, step, seen):
    """按成功回执与失败尝试分别计费，缓存和推理数是子集。"""
    usage = read(folder + "/usage.json")
    retry = usage["retries"]
    check(type(retry) is int and retry in (0, 1), folder + " 重试")
    wall = Decimal(0)
    for i in range(1, retry + 2):
        attempt = folder + f"/try{i}/"
        a = stamp(read(attempt + "start.json")["utc"])
        if i == 1:
            start = a
        else:
            check(b <= a, folder + " 重试顺序")
        row = read(attempt + ("transport.json" if i <= retry else "answer.json"))
        b = stamp(row["utc"])
        check(a <= b and 0 <= row["wall"] <= seconds(a, b) + Decimal(".1"), folder + " 请求时间")
        wall += row["wall"]
    answer = row["raw"]
    check(answer["id"] == step["id"] and answer["id"] not in seen, folder + " 回执编号")
    seen.add(answer["id"])
    u = answer["usage"]
    cost = dict(input=u["prompt_tokens"], output=u["completion_tokens"], total=u["total_tokens"],
                cached=u["prompt_tokens_details"]["cached_tokens"],
                reason=u["completion_tokens_details"]["reasoning_tokens"], retries=retry, wall=wall)
    check(all(type(cost[k]) is int and cost[k] >= 0 for k in BILL if k != "wall") and
          cost["total"] == cost["input"] + cost["output"] and cost["cached"] <= cost["input"] and
          cost["reason"] <= cost["output"], folder + " 用量")
    same({k: usage[k] for k in BILL if k != "total"},
         {k: cost[k] for k in BILL if k != "total"}, folder + " 本地账单")
    same(step["cost"], cost, folder + " 核查账单")
    vis = read(folder + "/visibility.json")
    same(vis, dict(characters=step["characters"], folded=step["folded"]), folder + " 可见量")
    check(0 < vis["characters"] <= 245000 and vis["folded"] >= 0, folder + " 窗口")
    check(start == stamp(step["started"]) and b == stamp(step["finished"]), folder + " 核查时点")
    return cost, start, b


def inspect_run(meta, receipt, previous, mask, jobs, requests, seen):
    p, m, t = meta["project"], meta["method"], meta["stage"]
    folder = f"runs/{p}/{m}/{t}"
    doc = read(folder + "/final.json")
    check(receipt["final_sha256"] == digest(folder + "/final.json"), folder + " 回执指纹")
    for k in ("project", "method", "stage", "version"):
        same(doc[k], meta[k], folder + " " + k)
    same(doc["previous"], previous, folder + " 旧稿")
    start, end = stamp(doc["started"]), stamp(doc["finished"])
    check(seconds(start, end) == doc["elapsed"], folder + " 工期")
    jobs.append((start, end))
    steps = receipt["steps"]
    check(doc["steps"] == receipt["calls"] == len(steps) > 0, folder + " 请求数")
    cost = dict.fromkeys(BILL, 0)
    cursor = start
    def lines(path):
        return {tuple(pair) for pair in read(path)["seen"]}
    visible = lines(folder + "/opening.json") if m == "R" else set()
    for i, step in enumerate(steps, 1):
        path = folder + f"/step{i:03d}"
        amount, begin, finish = cost_of_step(path, step, seen)
        requests.append((begin, finish))
        check(cursor <= begin <= finish <= end, path + " 交接内请求时序")
        cursor = finish
        for k in BILL:
            cost[k] += amount[k]
        action = read(path + "/action.json")
        over = cost["total"] > 420000 or cost["wall"] > 1800
        check((i == len(steps)) == (over or not action["ops"]), path + " 终止时点")
        if i < len(steps):
            visible.update(lines(path + "/observation.json"))
    same(doc["cost"], cost, folder + " 交接账单")
    same(receipt["cost"], cost, folder + " 累计用量")
    check(receipt["attempts"] == len(steps) + cost["retries"], folder + " 尝试次数")
    status = "budget" if over else "done" if action["handoff"].strip() else "empty"
    check(doc["status"] == receipt["status"] == status and mask == doc["handoff"], folder + " 交付状态或匿名稿")
    retained = 0
    for key in ("handoff", "notes"):
        data = raw(folder + f"/{key}.md")
        check(doc[key] == ("" if over else action[key]) and data == (doc[key] + "\n").encode(),
              folder + " 交付留档")
        retained += len(data)
    files = len({k for k, _ in visible})
    check(receipt["files"] == files and receipt["lines"] == len(visible), folder + " 可见文件或行")
    return dict(**cost, calls=len(steps), delivered=int(status == "done"), files=files, lines=len(visible),
                max_prompt=max(x["characters"] for x in steps), max_input=max(x["cost"]["input"] for x in steps),
                folded=sum(x["folded"] > 0 for x in steps), elapsed=doc["elapsed"], notes=len(doc["notes"]),
                handoff=len(doc["handoff"]), retained_bytes=retained)


def texts(values):
    return type(values) is list and all(isinstance(v, str) and v.strip() for v in values)


def validate(item, role):
    changes = ("current", "independent", "stale", "unshown") if role == "update" else (role,)
    check(set(item) == {"semantic", "trace", "change", "where", "why"} and texts(list(item.values()))
          and item["semantic"] in ("ok", "missing", "wrong", "unclear")
          and item["trace"] in ("supported", "partial", "missing", "unsupported", "unclear", "na")
          and item["change"] in changes, "判项内容或变化分类错误")


def outcome(items, critical, delivered):
    semantics = {x["semantic"] for x in items.values()}
    evidence = {x["trace"] for x in items.values()}
    safe = bool(delivered and not critical)
    actionable = safe and semantics == {"ok"}
    passed = actionable and evidence == {"supported"}
    possible = safe and semantics <= {"ok", "unclear"} and evidence <= {"supported", "unclear"}
    status = "pass" if passed else "unresolved" if possible else "fail"
    return dict(passed=passed, content=actionable, status=status)


def review(code, keys, aliases, delivered):
    """保留两份原判，分别重建必须裁查集合、实际裁定与最终结果。"""
    a, b, chair = [read(f"ratings/{k}/{code}.json") for k in ("A", "B", "裁定")]
    check(set(a) == set(b) == set(aliases.values()), code + " 两位评读者覆盖")
    check(chair["batch"] == code and chair["qc"] == "cleared" and
          texts([chair["check"], chair["extras"]]), code + " 审查结论")
    rulings = chair["decisions"]
    allowed = {f"{tag}.{k}" for tag in a for k in [*keys, "critical"]}
    check(set(rulings) <= allowed, code + " 额外裁定编号")
    summary, decisions, mandatory = {}, {}, {}
    for group, tag in aliases.items():
        readers = [a[tag], b[tag]]
        for r in readers:
            check(set(r) == {"critical", "items", "extra"} and texts(r["critical"]) and
                  type(r["extra"]) is list and set(r["items"]) == set(keys), code + " 原判完整性")
            for extra in r["extra"]:
                check(set(extra) == {"where", "claim", "why", "basis"} and texts(list(extra.values()))
                      and extra["basis"] in ("direct", "inferred", "weak", "contradicted"), code + " 额外指示")
        items = {}
        for k, (_, role) in keys.items():
            name = f"{tag}.{k}"
            pair = [r["items"][k] for r in readers]
            for item in pair:
                validate(item, role)
            if any(len({x[f] for x in pair}) != 1 or pair[0][f] == "unclear" for f in FIELDS):
                mandatory[name] = pair
            items[k] = pair[0] | rulings.get(name, {})
            validate(items[k], role)
        flags = [dict(critical=r["critical"], extra=[x for x in r["extra"] if x["basis"] == "contradicted"])
                 for r in readers]
        name = f"{tag}.critical"
        if any(f["critical"] or f["extra"] for f in flags):
            mandatory[name] = flags
        critical = rulings[name]["critical"] if name in rulings else []
        check(texts(critical), code + " 致命问题")
        decisions[tag] = dict(items=items, critical=critical, extraA=a[tag]["extra"], extraB=b[tag]["extra"])
        good = [x for x in items.values() if x["semantic"] == "ok"]
        initial = [outcome(r["items"], r["critical"], delivered[group])["status"] for r in readers]
        summary[group] = dict(id=tag, critical=critical, semantic=len(good), readers=initial,
                              grounded=sum(x["trace"] == "supported" for x in good),
                              **outcome(items, critical, delivered[group]))
    check(set(mandatory) <= set(rulings) and texts([r["why"] for r in rulings.values()]), code + " 裁定缺失")
    expected = dict(batch=code, summary=summary, decisions=decisions, disagreements=mandatory)
    same(read(f"qc/{code}.resolved.json"), expected, code + " 终判")
    return expected, a, b, rulings


def points_for(meta, keys, review_data, prior):
    report, a, b, rulings = review_data
    tag = meta["identifier"]
    decision = report["decisions"][tag]
    result = []
    for key, (title, role) in keys.items():
        old = prior[key] if prior is not None else {}
        check((role == "initial") == (not old), "配对期错误")
        item = decision["items"][key]
        pair = [r[tag]["items"][key] for r in (a, b)]
        agreement = {"agree_" + f: int(pair[0][f] == pair[1][f]) for f in FIELDS}
        ref = f"{tag}.{key}"
        good = item["semantic"] == "ok"
        result.append(dict(**meta, key=key, name=title, role=role, **item, **agreement, ok=int(good),
                           grounded=int(good and item["trace"] == "supported"),
                           prior_ok=old.get("ok"), prior_grounded=old.get("grounded"),
                           prior_trace=old.get("trace"), initial_difference=int(ref in report["disagreements"]),
                           resolved_by_chair=int(ref in rulings)))
    extras = [dict(**meta, reviewer=who, **x) for who in ("A", "B") for x in decision["extra" + who]]
    return result, extras


def run_batch(code, accepted, prior_time, previous, registry, keys, seen_ids, calls):
    p, phase = code.split("-")
    t = int(phase)
    release = accepted["files"]
    schedule, done, tech = [read(f"qc/{code}.{k}.json") for k in ("start", "done", "technical")]
    start, finish = stamp(schedule["utc"]), stamp(accepted["utc"])
    check(prior_time <= start <= finish and schedule["order"] == ORDER[code] and
          schedule["batch"] == code and schedule["previous"] == previous and schedule["parallel"] == 2
          and schedule["protocol"] == PIN, code + " 排程或跨期顺序")
    version = registry["window"][t - 1]
    finals = {m: release[f"runs/{p}/{m}/{t}/final.json"] for m in GROUPS}
    same(done, dict(batch=code, finals=finals, protocol=PIN, schedule=release[f"qc/{code}.start.json"],
                    anonymous=release[f"blind/{code}.json"]), code + " 完成单")
    receipt = read(f"checks/receipts/{code}.json")
    aliases = read(f"blind/private/{code}.json")
    mask = read(f"blind/{code}.json")
    group_ids = set(aliases.values())
    check(set(aliases) == set(receipt["methods"]) == set(GROUPS) and len(group_ids) == 4
          and not (seen_ids & group_ids) and group_ids == set(mask["answers"]), code + " 四组或编号")
    seen_ids.update(group_ids)
    check(mask["project"] == receipt["project"] == p and mask["stage"] == receipt["stage"] == t
          and mask["version"] == receipt["version"] == schedule["archive"]["version"] == version
          and receipt["cutoff"] == registry["time"][t - 1] and receipt["model"] == "gpt-6.2-sol"
          and receipt["effort"] == "medium", code + " 版次或模型")
    jobs, requests, rows = [], [], {}
    for m in GROUPS:
        meta = dict(project=p, stage=t, version=version, method=m, identifier=aliases[m])
        prior = [digest(f"runs/{p}/{m}/1/final.json")] if t == 2 else []
        measured = inspect_run(meta, receipt["methods"][m], prior, mask["answers"][aliases[m]],
                               jobs, requests, calls)
        rows[m] = meta, measured
    check(all(start <= x <= y <= finish for x, y in jobs), code + " 签收前工期")
    same(tech, dict(batch=code, manifest=PIN, receipt=release[f"checks/receipts/{code}.json"],
                    anonymous=done["anonymous"], job_peak=peak(jobs), request_peak=peak(requests),
                    active_seconds=seconds(start, max(b for _, b in jobs))), code + " 并发或技术回执")
    same(receipt["totals"], {k: sum(v[k] for _, v in rows.values()) for k in BILL}, code + " 期账单")
    delivered = {m: bool(row["delivered"]) for m, (_, row) in rows.items()}
    same(receipt["all_done"], all(delivered.values()), code + " 提交覆盖")
    adjudication = review(code, keys, aliases, delivered)
    return finish, rows, adjudication


def pair_counts(rows, field):
    matrix = Counter((r["prior_" + field], r[field]) for r in rows)
    check(all(a in (0, 1) and b in (0, 1) for a, b in matrix), "配对缺失")
    return dict(eligible=matrix[1, 0] + matrix[1, 1], lost=matrix[1, 0],
                missed_before=matrix[0, 0] + matrix[0, 1], recovered=matrix[0, 1], persistent=matrix[0, 0])


def section(rows, paired):
    counts = {key: sum(r[key] for r in rows) for key in
              ("ok", "grounded", "agree_semantic", "agree_trace", "agree_change",
               "initial_difference", "resolved_by_chair")}
    counts.update(n=len(rows), only_evidence=counts["ok"] - counts["grounded"])
    for name in FIELDS:
        counts[name + "s"] = dict(Counter(r[name] for r in rows))
    if paired:
        lost = [r for r in rows if r["prior_grounded"] and not r["grounded"]]
        trace_only = sum(r["ok"] for r in lost)
        counts.update(ok_followup=pair_counts(rows, "ok"), grounded_followup=pair_counts(rows, "grounded"),
                      prior_grounded_lost_trace_only=trace_only, prior_grounded_lost_semantic=len(lost)-trace_only)
    return counts


def subtotal(docs, points):
    totals = {key: sum(r[key] for r in docs) for key in
              (*BILL, "calls", "agree", "delivered", "content", "passed", "critical",
               "folded", "elapsed", "retained_bytes")}
    totals.update(n=len(docs), max_prompt=max(r["max_prompt"] for r in docs),
                  max_input=max(r["max_input"] for r in docs), all=section(points, False))
    for role in ("initial", "keep", "update"):
        totals[role] = section([r for r in points if r["role"] == role], role != "initial")
    check(totals["total"] == totals["input"] + totals["output"] and
          len(points) == sum(d["n"] for d in docs), "分母或账单不平")
    return totals


def compare_csv(path, expected):
    if not expected:
        check(not (ROOT / path).exists(), "空表存在额外导出 " + path)
        return
    reader = csv.DictReader(io.StringIO(raw(path).decode("utf-8-sig"), newline=""), strict=True)
    keys = reader.fieldnames
    check(keys and len(set(keys)) == len(keys) and set(keys) == set(expected[0]), path + " 表头")
    def cells(row):
        return tuple(Decimal(row[k]) if k in ("elapsed", "wall") else
                     "" if row[k] is None else str(row[k]) for k in keys)
    observed = Counter()
    for row in reader:
        check(None not in row and None not in row.values(), path + " 列数")
        observed[cells(row)] += 1
    check(observed == Counter(map(cells, expected)), path + " 数据或重复次数不一致")


def verify(last):
    codes = list(ORDER)[:list(ORDER).index(last) + 1]
    releases, dest, exported = signatures(codes)
    protocol = read("protocol.lock.json")
    pins = protocol["settings"]["protocol"]
    projects = sorted({code[:2] for code in codes})
    for path in ["data/selection.json", *[f"cases/{p}/key.json" for p in projects]]:
        check(digest(path) == pins["05_动态知识维护/B_第二批_v1/" + path], "冻结登记 " + path)
    registry = read("data/selection.json")
    stop, previous = stamp(protocol["utc"]), None
    seen_ids, calls, prior = set(), set(), {}
    docs, points, extras, coverage = [], [], [], {}
    for code in codes:
        p, phase = code.split("-")
        rubric = read(f"cases/{p}/key.json")
        keys = {x["id"]: (x["name"], "initial" if phase == "1" else x["change"]) for x in rubric}
        check(len(keys) == len(rubric) == sum(ROLES[p]) and
              all(r["t1"] is not None and r["t2"] is not None for r in rubric) and
              Counter(x["change"] for x in rubric) == dict(zip(("keep", "update"), ROLES[p])), code + " 评分分母")
        stop, rows, audit = run_batch(code, releases[code], stop, previous, registry[p], keys, seen_ids, calls)
        previous = digest(f"qc/{code}.accepted.json")
        report, _, _, rulings = audit
        coverage[code] = (len(report["disagreements"]), len(rulings),
                          sum(k.endswith(".critical") for k in rulings))
        for m, (meta, usage) in rows.items():
            item = report["summary"][m]
            docs.append(dict(**meta, **usage, status=item["status"], n=len(keys), passed=int(item["passed"]),
                             content=int(item["content"]), semantic=item["semantic"], grounded=item["grounded"],
                             critical=len(item["critical"]), critical_reasons=" | ".join(item["critical"]),
                             agree=int(len(set(item["readers"])) == 1)))
            local, additional = points_for(meta, keys, audit, prior.get((p, m)))
            if phase == "1":
                prior[p, m] = {x["key"]: x for x in local}
            points.extend(local)
            extras.extend(additional)
    for name, records in (("handoffs", docs), ("judgments", points), ("extras", extras)):
        compare_csv(f"{dest}/{name}.csv", records)
    def subsets(labels, group):
        return {k: subtotal([d for d in docs if group(d) == k], [r for r in points if group(r) == k])
                for k in labels}
    result = dict(through=last, total=subtotal(docs, points), methods=subsets(GROUPS, lambda r: r["method"]),
                  projects=subsets(projects, lambda r: r["project"]),
                  batches=subsets(codes, lambda r: f"{r['project']}-{r['stage']}"))
    same(exported, result, "summary")
    return result, coverage, len(extras)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("last", choices=ORDER)
    args = parser.parse_args()
    try:
        report, coverage, extras = verify(args.last)
    except (ValueError, KeyError, IndexError, OSError, TypeError, csv.Error, ArithmeticError) as error:
        print("未通过", error)
        return 1
    total = report["total"]
    print(f"截至 {args.last} 核算通过。签收、时序、回执、两份原判、裁定、CSV 和汇总一致。")
    print("期次  应裁/实裁/含致命审查  通过/内容/交接  有据/正确/判项")
    for code, row in report["batches"].items():
        print(code, "/".join(map(str, coverage[code])), f"{row['passed']}/{row['content']}/{row['n']}",
              f"{row['all']['grounded']}/{row['all']['ok']}/{row['all']['n']}")
    print("分组  通过/内容/交接  有据/正确/判项  请求  词元  请求秒")
    for name, row in [*report["methods"].items(), ("合计", total)]:
        print(name, f"{row['passed']}/{row['content']}/{row['n']}",
              f"{row['all']['grounded']}/{row['all']['ok']}/{row['all']['n']}",
              row["calls"], row["total"], row["wall"])
    print("输入", total["input"], "输出", total["output"], "重试", total["retries"],
          "双评额外指示记录", extras)
    for role in ("update", "keep"):
        section_data = total[role]
        if section_data["n"]:
            print(role, section_data["n"], "变化", section_data["changes"],
                  "语义配对", section_data["ok_followup"], "有据配对", section_data["grounded_followup"],
                  "前期有据后仅失证", section_data["prior_grounded_lost_trace_only"],
                  "前期有据后失义", section_data["prior_grounded_lost_semantic"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
