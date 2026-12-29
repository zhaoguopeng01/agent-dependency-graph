"""Held-out conference scoring only. Never load this module for predictions."""
import csv
import hashlib
import io
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parents[3] / "04_第三阶段" / "开发实验_v3"
CODES = ("T02", "T03", "T04", "T05", "T06")


def _read(path):
    return json.loads((BASE / path).read_bytes())


def _source(code):
    if code not in CODES:
        raise ValueError(code)
    entry, = (z for z in _read("selection.json") if z["code"] == code)
    return entry


def paths():
    """All archived inputs, including the independent evaluator, for sealing."""
    fixed = ["independent.py", "selection.json", "assessment/replication.json"]
    for code in CODES:
        fixed.extend([f"cases/{code}.json", f"assessment/{code}.json"])
        fixed.extend(i["path"] for i in _source(code)["observations"])
    return [BASE / item for item in fixed]


def gold(code):
    """Reconstruct from the dated raw feeds with the original independent grader."""
    if not __debug__:
        raise RuntimeError("Original checks require Python assertions enabled")
    entry = _source(code)
    for ref in entry["observations"]:
        if hashlib.sha256((BASE / ref["path"]).read_bytes()).hexdigest() != ref["sha"]:
            raise ValueError(ref["path"])
    case = _read(f"cases/{code}.json")
    adjudication = _read(f"assessment/{code}.json")
    # Use only meeting(). Running the archive's __main__ could write an absent file.
    grader = runpy.run_path(str(BASE / "independent.py"))
    result = grader["meeting"](entry, case, adjudication)
    if len(result) != 4 or result != _read("assessment/replication.json")[code]:
        raise ValueError(f"Archived oracle mismatch for {code}")
    return result


def diagnose(code):
    """Look for assignment changes while the topic's own listing stays fixed."""
    snapshots = gold(code)
    own = []
    for layer in _read(f"cases/{code}.json")["intake"]:
        last = max(layer, key=lambda s: int(s.split("/")[1].split("_")[0]))
        rows = list(csv.reader(io.StringIO(layer[last]), delimiter="\t"))[2:]
        own.append({k: sorted(row[1:5] for row in rows if row[0] == k)
                    for k in snapshots[0]})
    peer_changes = []
    changed = []
    for t in range(1, 4):
        old, new = snapshots[t - 1], snapshots[t]
        changed.append(sum(new[k] != old[k] for k in old))
        for k in old:
            if old[k][-1] == new[k][-1] or own[t - 1][k] != own[t][k]:
                continue
            if len(own[t][k]) != 1:
                raise ValueError((code, t, k, "unexpected status change"))
            peers = [j for j in old if j != k and old[j][0] == old[k][0]
                     and own[t - 1][j] != own[t][j]]
            if not peers:
                raise ValueError((code, t, k, "no affected peer"))
            peer_changes.append((t, k, peers))
    return {"changed": changed, "peer_only": peer_changes,
            "pending": sum(row[-1] == "待核" for s in snapshots for row in s.values())}


if __name__ == "__main__":
    print("inputs", len(paths()))
    for code in CODES:
        print(code, diagnose(code))
