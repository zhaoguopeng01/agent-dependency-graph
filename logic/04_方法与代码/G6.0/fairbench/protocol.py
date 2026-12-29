"""Synthetic-only, all-or-none scoring under a precommitted five-method protocol."""
from copy import deepcopy
from itertools import product

from .common import canonical, digest, implementation_digest, require, scorers
from .recount import crosscheck


IDENTITIES = {
    "g60": "G6.0 local",
    "cup_cascade": "CUPMem + Cascade local reconstruction",
    "stategraph": "StateGraph V3 local reconstruction",
    "full_context": "Full-context control, local",
    "edge_cascade": "Matched-extraction edge control, local",
}
METHODS = tuple(IDENTITIES)
OFFLINE = {"mode": "synthetic_offline", "model": None, "reasoning": None, "tokens": 0,
           "cost_microusd": 0, "stop": "after_update_before_query", "semantic_retries": 0}
FIELDS = {"case_id", "run_id", "observations", "statuses", "invalidated", "alt_support"}


def _ids(values):
    return (isinstance(values, (tuple, list)) and len(values) > 0
            and all(isinstance(x, str) and x and x.strip() == x for x in values)
            and len(set(values)) == len(values))


def input_digest(row):
    """Commit only the ordered authorised task observations, never reference fields."""
    history = row["history"]
    require(isinstance(history, list) and history, "history missing")
    request = {"history": history, "new_observation": row["new_observation"]}
    records = history + [row["new_observation"]]
    require(all(isinstance(r, dict) and set(r) == {"id", "text"}
                and isinstance(r["text"], str) and r["text"].strip() for r in records),
            "observation must contain only id and nonempty text")
    require(_ids([r["id"] for r in records]), "duplicate or invalid source ID")
    return digest(request)


def make_plan(rows, run_ids, *, methods=METHODS, max_calls=128):
    """Evaluation-side plan, locked before release of the synthetic task inputs."""
    require(isinstance(rows, list) and rows, "empty reference")
    ids = [r["case_id"] for r in rows]
    require(_ids(ids) and all(not x.upper().startswith("SCB_") for x in ids),
            "only unique synthetic cases are permitted")
    require(_ids(run_ids), "invalid run register")
    require(_ids(methods) and len(methods) >= 2 and set(methods) <= set(METHODS),
            "register at least two distinct local methods")
    require(type(max_calls) is int and max_calls > 0, "invalid call ceiling")
    plan = {"protocol": "SCB-local-v5-offline-1", "settings": dict(OFFLINE),
            "implementation_sha256": implementation_digest(),
            "methods": {name: IDENTITIES[name] for name in methods}, "run_ids": list(run_ids),
            "inputs": {r["case_id"]: input_digest(r) for r in rows},
            "max_calls_per_case_run_method": max_calls, "reference_digest": digest(rows)}
    return {**plan, "sha256": digest(plan)}


def _verify_plan(plan):
    require(plan["sha256"] == digest({k: v for k, v in plan.items() if k != "sha256"}),
            "plan changed after registration")


def _check_key(plan, method, prediction):
    require(method in plan["methods"], "method not registered")
    case, run = prediction["case_id"], prediction["run_id"]
    require(case in plan["inputs"] and run in plan["run_ids"], "unregistered case or run")
    require(FIELDS <= set(prediction) <= FIELDS | {"edges"}, f"{method}/{case}/{run}: output keys")
    return case, run


def _record(plan, method, prediction, calls, kind):
    case, run = _check_key(plan, method, prediction)
    require(type(calls) is int and 0 <= calls <= plan["max_calls_per_case_run_method"],
            f"{method}/{case}/{run}: invalid or excess calls")
    return dict(OFFLINE, plan=plan["sha256"], method=method, case_id=case, run_id=run,
                calls=calls, input_digest=plan["inputs"][case], prediction_digest=digest(prediction),
                evidence=kind)


def receipt(plan, method, prediction, exposed_row, *, calls=0):
    """Check the observer's publication record, not a row containing gold fields."""
    _verify_plan(plan)
    case, _ = _check_key(plan, method, prediction)
    require(set(exposed_row) <= {"history", "new_observation", "case_id"}
            and exposed_row.get("case_id", case) == case, "forbidden or wrong input field")
    require(input_digest(exposed_row) == plan["inputs"][case], "missing or changed observation")
    return _record(plan, method, prediction, calls, "publication_record")


def seal(plan, method, predictions, *, receipts=None):
    """Copy and bind an arm, including failed or incomplete sets, for joint review."""
    _verify_plan(plan)
    require(method in plan["methods"] and isinstance(predictions, list), "invalid method or outputs")
    # A fixture-only shortcut is explicitly labelled and cannot certify actual publication.
    if receipts is None:
        receipts = [_record(plan, method, p, 0, "fixture_only") for p in predictions]
    require(isinstance(receipts, list), "invalid receipts")
    bundle = deepcopy({"method": method, "plan": plan["sha256"],
                       "predictions": predictions, "receipts": receipts})
    return {**bundle, "sha256": digest(bundle)}


def _verify_bundle(plan, bundle, arm, wanted):
    require(set(bundle) == {"method", "plan", "predictions", "receipts", "sha256"},
            "invalid seal format")
    require(bundle["plan"] == plan["sha256"] and
            digest({k: v for k, v in bundle.items() if k != "sha256"}) == bundle["sha256"],
            "damaged seal or wrong plan")
    require(arm in plan["methods"], "unexpected method")
    records, predictions = bundle["receipts"], bundle["predictions"]
    require(isinstance(records, list) and isinstance(predictions, list)
            and len(predictions) == len(records) == len(wanted), "incomplete run or case set")
    kinds = set()
    seen = set()
    for pred, rec in zip(predictions, records, strict=True):
        key = _check_key(plan, arm, pred)
        require(key not in seen, f"duplicate case/run {key}")
        seen.add(key)
        kind = rec["evidence"]
        require(kind in {"fixture_only", "publication_record"}, "unknown receipt type")
        expected = _record(plan, arm, pred, rec["calls"] if kind == "publication_record" else 0, kind)
        require(canonical(rec) == canonical(expected), f"receipt drift {key}")
        kinds.add(kind)
    require(seen == wanted and len(kinds) == 1, "inconsistent coverage or receipts")
    return kinds.pop()


def evaluate(plan, bundles, rows):
    """Return all matched scores or no scores. No partially eligible comparison."""
    stage = "plan"
    try:
        _verify_plan(plan)
        require(isinstance(bundles, list), "expected list of sealed results")
        wanted = set(product(plan["inputs"], plan["run_ids"]))
        received, modes = {}, set()
        for bundle in bundles:
            arm = bundle["method"]
            stage = f"seal/{arm}"
            require(arm not in received, "duplicate method")
            modes.add(_verify_bundle(plan, bundle, arm, wanted))
            received[arm] = bundle
        stage = "paired coverage"
        require(set(received) == set(plan["methods"]), "missing method")
        require(len(modes) == 1, "cannot mix fixture and actual publication records")
        # No label processing before all arms pass the seal and coverage gates.
        stage = "reference"
        expected = make_plan(rows, plan["run_ids"], methods=list(plan["methods"]),
                             max_calls=plan["max_calls_per_case_run_method"])
        require(canonical(expected) == canonical(plan), "reference, settings or identity drift")
        by_id = {r["case_id"]: r for r in rows}
        make_gold, align, score = scorers()
        gold = make_gold(rows)
        aligned = {}
        mappings = {}
        for arm, packet in received.items():
            stage = f"alignment/{arm}"
            aligned[arm] = [align(by_id[p["case_id"]], p) for p in packet["predictions"]]
            mappings[arm] = []
            for p in packet["predictions"]:
                row = by_id[p["case_id"]]
                mapped = {s["evidence_id"]: s["state_id"] for s in row["old_states"]}
                mappings[arm].append({
                    "case_id": p["case_id"], "run_id": p["run_id"],
                    "nodes": [{"node": node, "observation": obs, "state": mapped[obs]}
                              for node, obs in sorted(p["observations"].items())],
                })
        scores = {}
        for arm, preds in aligned.items():
            stage = f"scoring/{arm}"
            result = score(gold, preds)
            crosscheck(rows, received[arm]["predictions"], result)
            # CVR and edge proxies require method-specific evidence unavailable to all five arms.
            scores[arm] = {k: result[k] for k in ("cases", "run_ids", "observations", "by_depth",
                                                   "all_f1", "over_inv", "under_inv")}
            scores[arm]["counts"] = {k: result["counts"][k]
                                     for k in ("over", "preserved", "under", "targets")}
            scores[arm]["detail"] = [{k: r[k] for k in ("case_id", "run_id", "bucket", "tp_ids",
                                                      "fp_ids", "fn_ids", "over_ids")}
                                     for r in result["detail"]]
        return {"eligible": True, "scores": scores, "errors": [], "scope": "synthetic_offline",
                "primary_defined": all(s["all_f1"] is not None for s in scores.values()),
                "evidence": modes.pop(), "plan_sha256": plan["sha256"],
                "mappings": mappings,
                "bundle_sha256": {k: v["sha256"] for k, v in received.items()}}
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, OSError) as exc:
        return {"eligible": False, "scores": {}, "errors": [f"{stage}: {exc}"],
                "scope": "synthetic_offline", "primary_defined": False}
