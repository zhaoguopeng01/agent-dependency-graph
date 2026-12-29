"""Local paired sealing and evaluation. No data reader runs at import or seal time.

Both receipts and an independently retained protocol are required before the
evaluator can touch references. Input SHA-256 pins detect changes, not identity.
"""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sg import batch
from sg.inputs import IDS, as_lines, digest, encode, stream, validate_source

METHODS = ("G5.5", "StateGraph")
_STATUSES = {"CURRENT","HISTORICAL","STALE","UNCERTAIN","NEEDS_RECOMPUTE","DOWNWEIGHT"}
_FIELDS = {"case_id","run_id","statuses","observations","invalidated","alt_support"}
_METADATA = {"method","source_sha256","configuration_sha256"}


class PairError(ValueError):
    """An audit failure. Keep the failed batch, never discard a case or give one-sided scores."""
    def __init__(self, code, detail=None):
        self.code = code
        self.detail = detail
        super().__init__(code if detail is None else f"{code}: {detail}")


def _require(ok, code, detail=None):
    if not ok:
        raise PairError(code, detail)


def _id(x):
    return type(x) is str and x and x.strip()==x


def _ids(xs):
    return type(xs) is list and all(_id(x) for x in xs) and len(xs)==len(set(xs))


def _hash(x):
    return _id(x) and len(x)==64 and set(x)<=set("0123456789abcdef")


def _validate_protocol(protocol):
    _require(type(protocol) is dict and set(protocol)=={
        "version","model","resources","case_ids","run_ids","source_sha256","observations"
    } and protocol["version"]=="paired-scb-v1","invalid_protocol")
    for field in ("case_ids","run_ids"):
        _require(_ids(protocol[field]) and protocol[field],"bad_roster",field)
    for field in ("model","resources"):
        value=protocol[field]
        _require(type(value) is dict and value and json.loads(encode(value))==value,
                 "invalid_shared_settings",field)
    _require(_hash(protocol["source_sha256"]),"invalid_source_hash")
    obs=protocol["observations"]
    _require(type(obs) is dict and set(obs)==set(protocol["case_ids"]),"bad_observation_roster")
    for key,row in obs.items():
        _require(type(row) is dict and set(row)=={"history_ids","update_id","stream_sha256","query_sha256","event_sha256"}
                 and _ids(row["history_ids"]) and row["history_ids"] and _id(row["update_id"])
                 and row["update_id"] not in row["history_ids"] and _hash(row["stream_sha256"])
                 and _hash(row["query_sha256"])
                 and type(row["event_sha256"]) is list and len(row["event_sha256"])==len(row["history_ids"])+1
                 and all(map(_hash,row["event_sha256"])),"bad_observation_manifest",key)


def make_protocol(cases, run_ids, *, model, resources, source_sha256=None):
    """Use only the four whitelisted fields. Timing and order are part of the digest."""
    _require(type(cases) is list and cases,"no_cases")
    for row in cases:
        validate_source(row)
    observed=digest(as_lines(cases))
    _require(source_sha256 is None or source_sha256==observed,"wrong_source_hash")
    protocol={"version":"paired-scb-v1","model":deepcopy(model),"resources":deepcopy(resources),
              "source_sha256":observed,"case_ids":[row["case_id"] for row in cases],
              "run_ids":deepcopy(run_ids),"observations":{
                  row["case_id"]:{"history_ids":[x["id"] for x in row["history"]],
                                  "update_id":row["new_observation"]["id"],
                                  "stream_sha256":digest(as_lines(stream(row))),
                                  "event_sha256":[digest(encode(e)) for e in stream(row)],
                                  "query_sha256":digest(encode(row["query"]))}
                  for row in cases}}
    _validate_protocol(protocol)
    return protocol


def _plans(protocol,implementations):
    _validate_protocol(protocol)
    _require(type(implementations) is dict and set(implementations)==set(METHODS)
             and all(_hash(x) for x in implementations.values()),"bad_implementations")
    # Bind both implementations and the entire common protocol into BOTH seals.
    pair_id=digest(encode({"protocol":protocol,"implementations":implementations}))
    return {m:{"method":m,"configuration_sha256":digest(encode([pair_id,m,implementations[m]])),
               **{k:protocol[k] for k in ("case_ids","run_ids","source_sha256")}} for m in METHODS}


def _require_prediction(row, protocol, sealed):
    _require(type(row) is dict and set(row)==(_FIELDS|_METADATA if sealed else _FIELDS),
             "unexpected_prediction_fields")
    c,r=row["case_id"],row["run_id"]
    _require(_id(c) and _id(r) and c in protocol["observations"] and r in protocol["run_ids"],
             "unknown_case_or_run")
    tag=(c,r)
    _require(row["alt_support"] is None,"independent_support_not_comparable",tag)
    statuses,obs,invalid=row["statuses"],row["observations"],row["invalidated"]
    _require(type(statuses) is dict and statuses and type(obs) is dict and set(obs)==set(statuses)
             and all(_id(k) and _id(v) and v in _STATUSES for k,v in statuses.items()),
             "bad_state_mapping",tag)
    evidence=list(obs.values())
    _require(_ids(evidence) and set(evidence)<=set(protocol["observations"][c]["history_ids"]),
             "nonunique_or_nonhistorical_evidence",tag)
    _require(_ids(invalid) and set(invalid)<=set(statuses)
             and all(statuses[k] in {"STALE","NEEDS_RECOMPUTE","HISTORICAL"} for k in invalid)
             and all(k in invalid for k,status in statuses.items() if status in {"STALE","NEEDS_RECOMPUTE"}),
             "contradictory_invalidation",tag)


def seal_native(folder,protocol,implementations,outputs):
    """Bind observed event digests from both drivers before extracting scorable records."""
    _validate_protocol(protocol)
    _require(type(outputs) is dict and set(outputs)==set(METHODS),"incomplete_pair")
    predictions={m:[] for m in METHODS}
    for method,rows in outputs.items():
        for output in rows:
            row=output["prediction"]
            _require_prediction(row,protocol,False)
            case=row["case_id"]
            src=protocol["observations"][case]
            _require(output["method"]==method and output["case_id"]==case and
                     output["external_actions"]==0 and output["query_sha256"]==src["query_sha256"]
                     and output["event_sha256"]==src["event_sha256"],
                     "actual_transport_mismatch",(method,case))
            if method=="G5.5":
                _require([s["source_hash"] for s in output["stages"]]==src["event_sha256"]
                         and (case not in IDS or output["mode"]=="advantage"),"unqualified_stage")
            else:
                _require(output["native"]["case_id"]==case and not any(
                        x["stage"] in {"intent","references","answer","recompute"}
                        for x in output["transcript_hashes"]),"inconsistent_cutoff")
            predictions[method].append(row)
    return seal_pair(folder,protocol,implementations,predictions)


def seal_pair(folder,protocol,implementations,predictions):
    """Validate both sides *before* creating a new batch. Returns two receipt hashes."""
    plans=_plans(protocol,implementations)
    _require(type(predictions) is dict and set(predictions)==set(METHODS),"incomplete_pair")
    prepared={}
    for m,plan in plans.items():
        rows=predictions[m]
        _require(type(rows) is list,"invalid_predictions",m)
        for row in rows:
            _require_prediction(row,protocol,False)
        meta={k:plan[k] for k in _METADATA}
        prepared[m]=[deepcopy(row)|meta for row in rows]
        batch.verify_roster(prepared[m],plan)
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    return {m:batch.seal(folder/m,plans[m],prepared[m]) for m in METHODS}


def verify_pair(folder,protocol,implementations,receipts):
    """Both complete and verified before reading labels. Caller retains hashes separately."""
    plans=_plans(protocol,implementations)
    _require(type(receipts) is dict and set(receipts)==set(METHODS)
             and all(_hash(x) for x in receipts.values()),"invalid_receipts")
    out={}
    for m in METHODS:
        rows=batch.verify(Path(folder)/m,plans[m],receipts[m])
        for row in rows:
            _require_prediction(row,protocol,True)
        out[m]=rows
    return out


def _common(report):
    """Return an allowlist, never diagnostic proxies or support-dependent statistics."""
    return {**{k:report[k] for k in ("cases","run_ids","observations","all_f1",
                                      "by_depth","over_inv","under_inv")},
            "counts":{k:report["counts"][k] for k in ("over","preserved","under","targets")},
            "detail":[{k:d[k] for k in ("case_id","run_id","depth","bucket","tp_ids","fp_ids",
                                         "fn_ids","over_ids")} for d in report["detail"]]}


def _assess(protocol,implementations,receipts,verified,rows,scope):
    from sg.align import align, AlignmentError
    from sg.gold import make_gold
    from sg.metrics import score
    projected=[{k:r[k] for k in ("case_id","history","new_observation","query")} for r in rows]
    observed=make_protocol(projected,protocol["run_ids"],model=protocol["model"],
                           resources=protocol["resources"])
    _require(encode(observed)==encode(protocol),"reference_input_mismatch")
    gold=make_gold(rows)
    # The shared API requires the field. Disable support-dependent comparison
    # entirely; null in the sealed file is never interpreted as "no support".
    common_gold=[{k:v for k,v in row.items() if k!="edges"}|{"strict_pairs":[]} for row in gold]
    by_id={r["case_id"]:r for r in rows}
    report={"scope":scope,"protocol_sha256":digest(encode(protocol)),
            "receipts":dict(receipts),"implementations":dict(implementations),
            "alignment_errors":[],"scores":None}
    aligned={m:[] for m in METHODS}
    for m in METHODS:
        for row in verified[m]:
            try:
                aligned[m].append(align(by_id[row["case_id"]],row|{"alt_support":[]}))
            except AlignmentError as exc:
                report["alignment_errors"].append(dict(method=m,case_id=exc.case_id,run_id=exc.run_id,
                                                       code=exc.code,reason=str(exc)))
    if not report["alignment_errors"]:
        report["scores"]={m:_common(score(common_gold,aligned[m])) for m in METHODS}
    return report


def evaluate_pair(folder,protocol,implementations,receipts):
    """Full v5 only. Kept dormant until actual paired predictions are authorized and sealed."""
    verified=verify_pair(folder,protocol,implementations,receipts)
    _require(protocol["case_ids"]==IDS,"requires_complete_v5")
    from sg.workbench import materialize,ORIGINAL,PAPER_SHA
    materialize(False)
    raw=ORIGINAL.read_bytes()
    _require(digest(raw)==PAPER_SHA,"annotation_digest_mismatch")
    return _assess(protocol,implementations,receipts,verified,
                   [json.loads(s) for s in raw.splitlines()],"local_v5_paired")


def evaluate_synthetic(folder,protocol,implementations,receipts,load_rows):
    verified=verify_pair(folder,protocol,implementations,receipts)
    _require(not set(protocol["case_ids"]).intersection(IDS),"requires_synthetic_ids")
    return _assess(protocol,implementations,receipts,verified,load_rows(),"synthetic_only")


def _fixture():
    """Unrelated artificial identifiers. The injected mistakes test the evaluator only."""
    cases,references=[],[]
    preds={m:[] for m in METHODS}
    runs=["one","two"]
    for depth,n in enumerate((10,15,15,10)):
        for i in range(n):
            cid=f"mechanical-{depth}-{i}"
            nodes=["r"]+[f"step{j}" for j in range(1,depth+1)]+["k"]
            targets=nodes[1:-1]
            ids=[f"obs{j}" for j in range(len(nodes))]
            c=dict(case_id=cid,history=[{"id":x,"text":"Synthetic statement "+x} for x in ids],
                   new_observation={"id":"update","text":"Synthetic revision."},query="Synthetic query?")
            cases.append(c)
            stratum=("D0","D1","D2","D3_PLUS")[depth]
            references.append(dict(**c,benchmark_version="StateChangeBench-v5",depth_stratum=stratum,
                gold_topology=dict(root_state_id="r",structural_depth=depth,stratum=stratum),
                old_states=[dict(state_id=k,evidence_id=e) for k,e in zip(nodes,ids,strict=True)],
                new_states=[dict(state_id="new",evidence_id="update")],
                root_revisions=[dict(old_state_id="r",new_state_id="new",effect="invalidate")],
                gold_direct_invalidated_states=["r"],gold_invalidated_states=nodes[:-1],
                gold_propagated_invalidated_states=targets,gold_keep_states=["k"],
                gold_uncertain_states=[],gold_downweighted_states=[],gold_scoped_override_states=[],
                gold_status_after={k:"stale" if k!="k" else "current" for k in nodes},
                dependency_edges=[dict(edge_id=f"link{j}",prerequisite=nodes[j],dependent=t,
                                       relation="DEPENDS_ON",strength="STRICT") for j,t in enumerate(targets)],
                gold_propagation=[dict(state_id="r",depth=0,effect="stale")]+[
                    dict(state_id=t,depth=j+1,effect="stale",via_prerequisite=nodes[j],relation="DEPENDS_ON")
                    for j,t in enumerate(targets)]))
            for m in METHODS:
                for run in runs:
                    own=[m+str(j) for j in range(len(ids))]
                    invalid=own[:-1]
                    if m==METHODS[0] and depth==1 and i==0 and run=="two":
                        invalid=invalid[:-1]
                    if i==0 and run=="one" and ((m==METHODS[0] and depth==0) or
                                                  (m==METHODS[1] and depth==3)):
                        invalid=invalid+[own[-1]]
                    preds[m].append(dict(case_id=cid,run_id=run,alt_support=None,invalidated=invalid,
                        observations=dict(zip(own,ids,strict=True)),
                        statuses={s:("STALE" if s in invalid else "CURRENT") for s in own}))
    protocol=make_protocol(cases,runs,model={"enabled":False},resources={"requests":0})
    return protocol,{m:digest(encode(["synthetic",m])) for m in METHODS},preds,references


def synthetic_check():
    """No benchmark records or real predictions. Returns only acceptance diagnostics."""
    protocol,versions,preds,refs=_fixture()
    with TemporaryDirectory() as d:
        path=Path(d)/"original"
        receipts=seal_pair(path,protocol,versions,preds)
        report=evaluate_synthetic(path,protocol,versions,receipts,lambda:refs)
        results=report["scores"]
        _require(results is not None,"synthetic_alignment")
        a,b=METHODS
        x,y=results[a],results[b]
        _require([x["by_depth"][k]["cases"] for k in ("D0","D1","D2","D3+")]==[10,15,15,10]
                 and x["by_depth"]["D0"]["fp"]==1 and x["by_depth"]["D1"]["fn"]==1
                 and y["by_depth"]["D3+"]["fp"]==1,"strata_counts")
        _require(abs(x["all_f1"]-100*(15*58/59+15+10)/40)<1e-9 and
                 abs(y["all_f1"]-100*(30+10*120/121)/40)<1e-9 and
                 x["counts"]=={"over":1,"preserved":100,"under":1,"targets":150} and
                 y["counts"]=={"over":1,"preserved":100,"under":0,"targets":150},
                 "arithmetic")
        swapped={a:list(reversed(preds[b])),b:list(reversed(preds[a]))}
        path2=Path(d)/"permuted"
        other=seal_pair(path2,protocol,versions,swapped)
        second=evaluate_synthetic(path2,protocol,versions,other,lambda:refs)["scores"]
        _require(second=={a:y,b:x},"label_swap_or_order_bias")
        with (path/b/"predictions.jsonl").open("ab") as f:
            f.write(b" ")
        try:
            evaluate_synthetic(path,protocol,versions,receipts,
                               lambda:(_ for _ in ()).throw(AssertionError("read before verification")))
        except ValueError as exc:
            _require("changed after sealing" in str(exc),"incorrect_rejection")
        else:
            raise PairError("tamper_not_rejected")
    return {"passed":True,"scope":"synthetic_scoring_only","artificial_cases":50,"runs":2,
            "observations_per_side":100,"depth_counts":[10,15,15,10],"arithmetic":True,
            "label_and_row_permutation_invariant":True,"tamper_rejected_before_reference_access":True,
            "model_calls":0,"actual_benchmark_predictions":0}
