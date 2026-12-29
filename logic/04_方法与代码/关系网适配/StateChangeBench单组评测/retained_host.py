"""Supplemental readout. Only the external post-review assertion differs from formal_host.
Keep every rejected opinion as a recorded rejection. Do not change the host's native uncertainty.
"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from formal_host import _release,_bind,_restore,_selection,ga,MODE,PROJECT
from common import demand,digest,encode,g_stages

def record_native_rejection(result,calls):
    try:
        ga._validate_review(result,calls)
        return []
    except ValueError as error:
        if str(error)!="Host rejected review exchange":raise
    # These outcomes are assigned by the original semantic55 and have already
    # been delivered to the author. Preserve them, including rejected opinions.
    actions={item["id"]:item for role,_,reply in calls if role=="action" for item in reply}
    advice=result["advice"]
    demand(set(actions)==set(result["trace"]["route"]["focus"]) and
           not advice["authorizations"] and not result["trace"]["authorizations"],"Missing native decision")
    rejected=[]
    for key,item in actions.items():
        native=advice["items"][key]
        demand(native["basis"]["mode"]!="unexamined","Incomplete basis")
        if item["status"]==native["status"] and item["reason"]==native["reason"]:continue
        demand(native["status"]==native["basis"]["mode"]=="uncertain" and not native["cite"]
               and native["reason"] in {"unverified basis change","inconsistent replacement decision",
               "no change cited","missing replacement support","missing current basis","basis not settled",
               "unsupported or invalid response"},"Unrecognized native intervention")
        rejected.append(dict(item=key,status_submitted=item["status"],status_kept=native["status"],
                             native_reason=native["reason"]))
    demand(rejected,"Unaccounted rejection")
    return rejected

def _stage(root, case, frame, selection, previous, reader, drafts, log):
    entry = _release()
    registered = _bind(case, frame, selection)
    t = frame["t"]
    final = frame["update"]
    dest = "work/assessment.md" if final else f"work/claims-{t:04d}.md"
    demand((reader is None) == selection["transport"], "Reader phase mismatch")
    g, prior = _restore(entry, root, previous, selection, t)
    receipts, calls = [], []

    def invoke(ctx, callback):
        value = deepcopy(callback(ctx.request))
        receipts.append(ctx.finish(value))
        calls.append((ctx.role, deepcopy(ctx.log), deepcopy(value)))
        return value

    try:
        g.publish(t, frame["files"], ga.TASK, rules=[ga.RULE] if t == 1 else [])
        verdict = g.constraint(ga.ACTION, ga.PURPOSE)
        demand(verdict["status"] == "allow" and verdict["complete"], "Unsettled policy")
        view = g.materials(ga.PURPOSE, since=t - 1)
        demand(view["complete"] and view["sources"] == frame["files"] and
               len(view["changes"]) == 1, "Incomplete or changed material view")
        delta = view["changes"][0]
        demand(delta["path"] == frame["delta"] and delta["kind"] == "added"
               and delta["before"] is None and delta["after"] == frame["files"][frame["delta"]],
               "Source transport is not append-only")
        material = dict(case_id=frame["case_id"], observation_id=frame["ids"][delta["path"]],
                        observation_text=delta["after"])
        demand(digest(encode(material)) == registered["event_sha256"], "Readback input changed")
        demand(not g.review()["pending_calculations"], "Missing registered operations")
        callbacks = {} if reader is None else {
            role: ga._bridge(reader, role, frame, log) for role in ("action", "basis", "author")
        }
        packet, items, route, advice, called, plan, errors = entry._review(
            g, ga.PURPOSE, selection["profile"], prior, callbacks.get("action"),
            callbacks.get("basis"), invoke, 900000)
        available = set(g.materials(ga.PURPOSE, since=t)["drafts"])
        demand(set(drafts) == available, "Missing or unexpected prior draft")
        record, inspection = "", None
        if reader is not None:
            inspection, record = entry._author(
                g, ga.PURPOSE, ga.ACTION, packet, items, route, advice, invoke,
                callbacks["author"], dest, set(drafts), ga.REPORT if final else ga.DRAFT)
        else:
            demand(not (available or items or receipts or calls), "Prediction during material check")
        trace = dict(t=t, mode=MODE, project=PROJECT, comparative=False, purpose=ga.PURPOSE,
                     scope=entry.pin(verdict), route=route, called=called, ticket=plan["ticket"],
                     errors=errors, receipts=receipts, calculation={},
                     status={k:[advice["items"][k]["status"], advice["items"][k]["basis"]["mode"]]
                             for k in route["focus"]}, authorizations=0)
        result = dict(trace=trace, inspection=inspection, advice=advice, record=record)
        result["rejected_reviews"] = record_native_rejection(result, calls)
        rules = entry.policy(g, ga.PURPOSE)
        checkpoint = entry._checkpoint(selection, g.end_stage(record), ga.TASK, ga.PURPOSE, rules, trace)
        envelope = dict(selection=deepcopy(selection), stage=t, native=checkpoint,
                        previous=previous["checksum"] if previous else None)
        return result, envelope | {"checksum":digest(encode(envelope))}, dest, material
    finally:
        g.close()


def native(case, run_id, reader, *, fixture=False):
    """Run the registered status task using a supplied reader. No answer or label access."""
    case = deepcopy(case)
    selection = _selection(case, run_id, fixture)
    demand(callable(reader), "An explicit reader is required")
    log, drafts, stages, anchors = [], [], [], {}
    prev = None
    with TemporaryDirectory(prefix="scb-rq3-") as tmp:
        for frame in g_stages(case):
            result, prev, dest, material = _stage(
                Path(tmp).resolve(), case, frame, selection, prev, reader, drafts, log)
            stages.append(dict(stage=frame["t"], source_hash=digest(encode(material)),
                               seal=prev["checksum"], **result))
            if not frame["update"]:
                ga.capture_history(frame, dest, result, anchors)
                drafts.append(dest)
        prediction = ga.project_g(case, run_id, result, anchors)
    crosswalk = []
    for key, item in result["advice"]["items"].items():
        name = ga._node(item["path"], item["first"])
        crosswalk.append(dict(local_id=name, review_id=key, action=item["status"],
                              basis=item["basis"]["mode"], status=prediction["statuses"].get(name),
                              invalidated=name in prediction["invalidated"] if name in anchors else None))
    return selection | dict(method="G5.5", prediction=prediction, stages=stages,
                            event_sha256=[s["source_hash"] for s in stages], transcript_hashes=log,
                            review_to_report=crosswalk, query_sha256=digest(encode(case["query"])),
                            external_actions=0)


