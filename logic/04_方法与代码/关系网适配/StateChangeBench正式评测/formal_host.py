"""Independent StateChangeBench RQ3 admission and execution host for frozen G5.5.

This project scores post-update states. It grants no legacy comparative permit.
The original registry, host functions, prompts and graph implementation are read-only.
Only the Desk bridge from the previous adapter can communicate with a reader.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import common
from common import G, demand, digest, encode, g_stages, unpack_stage
import g_adapter as ga
from sg.inputs import IDS, as_lines, stream, validate_source

BASE = Path(__file__).resolve().parent
REGISTRY = BASE / "registry.json"
REGISTRY_SHA256 = "b162fc4ef8d2d54fad00cd43fa651d9c9e6117f419160b3bba2994ba947270c5"
SOURCE_SHA256 = "c1594318956849f2eeb5bf1d37a6ff2743b77bd9afc625a8304695c337ecb502"
LEGACY_SHA256 = "d21cbfc20bbf7dc9599baff51c6aa497af5cddb463de9a970c98b3d9bc87e18b"
FIXTURE_SHA256 = "8d2d681333fa66984d0954b86258c564635f6deb7da6f1541669d6dc9b074032"
PROJECT = "StateChangeBench-v5"
MODE = "scb-rq3"
VERSION = "scb-rq3-v1"
FIXTURE = "LOCAL_VOLUME_FIXTURE"


def _registry():
    raw = REGISTRY.read_bytes()
    demand(REGISTRY.resolve() == REGISTRY and digest(raw) == REGISTRY_SHA256,
           "Changed independent RQ3 registry")
    book = json.loads(raw)
    demand(book["project"] == PROJECT and book["mode"] == MODE and book["version"] == VERSION
           and book["profile"] == "generic" and book["purpose"] == ga.PURPOSE
           and book["action"] == ga.ACTION and book["source_sha256"] == SOURCE_SHA256
           and book["task_sha256"] == digest(encode([ga.TASK, ga.RULE, ga.DRAFT, ga.REPORT]))
           and list(book["cases"]) == IDS and list(book["fixtures"]) == [FIXTURE]
           and book["fixtures"][FIXTURE]["case_sha256"] == FIXTURE_SHA256,
           "Independent registration scope changed")
    return book


def _release():
    """Run the original release checks. Preserve its registry and its refusal."""
    for module, expected in (
        (ga, "7dc3598981f43fe594cbf51661bc32937a6ecca559c645bd712c94783d5274a4"),
        (common, "cfecb148e9ae16e1ef27b4f649caa253559a38615cd775a6d8bac97696396538"),
    ):
        path = BASE.parent / "StateChangeBench" / (module.__name__ + ".py")
        demand(Path(module.__file__).resolve() == path and digest(path.read_bytes()) == expected,
               "Changed shared adapter")
    host = ga.frozen()
    host._check()
    demand(digest((G / "当前运行入口.py").read_bytes()) == ga.ENTRY_SHA, "Changed G entry")
    import admission
    import entry
    for name in ("admission", "entry", "route", "supply", "g55", "semantic55"):
        base = G / ("G5_5_v1" if name in ("g55", "semantic55") else "G5_5_运行纠偏_v1")
        demand(Path(sys.modules[name].__file__).resolve() == base / (name + ".py"),
               "Untrusted G module: " + name)
    demand(admission.REGISTER_PIN == LEGACY_SHA256 == admission.filepin(admission.REGISTRY),
           "Changed legacy register")
    for mode in ("advantage", "regression"):
        try:
            host.check_task(PROJECT, mode)
        except ValueError as error:
            if str(error) != "unregistered task":
                raise
        else:
            raise ValueError("Legacy admission changed, review before use")
    return entry


def _selection(case, run_id, fixture, *, transport=False):
    validate_source(case)
    demand(type(run_id) is str and run_id and run_id == run_id.strip(), "Invalid run ID")
    demand(type(fixture) is bool and type(transport) is bool and not (fixture and transport),
           "Invalid evaluation scope")
    book = _registry()
    cid = case["case_id"]
    row = book["fixtures" if fixture else "cases"].get(cid)
    demand(row is not None and digest(encode(case)) == row["case_sha256"]
           and digest(encode(case["query"])) == row["query_sha256"]
           and len(case["history"]) + 1 == len(row["stages"]),
           "Unregistered RQ3 input or changed case")
    return dict(project=PROJECT, mode=MODE, version=VERSION, profile=book["profile"],
                case_id=cid, run_id=run_id, case_sha256=row["case_sha256"],
                registry_sha256=REGISTRY_SHA256, fixture=fixture, transport=transport,
                implementation_sha256=digest(Path(__file__).read_bytes()),
                status_evaluation=not transport, comparative=False)


def _bind(case, frame, selection):
    """Check the actual outgoing prefix against the independently pinned timeline."""
    import admission
    demand(selection == _selection(case, selection["run_id"], selection["fixture"],
                                    transport=selection["transport"]), "Foreign selection")
    row = _registry()["fixtures" if selection["fixture"] else "cases"][case["case_id"]]
    t = frame["t"]
    demand(type(t) is int and 1 <= t <= len(row["stages"]), "Unexpected stage")
    registered = row["stages"][t - 1]
    demand(frame == next(f for f in g_stages(case) if f["t"] == t)
           and digest(encode(unpack_stage(frame))) == registered["event_sha256"]
           and admission.snapshot(ga.TASK, frame["files"]) == registered["snapshot_sha256"],
           "Changed stage transport")
    return registered


def _restore(entry, root, prior, selection, t):
    """Bind the native checkpoint to this registry, case, purpose, run and phase."""
    inner = None
    if prior is not None:
        envelope = deepcopy(prior)
        checksum = envelope.pop("checksum")
        demand(checksum == digest(encode(envelope)) and envelope["selection"] == selection
               and envelope["stage"] == t - 1, "Foreign RQ3 checkpoint")
        inner = envelope["native"]
    # The legacy implementation fingerprint inside the native receipt remains intact.
    graph = entry._restore(root, inner, selection, t, ga.PURPOSE)
    return graph, inner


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
        ga._validate_review(result, calls)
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


def preflight(cases):
    """Full-roster source-only dry run. Reuse the formal stage path without a single reader."""
    cases = deepcopy(cases)
    demand(type(cases) is list and [c["case_id"] for c in cases] == IDS and
           digest(as_lines(cases)) == SOURCE_SHA256, "Expected the exact registered v5 roster")
    checks = []
    for case in cases:
        selection = _selection(case, "material-check", False, transport=True)
        seen, log, prev = [], [], None
        with TemporaryDirectory(prefix="scb-rq3-material-") as tmp:
            for frame in g_stages(case):
                result, prev, _, material = _stage(
                    Path(tmp).resolve(), case, frame, selection, prev, None, [], log)
                demand(not (result["record"] or result["inspection"] or log), "Unexpected output")
                seen.append(material)
        demand(as_lines(seen) == as_lines(stream(case)), "Mismatch against paired SG evidence")
        checks.append(dict(case_id=case["case_id"], stages=len(seen), restored=len(seen)-1,
                           stream_sha256=digest(as_lines(seen)), case_sha256=selection["case_sha256"]))
    _release()
    return dict(project=PROJECT, mode=MODE, version=VERSION, registry_sha256=REGISTRY_SHA256,
                source_sha256=SOURCE_SHA256, cases=len(checks), stages=sum(r["stages"] for r in checks),
                restored=sum(r["restored"] for r in checks), per_case=checks, profile="generic",
                legacy_registry_sha256=LEGACY_SHA256, legacy_advantage_registered=False,
                legacy_regression_registered=False, registered_scope="status_only",
                model_calls=0, benchmark_predictions=0, external_actions=0)
