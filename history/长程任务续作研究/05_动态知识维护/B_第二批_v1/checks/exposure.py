"""Offline, post-technical-check measurement of material present in each request.

No answers, final submissions, assessor data, or external services are used. A
source line is counted only via a displayed archive row in a verified prompt.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from collect import need, save
from desk import Desk, POLICY, parts
from shelf import ReleaseShelf


@dataclass
class Page:
    # (version/path, original line number, 0-based fragment, fragment length)
    rows: list = field(default_factory=list)
    handoff: int = 0
    notes: int = 0


class MeteredDesk(Desk):
    """Mark source and previous-material spans before Desk formats the text."""
    def __init__(self, shelf, method, prior):
        super().__init__(shelf, method, prior)
        self.measures = {}

    def add_page(self, rows, base):
        pages = [Page()]

        def trace():
            size = 0
            for key, number, text in rows:
                history = None
                if not key and text.startswith("previous."):
                    label, sep, content = text.partition("\n")
                    if sep and label in self.history and content == self.history[label]:
                        history = label.split(".")[1]
                for j, piece in enumerate(parts(text, 8000)):
                    prefix = f"{key}:{number} " if key else ""
                    if len(text) > 8000:
                        prefix += f"〔长行片段{j+1}〕"
                    width = len(prefix) + len(piece) + 1
                    if size and size + width > base:
                        pages.append(Page())
                        size = 0
                    size += width
                    if key:
                        pages[-1].rows.append((key, number, j, len(piece)))
                    elif history:
                        chars = len(piece) - (0 if j else len(label) + 1)
                        setattr(pages[-1], history, getattr(pages[-1], history) + chars)
                yield key, number, text

        ids = super().add_page(trace(), base)
        need(len(ids) == len(pages), "分页数有差异")
        for page_id, page in zip(ids, pages):
            body, seen = self.pages[page_id - 1]
            need([[k, n] for k, n, _, _ in page.rows] == seen, "单页行号有差异")
            need(sum(r[-1] for r in page.rows) + page.handoff + page.notes <= len(body),
                 "单页原文长度异常")
            self.measures[page_id] = page
        return ids

    def identify_prior(self, prompt, log):
        # Only the previously delivered header is used, never a submission file.
        # The first request may contain the automatic topic observation.
        skeleton, folded = self.prompt(log, 0, 0)
        left, rest = skeleton.split(self.prior["handoff"])
        gap, right = rest.split(self.prior["notes"])
        need(not folded and prompt.startswith(left) and prompt.endswith(right),
             "上期自动带入位置异常")
        body = prompt[len(left):-len(right)]
        need(body.count(gap) == 1, "无法无歧义地区分旧稿和笔记")
        self.prior = dict(zip(("handoff", "notes"), body.split(gap)))
        self.history = {"previous." + k: v for k, v in self.prior.items()}


def actual_prompt(request, visibility, bill):
    wire = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
    need(hashlib.sha256(wire).hexdigest() == bill["request_sha256"], "实际请求与用量记录不对应")
    messages = request["messages"]
    need(len(messages) == 1 and messages[0]["role"] == "user", "实际请求中无法唯一识别提示")
    prompt = messages[0]["content"]
    need(isinstance(prompt, str) and len(prompt) == visibility["characters"] == bill["gross_characters"],
         "实际提示长度和用量记录不符")
    return prompt


def source_stats(hits, shelf, previous):
    """Counts are recomputed over the complete union for each reporting scope."""
    version = set(hits)
    old = {r for r in version if r[0].split("/", 1)[0] not in shelf.new}
    target = {r for r in version if r[0].startswith(shelf.current + "/")}

    def group(rows):
        return {((k.split("/", 1)[1], shelf.hashes[k]), n, j, length)
                for k, n, j, length in rows}

    def lines(rows):
        return {r[:2] for r in rows}

    def chars(rows):
        return sum(r[-1] for r in rows)

    distinct, past, old_distinct = group(version), group(previous), group(old)
    fields = dict(line_hits=len(hits), source_chars=chars(hits),
                  version_files=len({r[0] for r in version}),
                  distinct_files=len({r[0] for r in distinct}),
                  repeat_chars=chars(hits) - chars(version),
                  same_file_chars=chars(version) - chars(distinct))
    for name, group_rows in (
        ("version", version), ("distinct", distinct), ("target", target),
        ("other_version", version - target), ("old", old), ("new", version - old)
    ):
        fields[name + "_lines"] = len(lines(group_rows))
        fields[name + "_chars"] = chars(group_rows)
    for suffix, now, historical, prior in (
        ("", version, old, previous), ("_distinct", distinct, old_distinct, past)
    ):
        # A long line can be present in both periods but via different chunks.
        fields["prior_seen" + suffix + "_lines"] = len(lines(now) & lines(prior))
        fields["prior_seen" + suffix + "_chars"] = chars(now & prior)
        fields["prior_unseen_old" + suffix + "_lines"] = len(lines(historical) - lines(prior))
        fields["prior_unseen_old" + suffix + "_chars"] = chars(historical - prior)
    return fields


def replay(folder, shelf, method, previous, digest):
    def read(path):
        data = path.read_bytes()
        # Hash only permitted inputs, in fixed order. Later acceptance stamps
        # cannot change a previously written report.
        digest.update(str(path.relative_to(folder)).encode() + b"\0" + hashlib.sha256(data).digest())
        return json.loads(data)

    placeholder = {"handoff": "\x00old-draft\x00", "notes": "\x00old-notes\x00"}
    desk = MeteredDesk(shelf, method, placeholder if shelf.t == 2 else None)
    log, requests, all_hits = [], [], []
    totals = Counter()
    wall = 0

    def observation(path, auto=False):
        ob = read(path)
        expected = desk.fetch(["topic *"] if auto else ob["ops"])
        need(expected == ob, f"{method} 查档结果、页码或展示行不符")
        need(not auto or not ob["queued"], "首屏主题页缺失")
        log.append(ob)

    opening = folder / "opening.json"
    need(opening.exists() == (method == "R"), "首屏类型有差异")
    if method == "R":
        observation(opening, True)
    steps = sorted(folder.glob("step*"))
    need(steps and steps == [folder / f"step{i:03}" for i in range(1, len(steps) + 1)],
         "请求序号不连续")
    for step, path in enumerate(steps, 1):
        visibility = read(path / "visibility.json")
        bill = read(path / "usage.json")
        prompt = actual_prompt(read(path / "request.json"), visibility, bill)
        if step == 1 and shelf.t == 2:
            desk.identify_prior(prompt, log)
        expected, folded = desk.prompt(log, totals["input_tokens"] + totals["output_tokens"], wall)
        need(expected == prompt and visibility == dict(characters=len(prompt), folded=folded),
             f"{method} 第 {step} 次提示或折叠记录不符")
        wall = round(wall + bill["wall"], 4)
        visible = log[folded:]
        pages = [desk.measures[i] for ob in visible for i in ob["shown"]]
        hits = [r for page in pages for r in page.rows]
        need([[k, n] for k, n, _, _ in hits] == [row for ob in visible for row in ob["seen"]],
             "可见批次的行定位有差异")
        prior = desk.prior or dict(handoff="", notes="")
        header = len(desk.opening())
        auto_chars = 0
        if method == "R" and folded == 0:
            auto_chars = sum(r[-1] for i in log[0]["shown"] for r in desk.measures[i].rows)
        counts = dict(
            input_tokens=bill["input"], output_tokens=bill["output"],
            cached_tokens=bill["cached"], retries=bill["retries"],
            prompt_chars=len(prompt), header_chars=header,
            instruction_chars=header - len(prior["handoff"]) - len(prior["notes"]),
            old_handoff_chars=len(prior["handoff"]) + sum(p.handoff for p in pages),
            old_notes_chars=len(prior["notes"]) + sum(p.notes for p in pages),
            shown_pages=len(pages), queued_pages=sum(len(ob["queued"]) for ob in visible),
            auto_source_chars=auto_chars, folded_requests=int(folded > 0))
        stats = source_stats(hits, shelf, previous)
        counts["other_chars"] = (len(prompt) - counts["instruction_chars"]
                                 - counts["old_handoff_chars"] - counts["old_notes_chars"]
                                 - stats["source_chars"])
        need(counts["other_chars"] >= 0, "字符分解异常")
        requests.append(dict(method=method, step=step, folded=folded, **counts, **stats))
        totals.update(counts)
        all_hits.extend(hits)
        obs = path / "observation.json"
        need(obs.exists() == (step < len(steps)), "查档和后续请求不对应")
        if step < len(steps):
            observation(obs)
    summary = dict(method=method, requests=len(steps), **totals,
                   peak_prompt_chars=max(q["prompt_chars"] for q in requests),
                   folded=max(q["folded"] for q in requests),
                   **source_stats(all_hits, shelf, previous))
    return summary, requests, set(all_hits)


DEFINITIONS = {
    "scope": "只测实际请求送达，不能推断阅读、吸收、正确性或计分。每次逻辑请求计一次，含缓存，重试不重复计。",
    "chars": "Unicode 字符。原文只计实际显示片段，不计来源标签、行间换行、目录、队列、折叠页、二进制转码、旧稿或笔记。",
    "prompt_chars": "instruction_chars + old_handoff_chars + old_notes_chars + source_chars + other_chars。other 含命令、标签、目录及尾部说明。",
    "header_chars": "开头工作说明和自动带入的旧稿、笔记。old_handoff 和 old_notes 另含主动调阅后实际显示的字符。",
    "line_hits": "实际展示原文行片段次数，含跨请求重复和长行各片段。auto_source_chars 为仍留在提示中的 R 首次主题结果。",
    "version": "版本/相对路径和行号去重。distinct 再合并相对路径、完整文件 SHA-256 和行号相同者。长行按出现行计，字符仅去重实际显示的片段。",
    "repeat_chars": "source_chars - version_chars。same_file_chars 为 version_chars - distinct_chars。",
    "windows": "target/other_version 与 old/new 均按版本去重。old 是上期已可查，new 是本期首次入库，首期全部为 new。",
    "prior": "prior_seen 是上期同方法已见的本期行，prior_unseen_old 是上期已可查而未见的本期旧版本行。带 distinct 按路径与文件哈希跨版本比较。跨期字符交集以片段为单位。",
    "counts": "rows 按方法全期重新去重，requests 按单次去重。shown/queued 是留存批次的展示/排队页次数，排队页不计原文。folded 是单次已折叠批次数，汇总取峰值。",
}


def build_report(project, stage, root=BASE, factory=ReleaseShelf):
    need(project in ("P1", "P2", "P3") and stage in (1, 2), "批次无效")
    for t in range(1, stage + 1):
        code = f"{project}-{t}"
        receipt = root / "qc" / (code + ".technical.json")
        need(receipt.is_file(), f"{code} 尚无技术验收记录")
        stamp = json.loads(receipt.read_bytes())
        need(isinstance(stamp, dict) and stamp.get("batch", code) == code, "验收记录不符")
    previous = {method: set() for method in POLICY}
    digest = hashlib.sha256()
    for t in range(1, stage + 1):
        shelf = factory(project, t)
        rows, requests = [], []
        for method in POLICY:
            folder = root / "runs" / project / method / str(t)
            digest.update(f"{project}-{t}-{method}\0".encode())
            row, calls, previous[method] = replay(folder, shelf, method, previous[method], digest)
            rows.append(row)
            requests.extend(calls)
        target, archive = shelf.current, shelf.manifest
        del shelf
    return dict(batch=f"{project}-{stage}", target=target, archive=archive,
                inputs_sha256=digest.hexdigest(), rows=rows, requests=requests, definitions=DEFINITIONS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=("P1", "P2", "P3"))
    parser.add_argument("stage", type=int, choices=(1, 2))
    args = parser.parse_args()
    report = build_report(args.project, args.stage)
    output = BASE / "checks" / "exposure" / (report["batch"] + ".json")
    save(output, report)
    print(output.relative_to(BASE))
    for row in report["rows"]:
        print(row["method"], row["requests"], "次请求", row["source_chars"], "原文字符",
              row["version_lines"], "版本行", row["distinct_lines"], "去重行")


if __name__ == "__main__":
    main()
