"""Independent recount from raw observation IDs. No sg.align or projected gold inputs."""
from collections import Counter
from fractions import Fraction
from math import isclose

from .common import DEPTHS, require


def _percent(a, b):
    return Fraction(100 * a, b) if b else None


def _same(value, expected, label):
    valid = value is None if expected is None else (
        value is not None and isclose(value, float(expected), rel_tol=0, abs_tol=1e-10))
    require(valid, f"independent recount mismatch: {label}")


def crosscheck(rows, predictions, result):
    references = {row["case_id"]: row for row in rows}
    details = {(r["case_id"], r["run_id"]): r for r in result["detail"]}
    by_depth = {d: Counter() for d in DEPTHS}
    totals = Counter()
    for row in rows:
        by_depth[row["depth_stratum"].replace("_PLUS", "+")]["cases"] += 1
    for p in predictions:
        row = references[p["case_id"]]
        bucket = row["depth_stratum"].replace("_PLUS", "+")
        depth = by_depth[bucket]
        depth["observations"] += 1
        expected = {field: [] for field in ("tp_ids", "fp_ids", "fn_ids", "over_ids")}
        lookup = {obs: node for node, obs in p["observations"].items()}
        for old in row["old_states"]:
            state = old["state_id"]
            node = lookup[old["evidence_id"]]
            root = state == row["gold_topology"]["root_state_id"]
            selected = node in p["invalidated"]
            target = state in row["gold_propagated_invalidated_states"]
            if not root:
                key = {(True, True): "tp", (True, False): "fp",
                       (False, True): "fn"}.get((selected, target))
                if key:
                    expected[key + "_ids"].append(state)
                    depth[key] += 1
            totals["targets"] += int(target)
            totals["under"] += int(target and not selected)
            if state in row["gold_keep_states"]:
                totals["preserved"] += 1
                if selected or (root and p["statuses"][node] in {"STALE", "NEEDS_RECOMPUTE"}):
                    totals["over"] += 1
                    expected["over_ids"].append(state)
        actual = details[(p["case_id"], p["run_id"])]
        for field, ids in expected.items():
            require(sorted(ids) == actual[field], f"wrong {field} on {p['case_id']}/{p['run_id']}")
    numerator = denominator = 0
    defined = True
    for bucket, count in by_depth.items():
        row = result["by_depth"][bucket]
        for key in ("cases", "observations", "tp", "fp", "fn"):
            require(count[key] == row[key], f"{bucket}: mismatch {key}")
        f = _percent(2 * count["tp"], 2 * count["tp"] + count["fp"] + count["fn"])
        _same(row["f1"], f, bucket)
        if bucket != "D0":
            defined &= f is not None
            numerator += count["cases"] * (f or 0)
            denominator += count["cases"]
    _same(result["all_f1"], numerator / denominator if defined else None, "all_f1")
    for key in ("over", "preserved", "under", "targets"):
        require(result["counts"][key] == totals[key], f"wrong count {key}")
    _same(result["over_inv"], _percent(totals["over"], totals["preserved"]), "over_inv")
    _same(result["under_inv"], _percent(totals["under"], totals["targets"]), "under_inv")
