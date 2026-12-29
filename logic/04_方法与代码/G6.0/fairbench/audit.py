"""Reference-only checks for v5. No candidate states and no scoring of v5 predictions."""
from collections import Counter
from fractions import Fraction

from .common import CASES, DEPTHS, LOCK, PAPER, ROOT, locked, require, scorers, strict_loads


def _bounds(paper_row, counts):
    # Fractions avoid binary rounding and favour compatibility at both interval endpoints.
    def hi(value):
        return Fraction(str(value)) + Fraction(1, 20)

    positive = DEPTHS[1:]
    affected = sum(counts[d]["targets"] for d in positive)
    keep = sum(c["preserved"] for c in counts.values())
    other = sum(counts[d]["other_nonroot"] for d in positive)
    needed = affected * (1 - hi(paper_row["under_inv"]) / 100)
    price = {d: 200 / hi(paper_row["by_depth"][d]) - 1 for d in positive}
    # Minimise FP under a relaxation: fractional TP, no non-negativity constraint on
    # each implied FP. Cheapest TP first. This is a lower bound, not a fitted run.
    lower = -affected
    tp = {}
    for d in sorted(positive, key=price.get):
        tp[d] = min(needed, counts[d]["targets"])
        lower += tp[d] * price[d]
        needed -= tp[d]
    upper = keep * hi(paper_row["over_inv"]) / 100 + other
    # Liberal sensitivity bound, holding all other denominators fixed. Additional
    # preserved roots already draw from the same over-invalidation allowance.
    extra = sum(counts[d]["nonpreserved_indirect_roots"] +
                counts[d]["history"] - counts[d]["states"] for d in positive)
    return {"relaxed_tp": {d: float(tp[d]) for d in positive},
            "fp_lower": float(lower), "fp_upper": float(upper),
            "incompatible_under_local_assumptions": lower > upper,
            "fp_upper_direct_only_plus_unmapped": float(upper + extra),
            "still_incompatible": lower > upper + extra}


def audit_v5():
    rows = [strict_loads(line) for line in locked(CASES).splitlines()]
    ref = strict_loads(locked(PAPER))
    make_gold, _, _ = scorers()
    gold = make_gold(rows)
    counts = {d: Counter() for d in DEPTHS}
    require([r["case_id"] for r in rows] == [f"SCB_{i:03d}" for i in range(1, 51)], "batch drift")
    for row, g in zip(rows, gold, strict=True):
        states = {s["state_id"] for s in row["old_states"]}
        ids = [h["id"] for h in row["history"]]
        evidence = {s["evidence_id"] for s in row["old_states"]}
        require(len(evidence) == len(states) and len(ids) == len(set(ids))
                and evidence <= set(ids) and row["new_observation"]["id"] not in ids,
                "invalid historical evidence mapping")
        root = {row["gold_topology"]["root_state_id"]}
        targets = set(row["gold_propagated_invalidated_states"])
        keep = set(row["gold_keep_states"])
        require((set(g["states"]), set(g["roots"]), set(g["preserved"]), set(g["targets"]))
                == (states, root, keep, targets), "projection disagreement")
        counts[DEPTHS[min(3, g["depth"])]].update(
            cases=1, history=len(ids), states=len(states), roots=len(root), targets=len(targets),
            preserved=len(keep), scoped_roots=len(root & keep), empty_targets=int(not targets),
            other_nonroot=len(states - root - keep - targets),
            nonpreserved_indirect_roots=len(root - set(g["direct_roots"]) - keep))
    totals = {k: sum(c[k] for c in counts.values()) for k in counts["D0"]}
    require((totals["history"], totals["states"], totals["roots"], totals["targets"],
             totals["preserved"], totals["scoped_roots"]) == (206, 205, 50, 52, 99, 5),
            "v5 population drift")
    require([(c["cases"], c["targets"], c["empty_targets"], c["other_nonroot"])
             for c in counts.values()] == [(10, 0, 10, 0), (15, 8, 7, 2),
                                          (15, 23, 2, 2), (10, 21, 2, 5)],
            "stratum drift")
    baselines = {p["method"]: p for p in ref["methods"]}
    return {"scope": "reference_only_no_predictions", "by_depth": counts, "totals": totals,
            "reference_sha256": {str(p.relative_to(ROOT)): h for p, h in LOCK.items()},
            "E010": {name: _bounds(baselines[name], counts)
                     for name in ("CUPMem + Cascade", "StateGraph")},
            "paper_comparison": "external_reference_only"}


if __name__ == "__main__":
    import json
    print(json.dumps(audit_v5(), ensure_ascii=False, indent=2))
