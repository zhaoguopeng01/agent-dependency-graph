"""Evaluation only, called by the seal verifier after the last five-arm commitment.

No provider access, label repair, record replacement, or matching by text.
An incomplete roster fails closed BEFORE reading annotations. Records documenting
a failed attempt still belong to the roster. They carry no inferred labels.
"""
from collections import Counter
from itertools import combinations
import math

from fairbench import METHODS
from fairbench.common import CASES, LOCK, DEPTHS, digest, locked, require, scorers, strict_loads
from fairbench.recount import crosscheck

ORDER = ("g60", "cup_cascade", "stategraph", "full_context", "edge_cascade")
CASES_V5 = tuple(f"SCB_{i:03d}" for i in range(1, 51))
OUTPUT = {"case_id", "run_id", "observations", "statuses", "invalidated", "alt_support"}
TRIAL = "r1"
BOOT_DRAWS = 10000
SWAPS = 20000
SEED = 20261224
POS = DEPTHS[1:]


def _roster(records, ids):
    require(set(ORDER) == set(METHODS), "offline/live method registry mismatch")
    require(isinstance(records, list) and len(records) == len(ids)*len(ORDER),
            "five methods and one sealed attempt per case required")
    table = {name:{} for name in ORDER}
    for record in records:
        require(isinstance(record, dict) and {"method","case_id","run_id","prediction","error"}
                <= record.keys(), "malformed receipt")
        name, key = record["method"], record["case_id"]
        require(isinstance(name,str) and name in table and record["run_id"] == TRIAL
                and key in ids and key not in table[name], "unregistered or repeated attempt")
        require(record["error"] is None or isinstance(record["error"], str), "invalid error field")
        table[name][key] = record
    require(all(set(v) == set(ids) for v in table.values()), "missing method, case or round")
    return table


def _category(err):
    # Only for coverage diagnosis. Never changes how any attempt is scored.
    e = err.lower()
    if e in {"budget", "transport", "rate_limit", "response", "validation", "protocol",
             "missing", "shared_failure", "internal", "ambiguous_source", "ranking",
             "api_error", "model_policy", "timeout", "paused"}:
        return e
    for family, markers in (
        ("budget", ("budget", "ceiling", "cap exceeded", "allowance")),
        ("timeout", ("timeout", "timed out")),
        ("transport", ("http", "network", "connect", "rate_limit", "status code", "timeout")),
        ("embedding", ("retriev", "vector", "embedding", "ranking")),
        ("source", ("source", "origin", "quote", "evidence", "provenance", "span")),
        ("alignment", ("align", "mapping", "node id", "observation id")),
        ("structure", ("json", "validation", "schema", "missing field", "parse", "format")),
    ):
        if any(t in e for t in markers):
            return family
    return "runtime"


def _one(row, gold, rec, align, score):
    pred, err = rec["prediction"], rec["error"]
    if err is not None:
        return None, {"stage":"execution", "code":_category(err), "error_sha256":digest(err),
                      "partial_prediction_ignored":pred is not None}
    if pred is None:
        return None, {"stage":"execution","code":"no_prediction"}
    try:
        require(isinstance(pred,dict) and OUTPUT <= pred.keys() <= OUTPUT | {"edges"},
                "invalid output columns")
        require(pred["case_id"] == rec["case_id"] and pred["run_id"] == rec["run_id"],
                "prediction belongs to another attempt")
        mapped = align(row, pred)
        local = score([gold],[mapped])
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        reason = getattr(exc,"code","invalid_prediction")
        failure = {"stage":"projection", "code":reason, "error_sha256":digest(str(exc))}
        if reason in {"incomplete_alignment","duplicate_source"}:
            sources = Counter(pred["observations"].values())
            wanted = {s["evidence_id"] for s in row["old_states"]}
            failure.update(missing_sources=sorted(wanted - sources.keys()),
                           extra_sources=sorted(sources.keys() - wanted),
                           duplicate_sources=sorted(k for k,n in sources.items() if n > 1))
        return None, failure
    # Recount failures indicate a broken evaluator, not a missing model output.
    crosscheck([row],[pred],local)
    detail = local["detail"][0]
    ref = {s["evidence_id"]:s["state_id"] for s in row["old_states"]}
    mapping = [{"node":k,"source":s,"state":ref[s]} for k,s in sorted(pred["observations"].items())]
    facts = {k:detail[k] for k in ("case_id","run_id","bucket","tp_ids","fp_ids","fn_ids","over_ids")}
    facts.update({k:len(facts[k+"_ids"]) for k in ("tp","fp","fn","over")})
    facts.update(targets=len(gold["targets"]), preserved=len(gold["preserved"]),
                 mapping=mapping, root_ids=gold["roots"], direct_root_ids=gold["direct_roots"],
                 statuses=mapped["statuses"], invalidated=sorted(mapped["invalidated"]))
    facts["exact_downstream_set"] = facts["fp"] + facts["fn"] == 0
    return (pred,mapped,facts), None


def _bucket(gold):
    return DEPTHS[min(3,gold["depth"])]


def _coverage(data, failures, gold):
    details = [v[2] for v in data.values()]
    depths = {}
    for b in DEPTHS:
        keys = {key for key,g in gold.items() if _bucket(g) == b}
        ds = [data[k][2] for k in sorted(keys & data.keys())]
        depths[b] = {"total":len(keys),"aligned":len(ds),"failed":len(keys)-len(ds),
                     **{k:sum(x[k] for x in ds) for k in
                        ("tp","fp","fn","over","targets","preserved")}}
    return {"aligned":len(data), "failed":len(failures), "by_depth":depths,
            "failure_counts":dict(Counter(f["stage"]+"/"+f["code"] for f in failures)),
            "failures":failures, "detail":details}


def _rate(a,b):
    return 100*a/b if b else None


def _bounds(gold, observed):
    # Extremize each metric over all completions of unavailable *whole* cases.
    # Structural roots never contribute FP to F1. Even a preserved root can be over-invalidated.
    totals = Counter()
    by_depth = {}
    for depth in DEPTHS:
        n = Counter()
        for key,g in gold.items():
            if _bucket(g) != depth:
                continue
            n["cases"] += 1
            n["targets"] += len(g["targets"])
            n["preserved"] += len(g["preserved"])
            if key in observed:
                d = observed[key][2]
                for metric in ("tp","fp","fn","over"):
                    n[metric] += d[metric]
            else:
                n["unknown_cases"] += 1
                n["unknown_targets"] += len(g["targets"])
                n["unknown_preserved"] += len(g["preserved"])
                n["unknown_possible_fp"] += len(set(g["states"])-set(g["roots"])-set(g["targets"]))
        totals.update(n)
        tp, u = n["tp"], n["unknown_targets"]
        require(tp+n["fn"]+u == n["targets"], "incomplete target accounting")
        low = _rate(2*tp, n["targets"] + tp + n["fp"] + n["unknown_possible_fp"])
        high = _rate(2*(tp+u), n["targets"] + tp+u + n["fp"])
        by_depth[depth] = {"f1": [low, high] if depth in POS else None,
                           **{k:n[k] for k in ("cases","unknown_cases","targets","unknown_targets",
                                               "preserved","unknown_preserved","unknown_possible_fp",
                                               "tp","fp","fn","over")}}
    values = [by_depth[b] for b in POS]
    npos = sum(x["cases"] for x in values)
    endpoints = [sum(x["cases"]*x["f1"][i] for x in values)/npos
                 if npos and all(x["f1"][i] is not None for x in values) else None
                 for i in range(2)]
    return {"by_depth":by_depth, "all_f1":endpoints,
            "over_inv":[_rate(totals["over"]+x,totals["preserved"])
                        for x in (0,totals["unknown_preserved"])],
            "under_inv":[_rate(totals["fn"]+x,totals["targets"])
                         for x in (0,totals["unknown_targets"])],
            "scope":"logical bounds, no imputed predictions or confidence claims"}


def _aggregate(keys, data, rows, gold, score):
    if not keys:
        return None
    raw = [data[k][0] for k in keys]
    aligned = [data[k][1] for k in keys]
    result = score([gold[k] for k in keys], aligned)
    crosscheck([rows[k] for k in keys],raw,result)
    summary = {k:result[k] for k in ("cases","by_depth","all_f1","over_inv","under_inv")}
    summary["counts"] = {k:result["counts"][k] for k in ("over","preserved","under","targets")}
    return summary


def _intersection(names, valid, rows, gold, score):
    keys = [k for k in rows if all(k in valid[m] for m in names)]
    summaries = {m:_aggregate(keys,valid[m],rows,gold,score) for m in names} if keys else {}
    return {"case_ids":keys,"cases":len(keys),"scores":summaries,
            "by_depth":{d:sum(_bucket(gold[k])==d for k in keys) for d in DEPTHS},
            "scope":"jointly readable cases only, conditional, not an independent comparison"}


def _paired(keys, left, right, observed):
    """Joint case resampling within each depth. All metrics reevaluated from counts."""
    import numpy as np
    rng = np.random.Generator(np.random.PCG64(SEED))
    cells = []
    for d in POS:
        sub = [k for k in keys if left[k][2]["bucket"] == d]
        block = np.array([[[arm[key][2][v] for v in ("tp","fp","fn")] for arm in (left,right)]
                          for key in sub],dtype=np.int64).reshape((-1,2,3))
        if not len(block):
            return {"delta_f1_pp":None, "reason":"positive depth absent"}
        cells.append(block)
    if observed is None:
        return {"delta_f1_pp":None, "reason":"undefined observed F1"}

    def gap(totals):
        n = sum(len(block) for block in cells)
        score = 0.
        with np.errstate(divide="ignore",invalid="ignore"):
            for block,s in zip(cells,totals,strict=True):
                score += len(block)/n * (200*s[...,0]/(2*s[...,0]+s[...,1]+s[...,2]))
        return score[...,0]-score[...,1]

    point = float(gap([x.sum(axis=0) for x in cells]))
    require(math.isclose(point,observed,rel_tol=0,abs_tol=1e-10), "paired point estimate drift")
    draws = [block[rng.integers(0,len(block),size=(BOOT_DRAWS,len(block)))].sum(axis=1)
             for block in cells]
    sampled = gap(draws)
    valid = sampled[np.isfinite(sampled)]
    invalid = BOOT_DRAWS-len(valid)
    ci = [float(z) for z in np.quantile(valid,[.025,.975])] if len(valid) else None
    # Sensitivity to undefined bootstrap draws. Bound them at the full delta range.
    if invalid:
        lo = float(np.quantile(np.r_[valid,np.full(invalid,-100.)],.025))
        hi = float(np.quantile(np.r_[valid,np.full(invalid,100.)],.975))
        sensitivity = [lo,hi]
    else:
        sensitivity = ci
    changed = [np.flatnonzero(np.any(x[:,0] != x[:,1],axis=1)) for x in cells]
    k = sum(len(idx) for idx in changed)
    exact = k <= 15
    size = (1 << k) if exact else SWAPS
    if exact:
        flags = ((np.arange(size)[:,None] >> np.arange(k)[None,:]) & 1)
    else:
        flags = rng.integers(0,2,size=(size,k))
    mixed, start = [], 0
    for cell, idx in zip(cells,changed,strict=True):
        # Exchange the complete state-count vector of both methods for each sampled case.
        diff = cell[idx,1] - cell[idx,0]
        offset = flags[:,start:start+len(idx)] @ diff
        mixed.append(cell.sum(axis=0) + np.stack((offset,-offset),axis=1))
        start += len(idx)
    exchanged = gap(mixed)
    ok = np.isfinite(exchanged)
    tail = int(np.count_nonzero(np.abs(exchanged[ok]) >= abs(point)-1e-10))
    p = ((tail + int(not exact))/(int(ok.sum())+int(not exact)) if ok.all() else None)
    return {"delta_f1_pp":point, "bootstrap_95_pp":ci,"bootstrap_undefined":invalid,
            "bootstrap_undefined_sensitivity_pp":sensitivity,
            "different_count_vectors":k, "two_sided_unadjusted_p":p,
            "exchange_undefined":int((~ok).sum()),"exchange_draws":size, "exchange_exact":exact}


def _evaluate(table, raw_rows):
    make_gold, align, score = scorers()
    rows = {r["case_id"]:r for r in raw_rows}
    gold = {g["case_id"]:g for g in make_gold(raw_rows)}
    require(all(set(table[m])==set(rows) for m in ORDER), "roster/reference drift")
    valid, coverage, bounds = {}, {}, {}
    for name in ORDER:
        data, failures = {}, []
        for key, row in rows.items():
            one, failed = _one(row,gold[key],table[name][key],align,score)
            if failed:
                failures.append({"case_id":key,"depth":_bucket(gold[key]),**failed})
            else:
                data[key] = one
        valid[name] = data
        coverage[name] = _coverage(data,failures,gold)
        bounds[name] = _bounds(gold,data)
    common = _intersection(ORDER,valid,rows,gold,score)
    complete = common["cases"] == len(rows)
    eligible = complete and all(s["all_f1"] is not None for s in common["scores"].values())
    pairs = {}
    for a,b in combinations(ORDER,2):
        pair = _intersection((a,b),valid,rows,gold,score)
        out = pair["scores"]
        delta = None
        if out and all(v["all_f1"] is not None for v in out.values()):
            delta = out[a]["all_f1"]-out[b]["all_f1"]
        pair.update(left=a,right=b,paired=_paired(pair["case_ids"],valid[a],valid[b],delta))
        # Concordance counts use whole sets on positive depths, including empty targets.
        # They cannot be transformed into the weighted primary endpoint.
        agreement = {"both_exact":0,"left_only":0,"right_only":0,"neither":0}
        flags = {(True,True):"both_exact", (True,False):"left_only",
                 (False,True):"right_only", (False,False):"neither"}
        for key in pair["case_ids"]:
            if _bucket(gold[key]) in POS:
                agreement[flags[tuple(valid[m][key][2]["exact_downstream_set"] for m in (a,b))]] += 1
        pair["positive_depth_exact_sets"] = agreement
        lo_a, hi_a = bounds[a]["all_f1"]
        lo_b, hi_b = bounds[b]["all_f1"]
        pair["full_grid_outer_bounds_pp"] = ([lo_a-hi_b, hi_a-lo_b] if None not in
                                              (lo_a,hi_a,lo_b,hi_b) else None)
        pairs[a+"__"+b] = pair
    return {"eligible":eligible, "scores":common["scores"] if eligible else {},
            "scope":"SCB v5 local strict five-arm single-run, development-exposed",
            "errors":[] if eligible else ["all-arm complete alignment or defined primary endpoint missing"],
            "reference_cases":len(rows),"coverage":coverage,"bounds":bounds,
            "common":common,"pairs":pairs,
            "uncertainty":{"seed":SEED,"bootstrap_draws":BOOT_DRAWS,
                           "monte_carlo_exchange_draws":SWAPS,
                           "interpretation":"exploratory paired diagnostics, unadjusted, conditional on readability"}}


def judge(records: list[dict]) -> dict:
    """Called only AFTER validating the shared plan, all attempts, receipts and seals."""
    try:
        table = _roster(records,CASES_V5)
    except (KeyError, TypeError, ValueError) as exc:
        return {"eligible":False, "scores":{}, "errors":[str(exc)],"scope":"invalid roster"}
    raw_rows = [strict_loads(line) for line in locked(CASES).splitlines()]
    require(tuple(r["case_id"] for r in raw_rows)==CASES_V5, "reference order drift")
    result = _evaluate(table,raw_rows)
    result["reference_sha256"] = LOCK[CASES]
    return result

