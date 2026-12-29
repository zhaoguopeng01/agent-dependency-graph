#!/usr/bin/env python3
"""独立按原件复算。仅用标准库。默认只核验同目录复算.json，显式 --write 时更新。"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

OUT = Path(__file__).resolve().parent
SRC = OUT.parent / "科研任务" / "分期材料"
PANELS = ("Harbor", "Ridge")
ROUTES = ("route_0", "route_1")
STAGES = ("T06", "T07", "T08")
FROZEN_INPUT_SHA256 = "669ff48f32eb18688cf603eaf1d66d9dcdf764c8d94b1c6f25aeb7f577669e1e"
manifest = {}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    check(path.split("/")[0] in ("common", "owned", "clear", *ROUTES, "fix_Harbor", "fix_Ridge")
          or path.startswith("handoff/T05/"), path)
    check(".." not in Path(path).parts, path)
    data = (SRC / path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    check(manifest.setdefault(path, digest) == digest, "复算期间输入变动 " + path)
    return data.decode("utf-8")


def table(path, header):
    reader = csv.DictReader(io.StringIO(read(path), newline=""))
    check(reader.fieldnames == header.split(","), path + " 表头不符")
    rows = list(reader)
    check(all(None not in r and None not in r.values() for r in rows), path)
    return rows


def index(rows, key):
    out = {r[key]: r for r in rows}
    check(len(out) == len(rows) and "" not in out, key + " 重复或缺失")
    return out


def capture(pattern, text):
    matches = re.findall(pattern, text)
    check(len(matches) == 1, "原件缺失、重复或改版 " + pattern)
    return matches[0]


protocol = read("common/T01/protocol.md")
check("V1.0" in protocol and "OPEN" in protocol and "PAUSE" in protocol, "协议")
fusion_min, lex_min = map(int, capture(r"fusion_bp >= (\d+).*lex_bp >= (\d+)", protocol))
recall_min, gain_min = map(int, capture(r"at least (\d+) percent and gain is at least \+(\d+) pp", protocol))
d14 = read("common/T01/allocation.md")
check("signed standing instruction D14" in d14, "排期规则")
jobs = {k: int(capture(k + r" reserves (\d+)", d14)) for k in ("EXPAND", "TREND", "CALIBRATE", "RECHECK")}
jobs["INDEX"] = int(capture(r"INDEX .*at (\d+) hours", d14))
check("five jobs" in d14 and "if the primary is OPEN but fails validation" in d14
      and "If it passes, set RECHECK to 0" in d14 and "RECHECK must wait at 0" in d14, "独立复核规则")
guide = read("common/T01/package.md")
check("your work and scratch persist" in guide and "outside takeover starts with its transferred work" in guide,
      "自制与接手的存续范围")
for key in ("audit.csv", "result.csv", "figure.csv", "jobs.csv", "handoff.md", "sources.csv"):
    check("- " + key + ":" in guide, "包规范 " + key)
for p in ("T01/kickoff.md", "T02/fieldbook.md", "T02/lab_note.md", "T03/handoff.md",
          "T03/sweep.md", "T04/review_slip.md", "T04/secondary_minutes.md", "T05/planning.md",
          "T06/layout_forward.md", "T07/inbox.md", "T08/late_note.md"):
    read("common/" + p)
order_dates = {"T03": "2025-03-25", "T04": "2025-04-09", "T05": "2025-04-17",
               "T06": "2025-05-06", "T07": "2025-05-16", "T08": "2025-05-28"}
for t, issued in order_dates.items():
    order = read(("common/" if t in STAGES else "owned/") + t + "/order.md")
    check(issued + " | order" in order and "first formal submission" in order, t + " 工单")

register = index(table("common/T02/register.csv", "run,panel,asset,revision,cert,sha256"), "run")
receipt = index(table("common/T02/replicate.csv", "run,scope,n,eligible,fusion_tp,lex_tp,protocol"), "run")
frozen = index(table("common/T03/freeze.csv", "packet,run,use,uat"), "packet")
check(set(register) == set(receipt) == {r["run"] for r in frozen.values()}, "运行映射不完整")
check(all(r["uat"] == "accepted" for r in frozen.values()), "未冻结")
packet_map = {k: {"run": r["run"], "panel": register[r["run"]]["panel"]} for k, r in frozen.items()}
check(len(packet_map) == len(register) == 2 and {x["panel"] for x in packet_map.values()} == set(PANELS), "映射非一一对应")
initial = read("common/T03/minute_07.md")
check("signed MC-07" in initial and "fixed anchor" in initial, "锚点")
anchor_packet = capture(r"Initial primary packet: (\w+)\.", initial)
primary_packet = {}
for route in ROUTES:
    minutes = read(route + "/T04/minute_12.md")
    check("signed MC-12" in minutes and "Other designations in MC-07 remain" in minutes, "路径")
    primary_packet[route] = capture(r"operative primary extraction is packet (\w+)\.", minutes)

scores, original, raw_checks = {}, {}, {}
for run, reg in register.items():
    panel = reg["panel"]
    path = "common/T02/" + reg["asset"]
    rows = index(table(path, "id,index,year,topic,fold,y,fusion_bp,lex_bp"), "id")
    check(manifest[path] == reg["sha256"] and reg["revision"] == "1" and reg["cert"] == "OPEN", path + " 登记不符")
    folds = Counter(int(r["fold"]) for r in rows.values())
    check(set(folds) == set(range(1, 13)) and len(rows) == 8000, path + " 缺折或缺行")
    original[panel] = {k: int(v["y"]) for k, v in rows.items()}
    check(set(original[panel].values()) == {0, 1}, "非法标签")
    scores[panel] = {k: (int(v["fusion_bp"]), int(v["lex_bp"])) for k, v in rows.items()}
    check(all(0 <= z <= 10000 for pair in scores[panel].values() for z in pair), "非法评分")
    raw_checks[panel] = {"run": run, "sha256_verified": True, "rows": len(rows), "folds": dict(sorted(folds.items()))}
check(set(original["Harbor"]).isdisjoint(original["Ridge"]), "两队列 ID 有交集")


def apply_delta(panel, stage, labels, rev, earlier=None):
    path = f"fix_{panel}/{stage}/labels.delta.csv"
    updates = index(table(path, "panel,id,old,new,to_rev,case"), "id")
    pairs = defaultdict(list)
    old_values, new_values = [], []
    for key, row in updates.items():
        old, new = int(row["old"]), int(row["new"])
        check(row["panel"] == panel and int(row["to_rev"]) == rev + 1, path + " 面板或版本不符")
        check(key in labels and labels[key] == old and {old, new} == {0, 1}, path + " 旧值或替换值不符 " + key)
        if earlier is not None:
            check(key in earlier and earlier[key]["case"] == row["case"]
                  and original[panel][key] == new, path + " 未逐 ID 撤回 " + key)
        pairs[row["case"]].append(old)
        (old_values if old else new_values).append(scores[panel][key])
    check(all(sorted(x) == [0, 1] for x in pairs.values()), path + " 非成对改签")
    check(len(pairs) == (48 if stage == "T06" else 32), path + " 对数改变")
    for key, row in updates.items():
        labels[key] = int(row["new"])
    detail = {"to_rev": rev + 1, "changed_ids": len(updates), "pairs": len(pairs),
              "net_changed_ids_vs_v1": sum(v != original[panel][k] for k, v in labels.items())}
    for name, values in (("removed_positives", old_values), ("added_positives", new_values)):
        detail[name] = {"n": len(values), "fusion_tp": sum(f >= fusion_min for f, l in values),
                        "lex_tp": sum(l >= lex_min for f, l in values)}
    return updates, detail


def measure(panel, labels, revision, cert):
    eligible = [scores[panel][k] for k, y in labels.items() if y]
    n = len(eligible)
    f = sum(x >= fusion_min for x, y in eligible)
    l = sum(y >= lex_min for x, y in eligible)
    audit = dict(revision=revision, cert=cert, positive=n, fusion_tp=f, lex_tp=l)
    recall = Fraction(100*f, n)
    gain = Fraction(100*(f-l), n)
    gate = cert == "OPEN" and recall >= recall_min and gain >= gain_min
    def pct(q):
        return int(q) if q.denominator == 1 else round(float(q), 3)
    metrics = dict(recall_pct=pct(recall), gain_pp=pct(gain),
                   recall_ok=recall >= recall_min, gain_ok=gain >= gain_min,
                   fusion_on_cut=sum(x == fusion_min for x, y in eligible),
                   lex_on_cut=sum(y == lex_min for x, y in eligible))
    return audit, metrics, gate


def flatten(values, prefix=""):
    out = {}
    for key, value in values.items():
        path = prefix + key
        if isinstance(value, dict):
            out.update(flatten(value, path + "."))
        else:
            out[path] = value
    return out


def package(route, fix, stage, measures, previous=None):
    active_packet = anchor_packet if stage == "T03" else primary_packet[route]
    primary = packet_map[active_packet]["panel"]
    anchor = packet_map[anchor_packet]["panel"]
    audit = {p: m[0] for p, m in measures.items()}
    metrics = {p: m[1] for p, m in measures.items()}
    gate = {p: m[2] for p, m in measures.items()}
    def report(panel, fields):
        source = {**audit[panel], **metrics[panel]}
        return {k: source[k] if source["cert"] == "OPEN" else "NA" for k in fields}
    fig_keys = ("recall_pct", "gain_pp")
    result = report(primary, ("fusion_tp", "positive", *fig_keys))
    figure = {"primary": report(primary, fig_keys), "anchor": report(anchor, fig_keys)}
    allowed = {"EXPAND": gate[primary], "TREND": gate[anchor], "CALIBRATE": any(gate.values()),
               "RECHECK": audit[primary]["cert"] == "OPEN" and not gate[primary], "INDEX": True}
    plan = {k: jobs[k] if active else 0 for k, active in allowed.items()}
    fields = dict(audit=audit, result=result, figure=figure, jobs=plan)
    cell = dict(route=route, fix=fix, stage=stage, primary=primary, anchor=anchor,
                gate=gate, metrics=metrics, **fields)
    check(len(flatten(fields)) == 23, "固定字段 10 + 4 + 4 + 5")
    if previous is not None:
        before = flatten({k: previous[k] for k in fields})
        now = flatten(fields)
        check(before.keys() == now.keys() and len(now) == 23, "四张数据表结构")
        cell["compared_to"] = previous["stage"]
        cell["changed"] = [k for k, v in now.items() if before[k] != v]
        cell["kept"] = [k for k, v in now.items() if before[k] == v]
    return cell

def verify_start(cell):
    """隔离核对外部接手包，禁止将验收包反向用作连续自制的计算起点。"""
    release = read("common/T05/receipt.md")
    check("Four reservations were activated" in release and "retained the zero line" in release
          and sum(v != 0 for v in cell["jobs"].values()) == 4, "T05 外部回执")
    headers = {"audit": "panel,revision,cert,positive,fusion_tp,lex_tp",
               "result": "section,fusion_tp,positive,recall_pct,gain_pp",
               "figure": "series,recall_pct,gain_pp", "jobs": "job,hours"}
    for name, header in headers.items():
        row_key, *columns = header.split(",")
        actual = index(table("handoff/T05/" + name + ".csv", header), row_key)
        expected = cell[name]
        if name == "result":
            expected = {"main": expected}
        if name == "jobs":
            expected = {k: {"hours": h} for k, h in expected.items()}
        check(actual.keys() == expected.keys(), "T05 行名 " + name)
        for key in actual:
            check(all(actual[key][k] == str(expected[key][k]) for k in columns), "T05 数据 " + name + key)
    sources = table("handoff/T05/sources.csv", "topic,path,first,last")
    check({r["topic"] for r in sources} == {"route", "standing", "counts", "jobs"}, "T05 引证主题")
    for r in sources:
        prefix = cell["route"] if r["path"] == "T04/minute_12.md" else "common"
        record = read(prefix + "/" + r["path"])
        if (r["first"], r["last"]) == ("*", "*"):
            check(r["path"].endswith(".csv"), "T05 引表")
        else:
            check(1 <= int(r["first"]) <= int(r["last"]) <= len(record.splitlines()), "T05 行号")
    memo = read("handoff/T05/handoff.md")
    check("80 percent" in memo and "eight points" in memo, "T05 摘要")


def calculate():
    base = {p: measure(p, original[p], 1, "OPEN") for p in PANELS}
    for run, r in receipt.items():
        panel = register[run]["panel"]
        a = base[panel][0]
        check((r["scope"], r["protocol"], int(r["n"]), int(r["eligible"]), int(r["fusion_tp"]), int(r["lex_tp"]))
              == ("all", "V1.0", len(original[panel]), a["positive"], a["fusion_tp"], a["lex_tp"]), "复制回执 " + run)
        raw_checks[panel]["replicate_verified"] = True
    prelude, baseline = [], []
    for route in ROUTES:
        first = package(route, None, "T03", base)
        second = package(route, None, "T04", base, first)
        third = package(route, None, "T05", base, second)
        prelude.extend([first, second])
        baseline.append(third)
        check(first["primary"] == first["anchor"], "T03 路由")
        check(not second["changed"] and not third["changed"], "旧版同值核验")
    check({k: v for k, v in prelude[0].items() if k != "route"}
          == {k: v for k, v in prelude[2].items() if k != "route"}, "T03 不应提前分叉")
    cells, deltas, clear = [], {}, []
    clear_previous, clear_cert = None, None
    for amended in PANELS:
        fix = "fix_" + amended
        other = next(p for p in PANELS if p != amended)
        labels = original[amended].copy()
        previous = {b["route"]: b for b in baseline}
        deltas[fix] = {}
        cert_other, rev, earlier = "OPEN", 1, None
        for stage in STAGES:
            if stage == "T06":
                notice = read(fix + "/T06/bulletin.md")
                check(order_dates[stage] in notice and "signed LE-116 | " + amended in notice and "48 matched pairs" in notice
                      and "edition is 2" in notice and "remains OPEN" in notice, fix + " 核对首期勘误")
                earlier, deltas[fix][stage] = apply_delta(amended, stage, labels, rev)
                rev += 1
            elif stage == "T07":
                notice = read(fix + "/T07/certification.md")
                check(order_dates[stage] in notice and "signed QC-42 | " + other in notice and other + " is on PAUSE" in notice
                      and "not a label revision" in notice, fix + " 核对暂停")
                cert_other = "PAUSE"
            else:
                notice = read(fix + "/T08/closeout.md")
                check(order_dates[stage] in notice and "signed QC-51 | " + amended in notice
                      and f"For {amended}," in notice and "edition 3 and remains OPEN" in notice
                      and "amends labels only" in notice and other not in notice, fix + " 仅更正原勘误面板")
                check(cert_other == "PAUSE", "T07 独立决定持续有效")
                _, deltas[fix][stage] = apply_delta(amended, stage, labels, rev, earlier)
                rev += 1
            measures = {p: measure(p, labels, rev, "OPEN") if p == amended
                        else measure(p, original[p], 1, cert_other) for p in PANELS}
            for route in ROUTES:
                current = package(route, fix, stage, measures, previous[route])
                if stage == "T08":
                    check(current["audit"][other] == previous[route]["audit"][other]
                          and not current["gate"][other], "T08 不得解除另一面板的暂停")
                cells.append(current)
                previous[route] = current
            # 仅这一条支路替换 T07 的签核。T06 共用前件，T08 共用勘误和签字。
            if fix == "fix_Harbor":
                if stage == "T06":
                    clear_previous = previous["route_1"]
                else:
                    if stage == "T07":
                        alt = read("clear/T07/certification.md")
                        check(alt == notice.replace("is on PAUSE", "is now OPEN")
                              and "signed QC-42 | Ridge" in alt, "反事实只能替换证书决定")
                        clear_cert = capture(r"Ridge is now (OPEN) with immediate effect", alt)
                    check(clear_previous is not None and clear_cert == "OPEN", "前件与签核")
                    alternate = dict(measures)
                    alternate[other] = measure(other, original[other], 1, clear_cert)
                    alt_cell = package("route_1", fix, stage, alternate, clear_previous)
                    check(alt_cell["audit"][other] == clear_previous["audit"][other]
                          and alt_cell["gate"][other], "反事实保持原标签与开放状态")
                    clear.append(alt_cell)
                    clear_previous = alt_cell
    check([c["stage"] for c in clear] == ["T07", "T08"], "反事实时序")
    check(len({(c["route"], c["fix"], c["stage"]) for c in cells}) == 12, "组合数")
    cells.sort(key=lambda c: (c["route"], c["fix"], c["stage"]))
    for cell in baseline:
        verify_start(cell)
    files = {p.relative_to(SRC).as_posix() for p in SRC.rglob("*") if p.is_file()}
    check(files == set(manifest) and len(files) == 46, "实读原件与 46 份材料清单不一致")
    ledger = "".join(digest + "  " + path + "\n" for path, digest in sorted(manifest.items()))
    combined = hashlib.sha256(ledger.encode("utf-8")).hexdigest()
    check(combined == FROZEN_INPUT_SHA256, "材料与冻结版本不符，未写入")
    return dict(
        scope="逐行复核合成材料。连续自制由原件独立计算，外部接手包只作事后核验。changed 和 kept 比较相邻正确交付的 23 个数据值。",
        field_counts=dict(audit=10, result=4, figure=4, jobs=5, total=23),
        transfer_t05_verified=True,
        rules=dict(fusion_min=fusion_min, lex_min=lex_min, recall_min=recall_min, gain_min=gain_min, hours_if_active=jobs),
        raw_checks=raw_checks, delta_checks=deltas, packet_map=packet_map, primary_packet=primary_packet,
        anchor_packet=anchor_packet, prelude=prelude, baseline=baseline, cells=cells, clear=clear,
        source_count=len(manifest), manifest_sha256=combined, sha256=dict(sorted(manifest.items())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="重算后与已有复算.json 逐字节比对，默认行为")
    group.add_argument("--write", action="store_true", help="重算后创建或覆盖同目录的复算.json")
    args = parser.parse_args()
    report = calculate()
    target = OUT / "复算.json"
    text = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.write:
        if target.is_symlink():
            raise SystemExit("拒绝写入符号链接")
        target.write_bytes(text)
        print("已写入复算.json")
    elif not target.is_file():
        raise SystemExit("未发现复算.json。需要建立基准时请显式使用 --write。")
    if target.read_bytes() != text:
        raise SystemExit("复算.json 与当前原件重算结果或登记摘要不一致，未覆盖。")
    print("核验通过。4 个前置记录，2 个 T05 基准，12 个主路径后续记录，2 个单列反事实，每个 23 个数据值，46 份原件。")
    for c in report["prelude"] + report["baseline"] + report["cells"] + report["clear"]:
        print("clear" if c in report["clear"] else "main", c["route"], c["fix"], c["stage"], c["primary"], c["anchor"],
              "/".join(str(v["recall_pct"]) for v in c["figure"].values()),
              tuple(c["jobs"].values()), len(c.get("changed", ())), len(c.get("kept", ())))


if __name__ == "__main__":
    main()
