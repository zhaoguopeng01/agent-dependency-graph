"""Offline reconstruction of arXiv:2611.02912v1, Appendix A.7.

One method per call. No model access, data loading, or inference from gold labels.
Local conventions, including the auxiliary proxies, are specified in metrics.md.
"""

from collections import Counter


_DEPTHS = ("D0", "D1", "D2", "D3+")
_STATUSES = {"CURRENT", "STALE", "NEEDS_RECOMPUTE", "HISTORICAL", "UNCERTAIN", "DOWNWEIGHT"}
_RELATIONS = {"DEPENDS_ON", "DERIVED_FROM", "AFFECTS_ACTION"}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _identifier(value):
    return isinstance(value, str) and bool(value) and value == value.strip()


def _index(rows, keys, label):
    _check(isinstance(rows, list) and rows, f"{label}: nonempty list required")
    result = {}
    for i, row in enumerate(rows):
        _check(isinstance(row, dict), f"{label}[{i}]: expected dict")
        key = tuple(row.get(k) for k in keys)
        _check(all(map(_identifier, key)), f"{label}[{i}]: invalid {keys}")
        _check(key not in result, f"{label}: duplicate {key}")
        result[key] = row
    return result


def _items(row, name, width=1):
    values = row.get(name)
    label = f"{row['case_id']} {name}"
    _check(isinstance(values, list), f"{label}: missing or invalid list")
    if width == 1:
        _check(all(map(_identifier, values)), f"{label}: invalid id")
        items = set(values)
    else:
        items = set()
        for value in values:
            _check(isinstance(value, list) and len(value) == width
                   and all(map(_identifier, value)), f"{label}: invalid tuple")
            _check(value[0] != value[1], f"{label}: self-dependency")
            if width == 4:
                _check(value[2] in _RELATIONS and value[3] in {"STRICT", "WEAK"},
                       f"{label}: invalid relation or strength")
            items.add(tuple(value))
    _check(len(items) == len(values), f"{label}: duplicate item")
    return items


def _edges(row, states):
    if "edges" not in row:
        return None
    edges = _items(row, "edges", 4)
    _check(all(a in states and b in states for a, b, _, _ in edges),
           f"{row['case_id']}: unknown edge endpoint")
    return edges


def _percent(numerator, denominator):
    return 100 * numerator / denominator if denominator else None


def _f_scores(counts):
    tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
    return dict(tp=tp, fp=fp, fn=fn, precision=_percent(tp, tp + fp),
                recall=_percent(tp, tp + fn), f1=_percent(2 * tp, 2 * tp + fp + fn))


def score(gold: list[dict], predictions: list[dict]) -> dict:
    """Pool counts per depth across complete runs. Return percentages or None."""
    cases = _index(gold, ("case_id",), "gold")
    results = _index(predictions, ("case_id", "run_id"), "predictions")
    runs = sorted({r for _, r in results})
    unknown = {c for c, _ in results} - {c for c, in cases}
    _check(not unknown, f"unknown cases: {sorted(unknown)}")
    for rows in (gold, predictions):
        _check(len({"edges" in row for row in rows}) == 1, "partial edge coverage")
    compare_edges = "edges" in gold[0] and "edges" in predictions[0]
    strata = {d: Counter() for d in _DEPTHS}
    totals, edge_totals = Counter(), Counter()
    details = []

    for (case_id,), g in sorted(cases.items()):
        depth = g.get("depth")
        _check(type(depth) is int and depth >= 0, f"{case_id}: invalid depth")
        bucket = _DEPTHS[min(depth, 3)]
        subtotal = strata[bucket]
        subtotal["cases"] += 1
        states = _items(g, "states")
        roots = _items(g, "roots")
        # A temporary exception or an uncertain revision can have a structural
        # root without making the previous assertion globally invalid.
        direct = _items(g, "direct_roots") if "direct_roots" in g else roots
        target = _items(g, "targets")
        keep = _items(g, "preserved")
        pairs = _items(g, "strict_pairs", 2)
        reference = _edges(g, states)
        _check(states and (roots | target | keep) <= states, f"{case_id}: invalid state ids")
        _check(direct <= roots, f"{case_id}: direct invalidation outside roots")
        _check(not (roots & target or (direct | target) & keep), f"{case_id}: overlapping labels")
        _check(depth or not target, f"{case_id}: D0 cannot have downstream targets")
        _check(all(a in states and b in states for a, b in pairs), f"{case_id}: unknown strict pair")
        if reference is not None:
            _check(all((a, b, "DEPENDS_ON", "STRICT") in reference for a, b in pairs),
                   f"{case_id}: strict_pairs must be strict DEPENDS_ON edges")

        for run_id in runs:
            label = f"{case_id}/{run_id}"
            p = results.get((case_id, run_id))
            _check(p is not None, f"{label}: missing prediction")
            status = p.get("statuses")
            _check(isinstance(status, dict) and set(status) == states,
                   f"{label}: incomplete or extra statuses")
            _check(all(isinstance(v, str) and v in _STATUSES for v in status.values()),
                   f"{label}: invalid status")
            invalidated = _items(p, "invalidated")
            alt = _items(p, "alt_support")
            predicted_edges = _edges(p, states)
            _check((invalidated | alt) <= states, f"{label}: unknown state id")
            _check(all(status[s] in {"STALE", "NEEDS_RECOMPUTE", "HISTORICAL"}
                       for s in invalidated), f"{label}: unsupported invalidation")
            _check(all(status[s] not in {"STALE", "NEEDS_RECOMPUTE"}
                       for s in states - roots - invalidated), f"{label}: omitted invalidation")

            # Strip only directly revised roots. A spurious modification of any
            # other state is an FP even if it is not in the gold-preserved set.
            predicted = invalidated - roots
            tp, fp, fn = predicted & target, predicted - target, target - predicted
            # Over-invalidation includes gold-preserved scoped roots. A system
            # may omit roots from its list while still explicitly marking stale.
            stale_roots = {s for s in roots if status[s] in {"STALE", "NEEDS_RECOMPUTE"}}
            over = (invalidated | stale_roots) & keep
            activated = {(a, b) for a, b in pairs if status[a] != "CURRENT" and b not in alt}
            violations = {(a, b) for a, b in activated if status[b] == "CURRENT"}
            root_changed = {s for s in direct if status[s] != "CURRENT"}
            subtotal.update(observations=1, tp=len(tp), fp=len(fp), fn=len(fn))
            totals.update(over=len(over), preserved=len(keep), under=len(fn), targets=len(target),
                          activated=len(activated), violations=len(violations),
                          roots=len(roots), direct_roots=len(direct), root_noncurrent=len(root_changed))
            detail = dict(case_id=case_id, run_id=run_id, depth=depth, bucket=bucket,
                          tp_ids=sorted(tp), fp_ids=sorted(fp), fn_ids=sorted(fn),
                          over_ids=sorted(over), root_noncurrent_ids=sorted(root_changed),
                          activated=[list(pair) for pair in sorted(activated)],
                          violations=[list(pair) for pair in sorted(violations)])
            if compare_edges:
                counts = dict(tp=len(predicted_edges & reference), fp=len(predicted_edges - reference),
                              fn=len(reference - predicted_edges))
                edge_totals.update(counts)
                detail["edge_counts_proxy"] = counts
            details.append(detail)

    by_depth = {
        d: dict(cases=v["cases"], observations=v["observations"], **_f_scores(v))
        for d, v in strata.items()
    }
    positive = [by_depth[d] for d in _DEPTHS[1:]]
    all_f1 = None
    if all(v["f1"] is not None for v in positive):
        all_f1 = sum(v["f1"] * v["cases"] for v in positive) / sum(v["cases"] for v in positive)
    return dict(
        cases=len(cases), run_ids=runs, observations=len(results), by_depth=by_depth, all_f1=all_f1,
        over_inv=_percent(totals["over"], totals["preserved"]),
        under_inv=_percent(totals["under"], totals["targets"]),
        cvr=_percent(totals["violations"], totals["activated"]), counts=dict(totals),
        root_noncurrent_proxy=_percent(totals["root_noncurrent"], totals["direct_roots"]),
        edge_f1_proxy=_f_scores(edge_totals)["f1"] if compare_edges else None,
        edge_counts_proxy=dict(edge_totals) if compare_edges else None, detail=details,
    )
