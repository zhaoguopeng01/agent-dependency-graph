"""Synthetic tests only. No credentials, benchmark rows or comparison methods."""
from copy import deepcopy
from itertools import product
import json

import pytest

import solo_metrics as solo
from common import status_row


def fixture(depth, slot, *, empty=False, scoped=False):
    case = f"LOCAL-{depth}-{slot}"
    bucket = ("D0", "D1", "D2", "D3_PLUS")[depth]
    chain = [f"s{i}" for i in range(1, depth+1)]
    names = ["root"] + chain + ["keep", "soft"]
    sources = ["witness" + n for n in names]
    visible = dict(case_id=case, history=[dict(id=s, text="Synthetic "+s) for s in sources],
                   new_observation=dict(id="latest", text="Synthetic change."), query="Synthetic?")
    targets = [] if empty else chain
    direct = [] if scoped else ["root"]
    old = [dict(state_id=n, evidence_id=w) for n,w in zip(names,sources,strict=True)]
    root_effect = "scoped_suspend" if scoped else "invalidate"
    refs = visible | dict(benchmark_version="StateChangeBench-v5", depth_stratum=bucket, old_states=old,
        gold_topology=dict(root_state_id="root", structural_depth=depth, stratum=bucket),
        new_states=[dict(state_id="new", evidence_id="latest")],
        root_revisions=[dict(old_state_id="root", new_state_id="new", effect=root_effect)],
        gold_direct_invalidated_states=direct, gold_propagated_invalidated_states=targets,
        gold_invalidated_states=direct+targets,
        gold_keep_states=[x for x in names if x not in direct+targets+["soft"]],
        gold_uncertain_states=[], gold_downweighted_states=["soft"],
        gold_scoped_override_states=["root"] if scoped else [],
        gold_status_after={k:"stale" if k in direct+targets else "current" for k in names},
        dependency_edges=[dict(edge_id=str(i), prerequisite=names[i], dependent=node,
                               strength="STRICT", relation="DEPENDS_ON") for i,node in enumerate(chain)],
        gold_propagation=[dict(state_id="root", depth=0, effect="scoped_suspend" if scoped else "stale")]+[
            dict(state_id=node, depth=i+1, via_prerequisite=names[i], relation="DEPENDS_ON", effect="stale")
            for i,node in enumerate(targets)])

    def forecast(invalid):
        return status_row(visible, "one", [
            ("local-"+name, source, "STALE" if name in invalid else "CURRENT", name in invalid)
            for name, source in zip(names, sources, strict=True)])
    return refs, forecast


def artificial_batch():
    refs, preds = [], []
    for d, n in enumerate((10, 15, 15, 10)):
        for i in range(n):
            r, reader = fixture(d, i, empty=i==0, scoped=i==0)
            refs.append(r)
            invalid = list(r["gold_invalidated_states"])
            if i == 0:
                invalid += ["soft", "root"]
            if d == 2 and i == 3:
                invalid.remove("s1")
            preds.append(reader(invalid))
    return refs, preds


def test_complete_contract_without_benchmark_inputs():
    rows, preds = artificial_batch()
    before = deepcopy((rows, preds))
    report = solo._measure(rows, list(reversed(preds)), "one")
    assert (rows, preds) == before
    assert report["complete"] and report["coverage"]["aligned"] == 50
    assert report["bounds"] is report["aligned_diagnostics"] is None
    assert all(x not in json.dumps(report) for x in ("cvr", "edge", "proxy", "activated", "strict_pairs"))
    scores = report["scores"]
    # The four preserved roots contribute to Over-Inv. Only the soft
    # non-root contributes to FP in each of the four layers.
    assert scores["counts"] == dict(over=4,preserved=60,under=1,targets=69)
    assert scores["by_depth"]["D0"]["fp"] == 1
    assert scores["over_inv"] == pytest.approx(400/60)
    assert scores["under_inv"] == pytest.approx(100/69)
    assert scores["all_f1"] == pytest.approx(100*(15*28/29+15*54/56+10*54/55)/40)


def test_unknown_whole_run_and_alignment_error():
    rows,preds=artificial_batch()
    empty=solo._measure(rows,[],"one")
    assert empty["coverage"]["unresolved"]==50
    assert empty["scores"] is empty["aligned_diagnostics"] is None
    for key in ("all_f1","over_inv","under_inv"):
        assert empty["bounds"][key]==dict(lower=0,upper=100)

    preds[1]["observations"]["local-root"]="latest"
    del preds[2]["observations"]["local-keep"], preds[2]["statuses"]["local-keep"]
    mixed=solo._measure(rows,preds[:-1],"one")
    assert mixed["scores"] is None and not mixed["complete"]
    assert mixed["coverage"]["failures_by_code"]==dict(replacement_source=1, incomplete_alignment=1,
                                                          missing_prediction=1)
    assert mixed["coverage"]["by_depth"]["D0"]["unresolved"]==2
    assert mixed["coverage"]["by_depth"]["D3+"]["unresolved"]==1
    assert mixed["aligned_diagnostics"]["cases"]==47
    assert len(mixed["failures"])+len(mixed["aligned_diagnostics"]["detail"])==50


@pytest.mark.parametrize("empty", [True, False])
def test_extrema_by_exhaustion(empty):
    rows, preds=artificial_batch()
    ref, forecast=fixture(1, 99, scoped=empty, empty=empty)
    rows.append(ref)
    incomplete = solo._measure(rows,preds,"one")
    bounds=incomplete["bounds"]
    names=[n["state_id"] for n in ref["old_states"]]
    # All 16 valid outcomes for the unobserved reference. This includes a
    # soft non-target and, for the empty-target case, a protected root.
    results=[]
    for bits in product((False,True), repeat=len(names)):
        extra=forecast([n for n,b in zip(names,bits,strict=True) if b])
        results.append(solo._measure(rows,preds+[extra],"one")["scores"])
    for key in ("all_f1","over_inv","under_inv"):
        values=[s[key] for s in results]
        assert bounds[key]==pytest.approx(dict(lower=min(values), upper=max(values)))
    values=[s["by_depth"]["D1"]["f1"] for s in results]
    assert bounds["by_depth"]["D1"]["upper"]==pytest.approx(max(values))
    assert bounds["by_depth"]["D1"]["lower"]==pytest.approx(min(values))


def test_undefined_score_and_only_missing_d0():
    rows,preds=artificial_batch()
    partial=solo._measure(rows,preds[1:],"one")
    assert partial["scores"] is None
    lo,hi=partial["bounds"]["all_f1"].values()
    assert lo==hi==partial["aligned_diagnostics"]["all_f1"]
    tiny=[fixture(d, 0, empty=True)[0] for d in range(4)]
    undefined=solo._measure(tiny,[],"one")
    for key in ("all_f1","under_inv"):
        assert undefined["bounds"][key]==dict(lower=None,upper=None)


def test_reject_foreign_runs_duplicate_records_unknown_cases_and_support_fields():
    rows,preds=artificial_batch()
    with pytest.raises(ValueError):solo.assess(rows,preds,"one")
    for bad in [preds+[preds[0]], [preds[0]|dict(run_id="other")],
                [preds[0]|dict(case_id="outsider")], [preds[0]|dict(alt_support=[])],
                [preds[0]|dict(extra="x")], [preds[0]|dict(invalidated=[])]]:
        with pytest.raises(ValueError):solo._measure(rows,bad,"one")
