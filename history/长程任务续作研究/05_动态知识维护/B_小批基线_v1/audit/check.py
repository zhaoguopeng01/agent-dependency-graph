"""Independent offline audit of B v1. No imports from desk, model adapters, scorer or runner."""
from hashlib import sha256
import argparse
import json

from sol_receipt import (HERE, BASE, PROJECT, check, read, hash_file, as_utc, inspect_step,
                         qualification, verify_client, EXE, MODEL, EFFORT, _pairs)
from archive_check import Archive, MONTHS
from reconstruct import Reference, MAX_CHARS, MAX_TOKENS, MAX_SECONDS, ORDER, SCHEMA

RUNS = BASE/"runs"
RESULTS = HERE/"results"
ARM = "FSLR"
COUNTS = ("input", "output", "cached", "reason", "total", "wall_ticks", "retries")


def fingerprint(folder):
    files = sorted(f for f in folder.rglob("*") if f.is_file())
    check(files and all(f.resolve() == f for f in files), "禁止跨目录数据链接")
    return {str(p.relative_to(BASE)): hash_file(p) for p in files}


def record(stage, obj, save):
    p = RESULTS/f"批次{stage}.json"
    data = (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+"\n").encode()
    if p.exists():
        check(p.read_bytes() == data, f"第 {stage} 批与既有核查记录不一致")
    elif save:
        RESULTS.mkdir(exist_ok=True)
        with p.open("xb") as out:
            out.write(data)
    return sha256(data).hexdigest()


def account(calls):
    stats = {k: sum(r[k] for r in calls) for k in COUNTS}
    stats["wall"] = stats.pop("wall_ticks")/10000
    return stats


def confirm_cost(spent, expected):
    check(set(spent) == set(expected), "成本字段")
    for name, value in expected.items():
        if name == "wall":
            check(abs(spent[name]-value) < 1e-7, "请求耗时")
        else:
            check(type(spent[name]) is int and spent[name] == value, f"用量 {name}")


def check_action(action, raw):
    check(action == json.loads(raw, object_pairs_hook=_pairs), "回执与原始答案")
    check(set(action) == {"ops", "handoff", "notes"} and type(action["ops"]) is list
          and all(type(x) is str for x in action["ops"])
          and type(action["handoff"]) is str and type(action["notes"]) is str, "动作字段")


def concurrency(pairs):
    events = [(a, 1) for a, _ in pairs] + [(b, -1) for _, b in pairs]
    peak = active = 0
    for _, delta in sorted(events):
        active += delta
        peak = max(peak, active)
    return peak


def delivered_refs(entries):
    # Every visible line is accounted once for its first appearance at this handoff.
    uniq = sorted({(k, n) for x in entries for k, n in x["seen"]})
    packed = {}
    for k, n in uniq:
        ranges = packed.setdefault(k, [])
        if ranges and ranges[-1][1]+1 == n:
            ranges[-1][1] += 1
        else:
            ranges.append([n,n])
    return dict(files=len(packed), lines=len(uniq), ranges=packed)


def one(frame, method, prior, prior_digests, manifest_sha, unique):
    stage = MONTHS.index(frame.end)+1
    root = RUNS/method/str(stage)
    final = read(root/"final.json")
    start_info = read(root/"start.json")
    for row in (start_info, final):
        check(row["method"] == method and row["stage"] == stage and row["month"] == frame.end,
              "任务标识")
        check(row["previous"] == prior_digests, "历史来源")
    check(start_info["files"] == len(frame.docs) and start_info["new_files"] == len(frame.added()),
          "档案可查范围")
    check(start_info["manifest_sha256"] == manifest_sha, "运行口径摘要")
    check(final["started"] == start_info["started"], "起步时刻")
    start, end = as_utc(final["started"]), as_utc(final["finished"])
    if prior:
        check(start >= as_utc(prior[-1]["finished"]), "同一方法上一期尚未交付")
    ref = Reference(frame, method, prior)
    opening = root/"opening.json"
    check(opening.exists() == (method == "R"), "自动重读仅适用于 R")
    if method == "R":
        check(read(opening) == ref.retrieve(["topic *"]), "首屏主题展开")
    folders = sorted(root.glob("step*"))
    check(len(folders) == final["steps"] > 0, "步数")
    expected_files = {"start.json", "final.json", "notes.md", "handoff.md"}
    if method == "R":
        expected_files.add("opening.json")
    check({p.name for p in root.iterdir()} == expected_files | {f.name for f in folders},
          f"{root} 附加文件")
    cursor = start
    calls, delivered, folded = [], [], []
    for i, step in enumerate(folders, 1):
        check(step.name == f"step{i:03d}", "步骤连续性")
        costs = account(calls)
        prompt, drop = ref.prompt(costs["total"], costs["wall"])
        check(read(step/"visibility.json") == dict(folded=drop, characters=len(prompt),
                                                  log_entries=len(ref.obs)), "上下文记录")
        folded.append(drop)
        delivered += ref.obs[drop:]
        call = inspect_step(step, prompt, SCHEMA)
        check(call["id"] not in unique, "重复应答身份")
        unique.add(call["id"])
        check(cursor <= call["start"] <= call["stop"] <= end, "请求时间范围")
        cursor = call["stop"]
        calls.append(call)
        act = read(step/"action.json")
        check_action(act, call["answer"])
        obs = step/"observation.json"
        over = costs["total"] + call["total"] > MAX_TOKENS or (
            costs["wall"]*10000 + call["wall_ticks"] > MAX_SECONDS*10000)
        if act["ops"] and not over:
            check(i < len(folders) and obs.is_file(), "有查询却未继续")
            expected = ref.retrieve(act["ops"])
            check(expected == read(obs), f"{step} 工具结果与独立档案展开不符")
        elif i < len(folders) or obs.exists():
            raise ValueError(f"缺少接续依据或多余结果 {step}")
        step_names = {"request.json", "usage.json", "action.json", "visibility.json", "try1"}
        if obs.exists():
            step_names.add("observation.json")
        if call["retries"]:
            step_names.add("try2")
        check({p.name for p in step.iterdir()} == step_names, f"{step} 额外文件")
    costs = account(calls)
    confirm_cost(final["cost"], costs)
    elapsed = round((end-start).total_seconds(), 6)
    check(abs(final["elapsed"] - elapsed) < .000001 and elapsed + .1 >= costs["wall"], "端到端耗时")
    over = costs["total"] > MAX_TOKENS or costs["wall"] > MAX_SECONDS
    if final["status"] == "done":
        check(not over and not act["ops"] and act["handoff"].strip(), "交付条件")
        check(all(final[k] == act[k] for k in ("handoff", "notes")), "交付与原始回答不符")
    elif final["status"] == "budget":
        check(over and final["handoff"] == final["notes"] == "", "提前判超限或保留越限交付")
    else:
        check(final["status"] == "empty" and not over and not act["ops"]
              and not act["handoff"].strip() and all(final[k] == act[k] for k in ("handoff", "notes")),
              "未知交付或空交付")
    for k in ("handoff", "notes"):
        check((root/(k+".md")).read_bytes() == (final[k]+"\n").encode(), f"交付文件 {k}")
    detail = dict(method=method, status=final["status"], calls=len(calls), cost=costs,
                  first=final["started"], last=final["finished"], calendar_seconds=elapsed,
                  previous=list(prior_digests), sha256=hash_file(root/"final.json"),
                  input_chars=sum(len(c["prompt"]) for c in calls),
                  longest_prompt_chars=max(len(c["prompt"]) for c in calls),
                  longest_prompt_tokens=max(c["input"] for c in calls),
                  folded=folded, visible=delivered_refs(delivered),
                  notes_chars=len(final["notes"]), handoff_chars=len(final["handoff"]),
                  files=fingerprint(root))
    return final, detail, calls


MANIFEST_SHA = "c85ecb2a5af85ddc44f4f836c759c95e4959a52a7b9a85c119f8d9c266edc395"
QUESTION_SHA = "a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72"


def contract():
    pin = read(HERE/"program.lock.json")
    check(set(pin["files"]) == {"run_sol.py", "batch.py", "qc/packaging.json",
          "audit/check.py", "audit/archive_check.py", "audit/reconstruct.py",
          "audit/sol_receipt.py", "audit/test_offline.py"}, "复核程序组成")
    for relative, expected in pin["files"].items():
        check(hash_file(BASE/relative) == expected, f"复核或导出程序变化 {relative}")
    fix = read(BASE/"qc/packaging.json")
    check(fix["entry_sha256"] == pin["files"]["batch.py"] and
          fix["frozen"] == pin["files"]["run_sol.py"] and
          fix["first"] == hash_file(BASE/"qc/step1.json"), "首期导出补正依据")
    verify_client()
    ready = qualification()
    path = BASE/"protocol.lock.json"
    check(hash_file(path) == MANIFEST_SHA, "实验条件摘要不匹配")
    lock = read(path)
    settings = lock["settings"]
    check(ready["stop"] <= as_utc(lock["utc"]), "资格检查时间")
    check(settings["model"] == MODEL and settings["effort"] == EFFORT
          and settings["client"] == dict(name=MODEL, effort=EFFORT, client=EXE)
          and settings["tokens"] == MAX_TOKENS and settings["request_seconds"] == MAX_SECONDS
          and settings["periods"] == list(MONTHS) and settings["design"] == list(ORDER),
          "模型、时间点、预算或排程")
    question, = (s[2:] for s in (PROJECT/"README.md").read_text().splitlines() if s.startswith("> "))
    check(question == settings["question"] and sha256(question.encode()).hexdigest() == QUESTION_SHA,
          "研究问题")
    verified = 0
    for rel, h in settings["files"].items():
        # Rubric & assessment are excluded from this auditor's role.
        if "/rubric/" in rel:
            continue
        f = PROJECT/rel
        check(f.resolve().is_relative_to(PROJECT) and hash_file(f) == h, f"变更 {rel}")
        verified += 1
    check(verified == 13, "锁定运行要件")
    return ready, as_utc(lock["utc"])


def audit(end, seal=False, partial=False):
    check(1 <= end <= 5 and not (seal and partial), "核查批次或执行方式")
    ready, previous_finish = contract()
    unique = {ready["id"]}
    history = {m: [] for m in ARM}
    earlier = {m: [] for m in ARM}
    all_calls = []
    last = None
    for t in range(1, end+1):
        schedule = read(BASE/"qc"/f"schedule{t}.json")
        parallel = schedule["parallel"]
        opened = as_utc(schedule["utc"])
        check(schedule["order"] == ORDER[t-1] and schedule["stage"] == t and
              parallel in (1,2) and opened >= previous_finish, "期次顺序与授权并发")
        arc = Archive(MONTHS[t-1])
        out, calls = {}, []
        for m in ORDER[t-1]:
            if partial and t == end and not (RUNS/m/str(t)/"final.json").exists():
                continue
            final, item, rows = one(arc, m, history[m], earlier[m], MANIFEST_SHA, unique)
            check(as_utc(item["first"]) >= opened, "早于排程")
            history[m].append(final)
            earlier[m].append(item["sha256"])
            out[m] = item
            calls.extend(rows)
            print(t, m, final["status"], item["calls"], "次请求", item["cost"]["total"],
                  "词元", item["cost"]["wall"], "秒", item["visible"]["lines"], "行可定位原件")
        if partial and t == end:
            return out
        marker = read(BASE/"qc"/f"step{t}.json")
        check(marker["manifest"] == MANIFEST_SHA and marker["stage"] == t
              and marker["finals"] == {m:r["sha256"] for m, r in out.items()}, "交接摘要")
        windows = [(as_utc(v["first"]), as_utc(v["last"])) for v in out.values()]
        req_peak = concurrency([(c["start"],c["stop"]) for c in calls])
        job_peak = concurrency(windows)
        check(req_peak <= parallel and job_peak <= parallel, "超出授权并发")
        previous_finish = max(y for _,y in windows)
        all_calls.extend(calls)
        observed = "".join(sorted(out, key=lambda m: as_utc(out[m]["first"])))
        batch = dict(stage=t, month=arc.end, manifest=MANIFEST_SHA, previous_audit=last,
                     docs=len(arc.docs), archive_bytes=arc.size()[1], new=len(arc.added()),
                     schedule=schedule, actual_start_order=observed, request_peak=req_peak,
                     job_peak=job_peak, active_window_seconds=(previous_finish-opened).total_seconds(),
                     methods=out, calls=len(calls), cost=account(calls),
                     cumulative_calls=len(all_calls), cumulative=account(all_calls),
                     qualification_excluded=account([ready]))
        last = record(t, batch, seal)
        print("批次", t, "累计", len(all_calls), "次请求", batch["cumulative"],
              "实际起步", observed, "记录摘要", last)
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="不启动模型，按真实原件复核 B 段开发实验")
    parser.add_argument("stage", type=int, choices=range(1, 6))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seal", action="store_true", help="封存已完成批次的核查记录")
    mode.add_argument("--partial", action="store_true", help="末批只查已完成的组")
    args = parser.parse_args()
    audit(args.stage, args.seal, args.partial)
