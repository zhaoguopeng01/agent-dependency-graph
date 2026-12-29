"""One sealed G5.5 run. Pure post-seal computation, no file/model access.

Call assess only after independently checking the original v5 digest and the
ledger. A missing / ambiguous case contributes no prediction. Bounds use just
the sizes of the reference sets for all unresolved cases, never guesses.
"""
from collections import Counter

from sg.align import AlignmentError, align
from sg.gold import make_gold
from sg.inputs import IDS, demand
from sg.metrics import score
from paired import _common, _FIELDS, _require_prediction

DEPTHS = ("D0", "D1", "D2", "D3+")


def _bucket(g):
    return DEPTHS[min(g["depth"], 3)]


def _range(lo, hi, denominator):
    return dict(lower=100 * lo / denominator if denominator else None,
                upper=100 * hi / denominator if denominator else None)


def _bounds(gold, unresolved, observed):
    """Sharp coordinate-wise ranges when a whole failed case is unknown.

    Strip all structural roots for F1. Targets can become hits or misses.
    Every other non-root can become a false positive, even when it is not
    preserved. A preserved root counts in the separate over-invalidation rate.
    The full target count fixes the denominator of the under-invalidation rate.
    """
    grouped = {}
    free_targets = free_preserved = total_targets = total_preserved = 0
    for depth in DEPTHS:
        group = [g for g in gold if _bucket(g) == depth]
        unknown = [g for g in group if g["case_id"] in unresolved]
        counts = observed["by_depth"][depth] if observed else Counter()
        tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
        t = sum(len(g["targets"]) for g in unknown)
        n = sum(len(g["states"]) - len(g["roots"]) - len(g["targets"]) for g in unknown)
        p = sum(len(g["preserved"]) for g in unknown)
        free_targets += t
        free_preserved += p
        total_targets += sum(len(g["targets"]) for g in group)
        total_preserved += sum(len(g["preserved"]) for g in group)
        # F1 increases with TP and decreases with FP for fixed target count.
        # If even one completion can have 0/0, do not assert a numeric interval.
        base = 2 * tp + fp + fn
        lower = 200 * tp / (base + t + n) if base + t else None
        upper = 200 * (tp + t) / (base + 2 * t) if base + t else None
        grouped[depth] = dict(cases=len(group), unresolved=len(unknown),
                              known_tp=tp, known_fp=fp, known_fn=fn,
                              free_targets=t, free_non_target_non_roots=n,
                              free_preserved=p, lower=lower, upper=upper)
    positive = [grouped[d] for d in DEPTHS[1:]]

    def weighted(key):
        if not all(group["cases"] and group[key] is not None for group in positive):
            return None
        return sum(g["cases"] * g[key] for g in positive) / sum(g["cases"] for g in positive)

    counts = observed["counts"] if observed else Counter()
    demand(counts["targets"] + free_targets == total_targets and
           counts["preserved"] + free_preserved == total_preserved,
           "Missing denominator contribution")
    return dict(
        scope="full_roster_logical_ranges_percent",
        method=("Whole unresolved cases unknown. In each layer use known TP=a, FP=b, FN=c, "
                "unresolved targets=t, other unresolved non-roots=n. "
                "F1_min=200a/(2a+b+c+t+n), F1_max=200(a+t)/(2a+b+c+2t). "
                "Weight D1/D2/D3+ by full case counts. Undefined denominator gives null. "
                "Each error count ranges from known errors to known plus unresolved eligible "
                "states over the fixed full denominator. No imputation or confidence claim."),
        by_depth=grouped, all_f1=dict(lower=weighted("lower"), upper=weighted("upper")),
        over_inv=_range(counts["over"], counts["over"] + free_preserved, total_preserved),
        under_inv=_range(counts["under"], counts["under"] + free_targets, total_targets),
        counts=dict(preserved=total_preserved, targets=total_targets, free_preserved=free_preserved,
                    free_targets=free_targets, observed_over=counts["over"], observed_under=counts["under"]))


def _measure(rows, predictions, run_id):
    demand(type(run_id) is str and run_id and run_id.strip() == run_id, "Invalid run ID")
    demand(type(predictions) is list, "Require a prediction list")
    gold = make_gold(rows)
    cases = {r["case_id"]: r for r in rows}
    view = dict(run_ids=[run_id], observations={
        case: dict(history_ids=[h["id"] for h in r["history"]]) for case, r in cases.items()})
    indexed = {}
    for pred in predictions:
        demand(type(pred) is dict and set(pred) == _FIELDS and pred["alt_support"] is None,
               "Illegal prediction shape or unsupported support input")
        case = pred["case_id"]
        demand(pred["run_id"] == run_id and type(case) is str and case in cases and case not in indexed,
               "Wrong run or unknown/duplicate case")
        indexed[case] = pred

    failures, matched, reference = [], [], []
    for g in gold:
        case = g["case_id"]
        problem = dict(case_id=case, depth=g["depth"], bucket=_bucket(g))
        if case not in indexed:
            failures.append(problem | dict(code="missing_prediction"))
            continue
        pred = indexed[case]
        try:
            # Same neutral adapter as paired._assess. No support-dependent
            # statistic is active, and sealed records are never edited.
            mapped = align(cases[case], pred | {"alt_support": []})
        except AlignmentError as exc:
            if exc.code in {"bad_reference", "ambiguous_reference", "missing_reference", "wrong_version"}:
                raise
            failures.append(problem | dict(code=exc.code, reason=str(exc)))
            continue
        _require_prediction(pred, view, False)
        matched.append(mapped)
        reference.append({k:v for k,v in g.items() if k != "edges"} | {"strict_pairs": []})

    actual = _common(score(reference, matched)) if matched else None
    unknown = {f["case_id"] for f in failures}
    demand(len(matched) + len(unknown) == len(rows), "Roster coverage mismatch")
    coverage = dict(cases=len(rows), submitted=len(predictions), aligned=len(matched),
                    unresolved=len(unknown), failures_by_code=dict(Counter(f["code"] for f in failures)),
                    by_depth={})
    for depth in DEPTHS:
        total = sum(_bucket(g) == depth for g in gold)
        codes = Counter(f["code"] for f in failures if f["bucket"] == depth)
        coverage["by_depth"][depth] = dict(cases=total, aligned=total - sum(codes.values()),
                                           unresolved=sum(codes.values()), failures_by_code=dict(codes))
    return dict(method="G5.5", run_id=run_id, complete=not failures, coverage=coverage,
                failures=failures, scores=actual if not failures else None,
                aligned_diagnostics=actual if failures else None,
                bounds=_bounds(gold, unknown, actual) if failures else None)


def assess(rows, predictions, run_id):
    """Require every reference row, in v5 order. Reject cross-run or duplicate records."""
    demand(type(rows) is list and all(type(x) is dict for x in rows) and
           [r.get("case_id") for r in rows] == IDS, "Expected full StateChangeBench-v5 roster")
    return _measure(rows, predictions, run_id)
