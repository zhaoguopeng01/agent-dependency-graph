"""Secondary exposure diagnostics for signed B batches. No model calls, prompts or answers in output."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from hashlib import sha256
import argparse
import json

from archive_check import MONTHS, SRC
from check import RUNS, RESULTS, audit
from sol_receipt import HERE, read, check, hash_file, fmt


def unpack(visible):
    lines = {(doc, n) for doc, intervals in visible["ranges"].items()
             for l, r in intervals for n in range(l, r+1)}
    check(len(lines) == visible["lines"] and len({k for k, _ in lines}) == visible["files"],
          "审计行段解码")
    return lines


def diagnose(method, stage, verified, history, previous_lines, earlier_lines, catalog):
    root = RUNS/method/str(stage)
    final = read(root/"final.json")
    check(hash_file(root/"final.json") == verified["sha256"], "交接摘要")
    visible = unpack(verified["visible"])
    cutoff = MONTHS[stage-1]
    lower = MONTHS[stage-2] if stage > 1 else ""
    new = {(k, i) for k, i in visible if catalog[k]["month"] > lower}
    old = visible - new
    check(all(catalog[k]["month"] <= cutoff for k, _ in visible), "未来原件")
    check(previous_lines <= earlier_lines and not (new & earlier_lines), "累计重复窗口")
    files = {h["month"]+"."+k: h[k] for h in history for k in ("handoff", "notes")}
    first = read(root/"step001/request.json")["messages"][0]["content"]
    if history:
        last = history[-1]
        previous = ("上一期交接原文\n" + last["handoff"] + "\n上一期自用笔记\n" + last["notes"] + "\n")
        check(previous in first, "前期标题或正文不匹配")
        first_state = dict(previous_sections=True, handoff_nonempty=bool(last["handoff"].strip()),
                           notes_nonempty=bool(last["notes"].strip()),
                           handoff_chars=len(last["handoff"]), notes_chars=len(last["notes"]))
    else:
        check("首次接手，尚无本人交接与笔记。" in first, "首期不应有本人旧稿")
        first_state = dict(previous_sections=False, handoff_nonempty=None, notes_nonempty=None,
                           handoff_chars=None, notes_chars=None)
    auto, manual = set(), set()
    if method == "R":
        opening = read(root/"opening.json")
        check(opening["ops"] == ["topic *"] and opening["text"] in first, "自动重读首屏")
        auto.update(map(tuple, opening["seen"]))
    used = Counter()
    requested, sent = set(), set()
    calls, actions = [], []
    for i in range(1, final["steps"]+1):
        step = root/f"step{i:03d}"
        usage = read(step/"usage.json")
        calls.append((usage["input"], usage["output"]))
        ops = read(step/"action.json")["ops"]
        for command in ops:
            parts = command.split()
            if not parts:
                continue
            verb = parts[0].lower()
            if verb == "topic":
                scope = parts[1].lower() if len(parts) > 1 else "*"
                used["all" if scope in ("*", "all") else "new" if scope == "new" else "other"] += 1
            if verb in ("open", "read"):
                requested.update(x for x in parts[1:] if x in files)
        obs = step/"observation.json"
        if obs.exists():
            item = read(obs)
            check(ops == item["ops"] and i < final["steps"], "工具无下一步")
            following = read(root/f"step{i+1:03d}/request.json")["messages"][0]["content"]
            block = "\n查档请求 " + fmt(ops) + "\n" + item["text"] + "\n"
            check(block in following, "检索页没有进入下一条实际请求")
            manual.update(map(tuple, item["seen"]))
            # A queued read alone is not a delivered draft. Include pages recovered via 'more'.
            for token in requested:
                if "\n" + token + "\n" + files[token] in item["text"]:
                    sent.add(token)
        actions.extend(ops)
    check(auto | manual == visible, "实际送达与签收行集不符")
    max_input = max(v for v, _ in calls)
    check(max_input == verified["longest_prompt_tokens"] and
          sum(x+y for x, y in calls) == verified["cost"]["total"], "峰值或总用量")
    row = dict(stage=stage, month=cutoff, method=method, calls=len(calls),
               status=verified["status"], unique_lines=len(visible), new_document_lines=len(new),
               old_document_lines=len(old), repeated_last_period=len(visible & previous_lines),
               repeated_any_prior=len(visible & earlier_lines), old_first_seen=len(old-earlier_lines),
               auto_topic_all=method == "R", automatic_lines=len(auto),
               voluntary_lines=len(manual), voluntary_only_lines=len(manual-auto),
               model_issued_ops=len(actions), topic_all_calls=used["all"],
               topic_new_calls=used["new"], topic_specific_calls=used["other"],
               prior_file_requested=bool(requested), prior_files_requested=sorted(requested),
               prior_files_returned=sorted(sent), first_prompt=first_state,
               notes_nonempty=bool(final["notes"].strip()), notes_chars=len(final["notes"]),
               handoff_chars=len(final["handoff"]), peak_input_tokens=max_input,
               peak_call_tokens=max(x+y for x, y in calls), total_tokens=sum(x+y for x, y in calls))
    return row, visible, final


def summarize(rows):
    return dict(periods=len(rows), line_observations=sum(r["unique_lines"] for r in rows),
                new_document_lines=sum(r["new_document_lines"] for r in rows),
                old_document_lines=sum(r["old_document_lines"] for r in rows),
                repeated_last_period=sum(r["repeated_last_period"] for r in rows),
                repeated_any_prior=sum(r["repeated_any_prior"] for r in rows),
                old_first_seen=sum(r["old_first_seen"] for r in rows),
                periods_topic_all=[r["stage"] for r in rows if r["topic_all_calls"]],
                periods_topic_new=[r["stage"] for r in rows if r["topic_new_calls"]],
                periods_auto_topic=[r["stage"] for r in rows if r["auto_topic_all"]],
                periods_requested_prior=[r["stage"] for r in rows if r["prior_file_requested"]],
                periods_returned_prior=[r["stage"] for r in rows if r["prior_files_returned"]],
                periods_notes_nonempty=[r["stage"] for r in rows if r["notes_nonempty"]],
                periods_previous_sections=[r["stage"] for r in rows if r["first_prompt"]["previous_sections"]],
                peak_input_tokens=max(r["peak_input_tokens"] for r in rows),
                peak_call_tokens=max(r["peak_call_tokens"] for r in rows),
                total_tokens=sum(r["total_tokens"] for r in rows))


def compute(end):
    signatures = {}
    for k in range(1, end+1):
        source = RESULTS/f"批次{k}.json"
        check(source.is_file(), f"第 {k} 批尚未签收")
        signatures[str(k)] = hash_file(source)
    # The frozen audit revalidates the source files, real user messages and complete output chain.
    with redirect_stdout(StringIO()):
        audit(end)
    catalog = read(SRC/"meta/catalog.json")
    snapshots = [read(RESULTS/f"批次{k}.json") for k in range(1, end+1)]
    methods = {}
    for method in "FSLR":
        rows, history = [], []
        prev, ever = set(), set()
        for i, receipt in enumerate(snapshots, 1):
            row, prev, file = diagnose(method, i, receipt["methods"][method], history, prev, ever, catalog)
            rows.append(row)
            ever.update(prev)
            history.append(file)
        summary = summarize(rows)
        check(summary["line_observations"]-summary["repeated_any_prior"] == len(ever),
              "跨批次表计不平衡")
        summary["unique_lines_overall"] = len(ever)
        methods[method] = {"rows": rows, "summary": summary}
    check(sum(v["summary"]["total_tokens"] for v in methods.values()) == snapshots[-1]["cumulative"]["total"],
          "方法累计用量不一致")
    return {"through": end, "phase": "B v1", "signed_sha256": signatures,
            "program_sha256": hash_file(HERE/"behavior.py"),
            "scope": "送达诊断。不能推断模型注意、理解或实际采用，不属于主指标。",
            "definitions": {
                "unique_lines": "各组各期按档案编号和行号去重，含 R 首屏和后续查档。不把本人旧稿、私有笔记、折叠页号算成原件。",
                "new_document_lines": "所在文件在上一截止日之后第一次进入可查档案。第一期全部为新增文件。",
                "old_document_lines": "来自往期可查文件，可分解为历期看过和往期未见过两类。",
                "repeated_last_period": "本期与同组紧邻上期都出现的原文行数。",
                "repeated_any_prior": "本期与同组任一既往期都出现的原文行数。与上期重复数是其子集。",
                "old_first_seen": "文件往期已可查，但该原文行本期才第一次送达本组。",
                "line_observations": "各期去重行数之和，保留跨期重复次数。unique_lines_overall 才是全期间去重。",
                "topic_all_calls": "被试主动调用 topic *、topic all 或省略范围的次数。不含 R 首屏自动调取。",
                "topic_new_calls": "被试主动调用 topic NEW 次数，大小写不敏感。",
                "prior_file_requested": "主动 read 或 open 已存在的本人 .handoff 或 .notes。另列实际送达的文件名。自动附上期内容单独统计。",
                "first_prompt": "是否有上期两段及实际非空与否。首次无旧稿，非空标记为 null。",
                "notes_chars": "含空白的原始 Unicode 字符数。非空另按剔除两端空白判断。",
                "peak_input_tokens": "本次交接单次请求实际输入最大值，含缓存子集。",
                "peak_call_tokens": "本次交接单次输入加输出最大值，未额外添加推理或缓存。"
            }, "methods": methods}


def main(n):
    obj = compute(n)
    folder = HERE/"behavior"
    folder.mkdir(exist_ok=True)
    file = folder/f"截至{n}.json"
    data = (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    if file.exists():
        check(file.read_bytes() == data, "已有诊断与重新计算结果不一致")
    else:
        with file.open("xb") as stream:
            stream.write(data)
    print("仅诊断送达，不代表理解或采用。")
    print("组 期 去重 新文件 旧文件 重复上期 重复历期 自动topic 主动topic全/新 自调旧稿 首屏旧稿 笔记字数 峰值输入 峰值总量")
    for method, series in obj["methods"].items():
        for r in series["rows"]:
            print(method, r["stage"], r["unique_lines"], r["new_document_lines"],
                  r["old_document_lines"], r["repeated_last_period"], r["repeated_any_prior"],
                  int(r["auto_topic_all"]), f"{r['topic_all_calls']}/{r['topic_new_calls']}",
                  int(r["prior_file_requested"]), int(r["first_prompt"]["previous_sections"]),
                  r["notes_chars"], r["peak_input_tokens"], r["peak_call_tokens"])
    print(file, sha256(data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="仅处理已签收批次，不调用模型")
    parser.add_argument("stage", type=int, choices=range(1, 6))
    main(parser.parse_args().stage)
