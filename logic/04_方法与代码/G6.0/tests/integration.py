"""Cross-arm exercise with scripted semantics; no real model and no benchmark outputs."""
from collections import Counter
from copy import deepcopy

import fairbench
import g60
import peers
from g60.contracts import require, serialize
from fairbench.test_fairbench import fixtures
from .cases import (Script, binding, claim, direct, link, review, write, volume,
                    chain, alternate)


def lamp(history, update):
    available = {"Supply Z is available.": ("z",None), "Relay A requires Supply Z.": ("a","z"),
                 "Light B requires Relay A.": ("b","a"), "Sensor C requires Light B.": ("c","b"),
                 "The room has a north window.": ("w",None)}
    require(update["text"] == "Supply Z is offline indefinitely.", "fixture only")
    items = {name: claim(name, row["text"])
             for row in history for name, _ in [available[row["text"]]]}
    script = Script(list(items.values()))
    script.history, script.update = deepcopy(history), deepcopy(update)
    root = direct(items["z"],update)
    script.changes = [root]
    decisions = []
    for j, row in enumerate(history):
        name, parent = available[row["text"]]
        c = items[name]
        if parent:
            script.writes[j] = write(c,binding(c,[link(items[parent],c)]))
        affected = name != "w"
        script.reviews.append(review(c, update, "LOST" if affected else "HOLDS",
                             [parent] if parent else [], root if name=="z" else None))
        decisions.append(dict(target=name, action="RETRACT" if affected else "KEEP",
                              old_quote=c["quote"], update_quote=update["text"],
                              reason="Check the power supply independently from the room."))
    script.flat = {"whole": decisions, "whole_review": deepcopy(decisions)}
    return script


def volume_row():
    history, update = peers.demo_inputs()
    return dict(case_id="LOCAL_VOLUME_FIXTURE", history=history, new_observation=update,
        benchmark_version="StateChangeBench-v5", depth_stratum="D1",
        gold_topology={"root_state_id":"root","structural_depth":1,"stratum":"D1"},
        old_states=[dict(state_id="root",evidence_id="initial"),dict(state_id="half",evidence_id="derived")],
        new_states=[dict(state_id="new_value",evidence_id="update")],
        root_revisions=[dict(old_state_id="root",new_state_id="new_value",effect="invalidate")],
        gold_direct_invalidated_states=["root"],gold_propagated_invalidated_states=["half"],
        gold_invalidated_states=["root","half"],gold_keep_states=[],gold_uncertain_states=[],
        gold_downweighted_states=[],gold_scoped_override_states=[],
        gold_status_after=dict(root="historical",half="stale"),
        dependency_edges=[dict(edge_id="link",prerequisite="root",dependent="half",
                               relation="DERIVED_FROM",strength="STRICT")],
        gold_propagation=[dict(state_id="root",depth=0,effect="historical"),
            dict(state_id="half",depth=1,effect="stale",via_prerequisite="root",relation="DERIVED_FROM")])


def trial(method, name, run, history, update, shared):
    is_volume = (history, update) == peers.demo_inputs()
    if method in {"cup_cascade","stategraph"}:
        packet = (peers.demo(method,name,run) if is_volume else
                  peers.chain_demo(method,name,run,history,update))
        requests = packet["requests"]
        cutoff = packet["native"]["history_request_count"]
        require(len(requests)==len(packet["responses"]), "unbound peer reply")
    else:
        source = volume() if is_volume else lamp(history,update)
        if method in {"g60","edge_cascade"}:
            if not shared:
                initial = g60.Session(method,source)
                for event in history:
                    initial.ingest(event)
                shared["pin"] = initial.seal()
                shared["prefix"] = initial.checkpoint()
            session = g60.Session.resume(shared["prefix"],method,source,expected_pin=shared["pin"])
            packet = session.update(update,case_id=name,run_id=run)
        else:
            packet = g60.run(method,name,run,history,update,source)
        require(g60.verify(packet), "local packet cannot be reconstructed")
        requests = [e["request"] for e in packet["events"]]
        cutoff = len(history)
    require(packet["observations"] == [*history,update], "observations differ")
    require(0 < cutoff < len(requests), "missing phase")
    require(update["text"] not in serialize(requests[:cutoff]), "future text disclosed")
    require(update["text"] in serialize(requests[cutoff:]), "update not published")
    require(not any(x in serialize([r["input"] for r in requests]) for x in
                    ('"gold_', '"query":', '"depth_stratum"', '"gold_answer"', '"benchmark_version"')),
            "evaluation fields reached a request")
    return packet, len(requests)


def five_way():
    # Metadata stays in the test harness; each driver only sees the two public inputs.
    references = fixtures() + [volume_row()]
    rounds = ["r1","r2"]
    plan = fairbench.make_plan(references, rounds)
    calls, traces = Counter(), []
    predictions = {m:[] for m in fairbench.METHODS}
    receipts = {m:[] for m in fairbench.METHODS}
    for run_id, order in zip(rounds,[fairbench.METHODS, fairbench.METHODS[::-1]],strict=True):
        for row in references:
            shared = {}
            for method in order:
                packet, count = trial(method,row["case_id"],run_id,deepcopy(row["history"]),
                                      deepcopy(row["new_observation"]),shared)
                observations = packet["observations"]
                published = {"history":observations[:-1],"new_observation":observations[-1]}
                p = packet["prediction"]
                predictions[method].append(p)
                receipts[method].append(fairbench.receipt(plan,method,p,published,calls=count))
                calls[method] += count
                traces.append(packet)
    bundles = [fairbench.seal(plan,m,predictions[m],receipts=receipts[m]) for m in fairbench.METHODS]
    result = fairbench.evaluate(plan,bundles,references)
    require(result["eligible"] and result["primary_defined"], result["errors"])
    require(result["evidence"] == "publication_record", "missing publication")
    # On these hand-scripted scenarios all five should revoke exactly the same old uses.
    for first in result["scores"].values():
        for second in result["scores"].values():
            require(first == second, "mismatched projected old items on fixtures")
    short = fairbench.evaluate(plan,bundles[:-1], references)
    require(not short["eligible"] and not short["scores"],"partial comparison")
    drift = deepcopy(bundles)
    drift[0]["predictions"][0]["invalidated"] = []
    bad = fairbench.evaluate(plan,drift,references)
    require(not bad["eligible"] and not bad["scores"],"unsealed change accepted")
    summary = {"kind":"synthetic_integration_only", "same_scoring_inputs":True,
               "rounds":len(rounds),"cases":len(references),"paired_records":len(traces),
               "methods":list(fairbench.METHODS), "scripted_replies":dict(calls),
               "incomplete_and_damaged_blocked":True,"plan":plan["sha256"],
               "real_calls":0,"formal_predictions":0}
    return dict(summary=summary,plan=plan,bundles=bundles,scoring=result,
                inputs=references,traces=traces)


def mechanism_checks():
    scenarios = {
        "uncorrected": chain(missing=True).execute(reverse=False),
        "corrected": chain(missing=True).execute(), "joint": alternate(True).execute(),
        "alternative": alternate().execute(), "calculation": volume().execute()}
    require(all(g60.verify(packet) for packet in scenarios.values()), "trace reconstruction")
    require(scenarios["uncorrected"]["history_sha256"] == scenarios["corrected"]["history_sha256"],
            "changed historical extraction")
    require(scenarios["corrected"]["prediction"]["invalidated"] == list("abcd") and
            scenarios["uncorrected"]["prediction"]["invalidated"] == list("ab") and
            scenarios["joint"]["prediction"]["invalidated"] == ["a","c"] and
            scenarios["alternative"]["prediction"]["invalidated"] == ["a"] and
            scenarios["calculation"]["trace"]["final"]["recomputed"] == {"b":"12"},
            "mechanism examples drifted")
    return scenarios

