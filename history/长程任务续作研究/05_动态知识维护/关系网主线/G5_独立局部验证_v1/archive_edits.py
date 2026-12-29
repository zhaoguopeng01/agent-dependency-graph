"""Replay historical file writes. This module never runs an editor or generates a delivery."""
import collections
import csv
import io
import json
from pathlib import Path
import re
import runpy
import sys

import gold_conf

ROOT = Path(__file__).resolve().parent
BASE = gold_conf.BASE
sys.path.insert(0, str(ROOT.parent / "G5_v1"))
from g5 import G5

KEYS = ("I0", "B1", "B2", "B3")
TEAM = "team/工作约定.md"


def read(path):
    return json.loads(path.read_bytes())


def folder(code, key):
    return BASE / "runs" / "G" / code / key


def paths():
    files = set(gold_conf.paths())
    files.add(BASE / "sol_state_replay.py")
    for code in gold_conf.CODES:
        for key in KEYS:
            d = folder(code, key)
            files.add(d / "final.json")
            for name in ("request.json", "action.json"):
                files.update(d.glob("step*/" + name))
    return sorted(files)


def visible(prompt, agenda, rule, work, t, prior_reply):
    # Attribute only original text actually present, never the file names in the inbox.
    # A search hit must match the named source line, not a copy in history/*.
    seen, full = set(), set()
    for path, text in agenda.items():
        heading = "--- " + path + " ---\n"
        raw = text.rstrip("\n")
        if heading + raw in prompt:
            seen.add(path)
            full.add(path)
        elif heading + raw.splitlines()[0] + "\n" in prompt:
            seen.add(path)
        else:
            rows = text.splitlines()
            for m in re.finditer(r"^" + re.escape(path) + r":(\d+) (.+)$", prompt, re.M):
                n = int(m[1])
                if 1 <= n <= len(rows) and m[2] == rows[n - 1]:
                    seen.add(path)
                    break
    if rule in prompt:
        seen.add(TEAM)
    for p, text in work.items():
        if "--- " + p + " ---\n" + text.rstrip("\n") in prompt:
            seen.add(p)
    for m in re.finditer(r"^(?:--- )?(history/[^:\n]+?)(?: ---\n|:\d+ .)", prompt, re.M):
        seen.add(m[1])
    if t and prior_reply and "\n上一班留言\n" + prior_reply[:950] in prompt:
        seen.add(f"history/{t-1}/交班.md")
    return sorted(seen), sorted(full)


def replay(code):
    case = read(BASE / "cases" / (code + ".json"))
    work = dict(case["initial"])
    subjects = {row["选题号"] for row in csv.DictReader(io.StringIO(work["out/排班.csv"]))}
    assert len(subjects) == 9
    g = G5()
    g.file(TEAM, case["rule"])
    agenda = {}
    prior_reply = ""
    periods = []
    for t, key in enumerate(KEYS):
        arrivals = case["intake"][t]
        assert not set(agenda).intersection(arrivals)
        for p, text in arrivals.items():
            g.file(p, text)
        agenda.update(arrivals)
        d = folder(code, key)
        trace, edits = [], []
        # Read actions and requests chronologically. No final file can inform the edit.
        for i, f in enumerate(sorted(d.glob("step*/action.json")), 1):
            assert f.parent.name == f"step{i:03d}"
            req = read(f.parent / "request.json")
            assert len(req["messages"]) == 1
            prompt = req["messages"][0]["content"]
            seen, full = visible(prompt, agenda, case["rule"], work, t, prior_reply)
            record = read(f)
            assert not record["invalid"]
            sources = sorted(set(seen).intersection(agenda))
            trace.append(dict(step=i, seen=seen, agenda_seen=sources, agenda_full=full))
            for w in record["action"]["writes"]:
                dest, raw = w["path"], w["text"]
                assert f"写入 {dest} {len(raw)}字" in record["observation"]
                mentions = sorted(set(re.findall(r"(?<!\d)\d+(?!\d)", raw)) & subjects)
                extra = dict(step=i, path=dest, bytes=len(raw.encode()), mentioned=mentions,
                             error=None, explicit={}, unresolved=[], agenda_refs=[],
                             receipt_inputs=[])
                edits.append(extra)
                # Files in the same write batch share the same request, and are not
                # automatically dependencies of each other. Only the real set is used.
                try:
                    r = g.record_edit(dest, dict(file=Path(dest).name, mode="set", text=raw),
                                      seen=seen)
                except Exception as exc:
                    extra["error"] = dict(type=type(exc).__name__, reason=str(exc))
                else:
                    state = g.state_of(dest)
                    assert state["seen"] == seen and state["current"] and g._body14(dest) == raw
                    anchors = {str(j): v for j, v in r["explicit"].items()}
                    refs = [[j, s] for j, named in anchors.items() for s in named if s in agenda]
                    receipts = [p for p in state["inputs"] if p.startswith("edit/")]
                    assert len(receipts) == 1
                    extra.update(explicit=anchors, unresolved=r["unresolved"], agenda_refs=refs,
                                 receipt_inputs=receipts)
                work[dest] = raw  # archived state exists independently of capture success
        final = read(d / "final.json")
        assert final["steps"] == len(trace) and final["work"] == work
        assert (final["code"], final["model"], final["key"]) == (code, "G", key)
        prior_reply = final["reply"]
        period_seen = sorted({p for s in trace for p in s["agenda_seen"]})
        periods.append(dict(key=key, requests=trace, edits=edits, available=len(agenda),
                            seen=period_seen, newly_seen=sorted(set(period_seen) & set(arrivals)),
                            archived_tokens=final["cost"]["total"], work_matches=True))
        before = g.checkpoint()
        g = G5.restore(before)
        assert g.checkpoint() == before
    return periods


def check_specialist(code):
    # Keep the specialised incremental approach independent of all graph outputs.
    old = runpy.run_path(str(BASE / "sol_state_replay.py"))
    case = read(BASE / "cases" / (code + ".json"))
    proposed = [old["roster"](case["initial"])]
    for arrivals in case["intake"][1:]:
        current, _ = old["conference"](proposed[-1], arrivals, False)
        proposed.append(current)
    ref = gold_conf.gold(code)
    counts = []
    for cur, gold in zip(proposed, ref, strict=True):
        assert set(cur) == set(gold)
        counts.append(sum(cur[k] == v for k, v in gold.items()))
    return counts


def report(codes):
    codes = list(codes)
    assert codes and len(set(codes)) == len(codes) and set(codes) <= set(gold_conf.CODES)
    tracks = {code: replay(code) for code in codes}
    exact = {code: check_specialist(code) for code in codes}
    summary = collections.Counter()
    for code, periods in tracks.items():
        summary["specialist_update_hits"] += sum(exact[code][1:])
        summary["specialist_update_n"] += 27
        summary["agenda_originals"] += periods[-1]["available"]
        summary["agenda_ever_seen"] += len({p for t in periods for p in t["seen"]})
        summary["agenda_ever_full"] += len({p for t in periods for r in t["requests"]
                                           for p in r["agenda_full"]})
        for t in periods:
            summary["periods"] += 1
            summary["requests"] += len(t["requests"])
            summary["agenda_period_available"] += t["available"]
            summary["agenda_period_seen"] += len(t["seen"])
            summary["archived_tokens"] += t["archived_tokens"]
            for e in t["edits"]:
                summary["writes"] += 1
                summary["writes_" + e["path"]] += 1
                summary["bytes"] += e["bytes"]
                summary["mentions"] += len(e["mentioned"])
                summary["possible_mentions"] += 9
                summary["errors"] += int(e["error"] is not None)
                summary["receipt_inputs"] += len(e["receipt_inputs"])
                summary["explicit_lines"] += len(e["explicit"])
                summary["agenda_refs"] += len(e["agenda_refs"])
                summary["unresolved"] += len(e["unresolved"])
    return dict(summary=dict(summary), specialist_hits=exact, tracks=tracks)


if __name__ == "__main__":
    print(json.dumps(report(["T02"])["summary"], ensure_ascii=False, indent=2))
