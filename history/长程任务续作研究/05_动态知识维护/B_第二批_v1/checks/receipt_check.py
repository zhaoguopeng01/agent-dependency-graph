"""B 第二批离线回执复核。只读客户端证据、资料登记和同项目运行目录。

python3 -B checks/receipt_check.py P1 1
不导入被试运行器、工具实现或模型接口。资料逐字重放由另一程序完成。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
HELPER = BASE.parent / "B_小批基线_v1/audit/sol_receipt.py"
HELPER_SHA = "afdd8d0e09c1bc3c89f6c2f8b4ae8d5f558c3136a665fdd1ab7cf32473cadbcf"
if HELPER.is_symlink() or sha256(HELPER.read_bytes()).hexdigest() != HELPER_SHA:
    raise ValueError("旧批次只读回执核查程序有变动")
spec = spec_from_file_location("sol_receipt", HELPER)
sol = module_from_spec(spec)
spec.loader.exec_module(sol)
check, read, digest, utc = sol.check, sol.read, sol.hash_file, sol.as_utc

METHODS = "FSLR"
PROJECTS = ("P1", "P2", "P3")
TOKENS, WALL_TICKS, CHARACTERS = 420000, 1800 * 10000, 245000
SCHEMA = {
    "type": "object",
    "properties": {"ops": {"type": "array", "items": {"type": "string"}},
                   "handoff": {"type": "string"}, "notes": {"type": "string"}},
    "required": ["ops", "handoff", "notes"], "additionalProperties": False,
}
REGISTRY = {
    "selection": "7541a4aad90eaea92cdb7a50d1f76a3f8a5586f30554945ab62e37acff460b9e",
    "gitdocs": "a7929d0118278cf8defd38a6dbb7e00f6d1d5c7a3c9edbb225ea4dc173f55fb2",
    "supplement": "4fe23d26272f6df4aebfc3c5db105629c95354b10562ef2b1e4c9643d7e45983",
}


def pinned(path, expected):
    check(path.is_file() and not path.is_symlink() and digest(path) == expected,
          f"来源文件摘要 {path.name}")
    return path


def window(project, stage):
    """从登记的 PyPI 上传时间独立取窗，保留同一时间段内的旧线补丁。"""
    data = BASE / "data"

    def manifest(name):
        return read(pinned(data / (name + ".json"), REGISTRY[name]))

    reg = manifest("selection")[project]
    index = read(pinned(data / (reg["package"] + ".json"), reg["registry_sha"]))
    rows = sorted((utc(f["upload_time_iso_8601"]), v, f)
                  for v, files in index["releases"].items()
                  if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v)
                  for f in files if f["packagetype"] == "sdist" and not f["yanked"])
    nodes = [(t, v) for t, v, _ in rows if v.endswith(".0")]
    anchor = datetime(2024, 1, 1, tzinfo=timezone.utc)
    start = max(t for t, _ in nodes if t < anchor)
    points = [(t, v) for t, v in nodes if t >= anchor][:2]
    check(points == list(zip(map(utc, reg["time"]), reg["window"])), "功能版时点")
    stop, version = points[stage - 1]
    versions = {r["v"]: r for r in reg["rows"] if r["stage"] <= stage}
    visible = [(t, v, f) for t, v, f in rows if start <= t <= stop]
    check(list(versions) == [v for _, v, _ in visible], "入窗发行包")
    docs = {} if project == "P2" else {r["v"]: r for r in manifest("supplement")[project]}
    git = {r["v"]: r for r in manifest("gitdocs")} if project == "P1" else {}
    for t, v, f in visible:
        row = versions[v]
        check(t == utc(row["utc"]) and row["name"] == f["filename"]
              and row["sha"] == f["digests"]["sha256"], "发行包登记")
        pinned(data / project / row["name"], row["sha"])
        if project != "P2":
            doc = docs[v]
            check(utc(doc["git_stamp"]) <= t, "补充文档晚于发行包")
            if project == "P1":
                check(git[v]["commit"] == doc["commit"] and
                      git[v]["stamp"] <= t.timestamp(), "文档提交时点")
                pinned(data / "P1git" / (v + ".tar.gz"), git[v]["sha"])
            else:
                pinned(data / "P3docs" / (v + ".tar.gz"), doc["sha"])
    return dict(version=version, cutoff=reg["time"][stage - 1], versions=list(versions),
                dates={v: r["utc"][:10] for v, r in versions.items()},
                new=[v for v, r in versions.items() if r["stage"] == stage])


def charge(items):
    rows = list(items)
    total = {key: sum(r[key] for r in rows)
             for key in ("input", "output", "total", "cached", "reason", "retries")}
    total["wall"] = sum(sol.ticks(r["wall"]) for r in rows) / 10000
    return total


def inspect_call(step, ids):
    """按原始成功回执、所有失败尝试重新计费，每步核对身份和 UTC 边界。"""
    call = sol.inspect_step(step, expected_schema=SCHEMA)
    check(call["id"] not in ids, f"{step} 重用应答")
    ids.add(call["id"])
    check(len(call["prompt"]) <= CHARACTERS, "单步字符上限")
    for i in range(1, call["retries"] + 2):
        folder = step / f"try{i}"
        begin = utc(read(folder / "start.json")["utc"])
        if i <= call["retries"]:
            receipt = read(folder / "transport.json")
            check(set(receipt) == {"utc", "error", "message", "wall"} and
                  all(type(receipt[k]) is str for k in ("error", "message")), "失败回执")
        else:
            receipt = read(folder / "answer.json")
            raw = receipt["raw"]
            check(sol.natural(raw["created"]) and
                  int(begin.timestamp()) <= raw["created"] <= int(utc(receipt["utc"]).timestamp()),
                  "本地应答生成时刻")
            check(sol.ticks(raw["audit"]["elapsed_seconds"]) <= sol.ticks(receipt["wall"]),
                  "内部用时长于整个请求")
        # start.json 在开始计费之前落盘，单调时钟与 UTC 的小量差异不作重复计费。
        check(receipt["wall"] <= (utc(receipt["utc"]) - begin).total_seconds() + 0.1,
              "请求用时长于 UTC 区间")
    usage = read(step / "usage.json")
    check(all(sol.natural(usage[k]) for k in ("input", "output", "cached", "reason",
                                             "retries", "gross_characters")), "用量字段类型")
    action = json.loads(call["answer"], object_pairs_hook=sol._pairs)
    check(type(action) is dict and set(action) == set(SCHEMA["required"]) and
          type(action["ops"]) is list and all(type(v) is str for v in
          action["ops"] + [action["handoff"], action["notes"]]) and
          read(step / "action.json") == action, "行动与原始应答")
    cost = {k: call[k] for k in ("input", "output", "cached", "reason", "total", "retries")}
    cost["wall"] = call["wall_ticks"] / 10000
    info = dict(id=call["id"], request_sha256=call["prompt_hash"],
                started=call["start"].isoformat(), finished=call["stop"].isoformat(),
                characters=len(call["prompt"]), cost=cost)
    return call["prompt"], action, info


def observation(file, versions, ops=None):
    row = read(file)
    check(type(row["ops"]) is list and row["ops"] and
          all(type(s) is str for s in row["ops"]) and
          (ops is None or row["ops"] == ops), "操作与观察")
    check(type(row["text"]) is str and row["text"] and type(row["seen"]) is list and
          all(type(row[k]) is list and all(sol.natural(i) and i > 0 for i in row[k])
              for k in ("shown", "queued")), "工具结果格式")
    for key, line in row["seen"]:
        version, _, path = key.partition("/")
        check(version in versions and path and
              all(part not in ("", ".", "..") for part in path.split("/")) and
              sol.natural(line) and line > 0, "工具显示了未入窗的材料或异常行号")
    # 目录和二进制操作没有 seen 行。只认工具在行首生成的定位和固定格式，
    # 例如“该范围无文件 2.3.0/...”及某原文行中提及的版号均不匹配。
    for line in row["text"].split("\n"):
        tag = re.match(r"^(\d+\.\d+\.\d+)/.+?(?::\d+ |  (?:\d+ 行|二进制)  \d+ 字节$"
                       r"| 从 \d+ 字节起的十六进制$| 为二进制，可用 bytes 按偏移读。$)", line)
        if tag:
            check(tag[1] in versions, "工具返回了未入窗的文件或二进制")
    return row


def catalogue(prompt, material):
    # 只取固定说明之前的档案目录。后面的历史交接、检索请求和原文可以再提版号。
    header = prompt.partition("\n每次可发多条查档指令，")[0]
    rows = re.findall(r"^(\d+\.\d+\.\d+) (\d{4}-\d{2}-\d{2})  \d+ 个文件，其中 "
                      r"\d+ 份 UTF-8 文本(　本轮新增)?$", header, re.M)
    check(f"本轮是 {material['version']} 正式功能版发布后的评估。" in header and
          [v for v, date, new in rows] == material["versions"] and
          {v: date for v, date, new in rows} == material["dates"] and
          [v for v, date, new in rows if new] == material["new"], "请求版本、日期或新增材料")


def inherited(prompt, prior, foreign):
    hand, notes = "上一期交接原文\n", "\n上一期自用笔记\n"
    if prior is None:
        check(hand not in prompt and notes not in prompt, "首期出现上期交接")
    else:
        block = hand + prior["handoff"] + notes + prior["notes"] + "\n"
        check(prompt.count(hand) == prompt.count(notes) == 1 and block in prompt,
              "同组上期交接或笔记不完整")
    # 仅比较其他组完整的独有正文，不用版本号、常见短语或片段做泄漏判断。
    for text in foreign:
        check(("\n" + text + "\n") not in ("\n" + prompt + "\n") and
              (len(text) < 80 or text not in prompt), "请求混入其他组的完整稿件")


def directory(path):
    check(path.is_dir() and not path.is_symlink(), f"运行目录 {path}")
    return path


def members(path, expected):
    check({p.name for p in directory(path).iterdir()} == expected, f"记录不全或多余 {path}")


def inspect_run(folder, identity, material, prior, foreign, ids):
    start, final = read(folder / "start.json"), read(folder / "final.json")
    for key, value in identity.items():
        check(start[key] == final[key] == value and type(start[key]) is type(final[key])
              is type(value), f"标识 {key}")
    check(start["started"] == final["started"], "起点不同")
    begin, end = utc(start["started"]), utc(final["finished"])
    check((prior is None or utc(prior["finished"]) <= begin) and begin <= end and
          type(final["elapsed"]) in (int, float) and
          final["elapsed"] == (end - begin).total_seconds(), "交接时间")
    count = final["steps"]
    check(sol.natural(count) and 0 < count <= len(list(folder.glob("step*"))), "步数")
    children = {"start.json", "final.json", "handoff.md", "notes.md"}
    observations, steps = [], []
    if identity["method"] == "R":
        children.add("opening.json")
        observations.append(observation(folder / "opening.json", material["versions"]))
    members(folder, children | {f"step{i:03d}" for i in range(1, count + 1)})
    clock = begin
    status, handoff, notes = None, "", ""
    for i in range(1, count + 1):
        step = directory(folder / f"step{i:03d}")
        prompt, action, info = inspect_call(step, ids)
        check(clock <= utc(info["started"]) <= utc(info["finished"]) <= end, "步间时序")
        clock = utc(info["finished"])
        catalogue(prompt, material)
        inherited(prompt, prior, foreign)
        vis = read(step / "visibility.json")
        check(sol.natural(vis["characters"]) and vis["characters"] == len(prompt) and
              sol.natural(vis["folded"]) and vis["folded"] <= max(len(observations) - 1, 0),
              "请求字符数或折叠数")
        if observations:
            check(observations[-1]["text"] in prompt, "最新工具返回未完整送达")
        info["folded"] = vis["folded"]
        steps.append(info)
        cost = charge(s["cost"] for s in steps)
        contents = {"request.json", "usage.json", "action.json", "visibility.json", "try1"}
        if info["cost"]["retries"]:
            contents.add("try2")
        if cost["total"] > TOKENS or sol.ticks(cost["wall"]) > WALL_TICKS:
            status = "budget"
        elif not action["ops"]:
            handoff, notes = action["handoff"], action["notes"]
            status = "done" if handoff.strip() else "empty"
        else:
            contents.add("observation.json")
            observations.append(observation(step / "observation.json", material["versions"],
                                            action["ops"]))
        members(step, contents)
        check((i == count) == (status is not None), "提前结束或终止后追加请求")
    check(final["cost"] == cost and all(sol.natural(final["cost"][k]) for k in cost if k != "wall")
          and sol.ticks(final["cost"]["wall"]) == sol.ticks(cost["wall"]), "累计账单")
    check(status == final["status"], "提交状态")
    for key, value in (("handoff", handoff), ("notes", notes)):
        doc = folder / f"{key}.md"
        check(final[key] == value and doc.is_file() and not doc.is_symlink() and
              doc.read_bytes() == (value + "\n").encode(), f"交付文件 {key}")
    seen = {(k, n) for obs in observations for k, n in obs["seen"]}
    return dict(status=status, cost=cost, calls=count, attempts=count + cost["retries"],
                max_characters=max(s["characters"] for s in steps),
                shown=sum(len(x["shown"]) for x in observations),
                queued=sum(len(x["queued"]) for x in observations),
                files=len({k for k, n in seen}), lines=len(seen),
                final_sha256=digest(folder / "final.json"), steps=steps)


def audit(project, stage, root=BASE):
    check(project in PROJECTS and stage in (1, 2), "项目或批次")
    pins = sol.verify_client()
    runs = directory(directory(root / "runs") / project)
    ids, previous, hashes = set(), {}, {}
    for t in range(1, stage + 1):
        material = window(project, t)
        folders = {m: directory(directory(runs / m) / str(t)) for m in METHODS}
        finals = {m: read(p / "final.json") for m, p in folders.items()}
        methods = {}
        for m, folder in folders.items():
            identity = dict(project=project, method=m, stage=t, version=material["version"],
                            previous=[hashes[m]] if t > 1 else [])
            others = {row[k] for rows in (previous, finals) for other, row in rows.items()
                      if other != m for k in ("handoff", "notes") if row[k].strip()}
            own = [rows[m][k] for rows in (previous, finals) if m in rows
                   for k in ("handoff", "notes")]
            foreign = [text for text in others if not any(text in s for s in own)]
            methods[m] = inspect_run(folder, identity, material, previous.get(m), foreign, ids)
        previous = finals
        hashes = {m: row["final_sha256"] for m, row in methods.items()}
    totals = charge(x["cost"] for x in methods.values())
    return dict(project=project, stage=stage, **material, model=sol.MODEL, effort=sol.EFFORT,
                client=pins, helper_sha256=HELPER_SHA, methods=methods, totals=totals,
                all_done=all(x["status"] == "done" for x in methods.values()))


def save(root, report):
    directory(root / "checks")
    parent = root / "checks/receipts"
    parent.mkdir(exist_ok=True)
    path = directory(parent) / f"{report['project']}-{report['stage']}.json"
    content = (json.dumps(report, sort_keys=True, ensure_ascii=False, indent=1,
                          allow_nan=False) + "\n").encode()
    try:
        with path.open("xb") as stream:
            stream.write(content)
    except FileExistsError:
        pass
    check(path.is_file() and not path.is_symlink() and path.read_bytes() == content,
          "复核结果与既有文件不同")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=PROJECTS)
    parser.add_argument("stage", type=int, choices=(1, 2))
    args = parser.parse_args()
    report = audit(args.project, args.stage)
    print(save(BASE, report).relative_to(BASE), report["totals"], "all_done", report["all_done"])
