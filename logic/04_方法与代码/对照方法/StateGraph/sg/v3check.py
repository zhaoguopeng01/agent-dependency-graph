"""Synthetic offline transaction. All semantic responses are fixed local fixtures."""
from collections import Counter
from pathlib import Path

from stategraph.state import (
    alternative_support_v3 as support,
    cascade_propagation_v3 as cascade,
    counterfactual_verification_v3 as verification,
    dependency_candidates_v3 as candidates,
    extraction_v3 as extraction,
    premise_gate_v3 as premise,
    recomputation_v3 as arithmetic,
    relation_typing_v3 as typing,
    revision_v3 as revision,
)

_CASE = "LOCAL_VOLUME_FIXTURE"
_ENTITY = "Orchid crate"
_BASIS = "Orchid crate capacity"
_OBSERVATIONS = (
    ("initial", "Orchid crate capacity is 18 liters.", "capacity", "18 liters", None),
    ("derived", "Orchid crate half volume is 9 liters, calculated from Orchid crate capacity "
                "divided by 2.", "half volume", "9 liters", _BASIS),
    ("update", "Orchid crate capacity has changed to 24 liters.", "capacity", "24 liters", None),
)


def _extraction_fixture(text, attribute, value, basis):
    return {"states": [{
        "node_type": "DERIVED_STATE" if basis else "FACT",
        "entity": _ENTITY, "attribute": attribute, "value": value,
        "claim_mode": "DIRECT", "claimant": None, "reported_content": None,
        "polarity": "AFFIRMED", "source_status": "CURRENT",
        "temporal_scope": {"kind": "NONE", "text": None, "start": None, "end": None},
        "condition_scope": None, "derivation_basis_text": basis,
        "action_precondition_text": None, "evidence_span": text, "confidence": 1.0,
        "event_frame": {"actor": None, "event": None, "role": None, "action_status": "NONE",
                        "participation_requirement": "NOT_APPLICABLE"},
    }]}


def run_check():
    """Run original v3 functions on synthetic responses, without a provider or data files."""
    calls = Counter()
    checks = {}
    snapshot = Path(__file__).resolve().parents[1] / "paper_snapshot/stategraph/state"

    def call(module, name, *args, **kwargs):
        if Path(module.__file__).resolve().parent != snapshot.resolve():
            raise ImportError("Expected v3 sources under paper_snapshot/stategraph/state")
        value = getattr(module, name)(*args, **kwargs)
        calls[f"{module.__name__}.{name}"] += 1
        return value

    observations = [{"id": obs_id, "text": text} for obs_id, text, *_ in _OBSERVATIONS]
    source = {"history": observations[:2], "new_observation": observations[2]}
    states = []
    for obs_id, text, attribute, value, basis in _OBSERVATIONS:
        raw = _extraction_fixture(text, attribute, value, basis)
        state, = call(extraction, "parse_extraction_v3", raw, case_id=_CASE,
                      observation_id=obs_id, source_text=text)
        states.append(state.to_dict())
    old, derived, new = states
    old_id, derived_id, new_id = (s["state_id"] for s in states)
    by_id = {s["state_id"]: s for s in states}
    checks["parse_extraction_v3"] = (
        len(by_id) == 3 and old["slot_id"] == new["slot_id"]
        and derived["node_type"] == "DERIVED_STATE"
        and all(n["provenance"]["text"] == obs["text"] for n, obs in zip(states, observations))
    )

    # Discover and verify the historical dependency without exposing the update
    # as a premise for the historical counterfactual.
    pair = {"state_id_a": old_id, "state_id_b": derived_id, "reason": "Named volume input"}
    proposals = call(candidates, "normalize_candidate_output", {"pairs": [pair]}, states=states[:2])
    candidate, = proposals["candidates"]
    checks["normalize_candidate_output"] = (
        set(candidate["state_ids"]) == {old_id, derived_id}
        and not proposals["rejected_model_proposals"]
    )
    aliases = dict(zip(candidate["state_ids"], ("A", "B"), strict=True))
    orientation = {
        "prerequisite": aliases[old_id], "dependent": aliases[derived_id],
        "relation": "DERIVED_FROM", "confidence": 1.0, "evidence_refs": ["A", "B"],
        "prerequisite_removed_dependent_loses_support": True,
        "dependent_removed_prerequisite_loses_support": False,
        "reason": "Half volume explicitly derives from capacity.",
    }
    typed = call(typing, "normalize_relation_decision", orientation, candidate=candidate,
                 nodes={key: by_id[key] for key in aliases})
    edge = typed["edge"]
    checks["normalize_relation_decision"] = (
        typed["status"] == "ACCEPTED" and edge["relation"] == "DERIVED_FROM"
        and edge["prerequisite"] == old_id and edge["dependent"] == derived_id
    )
    request = call(verification, "verification_request", edge, by_id[edge["prerequisite"]],
                   by_id[edge["dependent"]], source)
    checks["verification_request"] = (
        request["verification_epoch"] == "PRE_REVISION_HISTORY"
        and request["evidence"] == {"P": observations[0]["text"], "D": observations[1]["text"], "O": ""}
    )
    judgement = {
        "decision": "STRICT_DEPENDENCY", "direction_supported": True,
        "dependent_if_prerequisite_invalid": "FAILS", "confidence": 1.0,
        "evidence_refs": ["P", "D"], "reason": "The formula needs the stated capacity.",
    }
    verified = call(verification, "normalize_verification", judgement, request)
    checks["normalize_verification"] = (
        verified["validation"]["passed"] and verified["final_decision"] == "STRICT_DEPENDENCY"
    )

    change = {"incoming_state_id": new_id, "existing_state_ids": [old_id],
              "relation": "UPDATE", "transition": "MARK_HISTORICAL", "scope_text": None,
              "evidence_span": observations[2]["text"], "confidence": 1.0,
              "reason": "Capacity changed for the same crate."}
    revised = call(revision, "normalize_revision_output", {"decisions": [change]},
                   incoming_states=[new], existing_states=states[:2], source_text=observations[2]["text"])
    direct, = revised["decisions"]
    roots = set(direct["existing_state_ids"])
    checks["normalize_revision_output"] = (
        roots == {old_id} and direct["transition"] == "MARK_HISTORICAL"
        and revised["untouched_existing_state_ids"] == [derived_id]
    )
    assessment_request = call(support, "support_request", verified["dependent"], states,
                              [verified], roots, {s["state_id"]: s["source_status"] for s in states})
    checks["support_request"] = [n["state_id"] for n in assessment_request["eligible_sources"]] == [new_id]
    assessment = call(support, "normalize_support", {
        "support_ids": [], "independence_established": False, "fully_supported": False,
        "reason": "The replacement capacity does not support the old half volume.",
    }, assessment_request)
    checks["normalize_support"] = (
        assessment["validation"]["passed"] and assessment["decision"] == "NO_INDEPENDENT_SUPPORT"
    )
    updated = call(cascade, "propagate", states, revised, [verified], {"assessments": [assessment]})
    checks["propagate"] = (
        updated["statuses"] == {old_id: "HISTORICAL", derived_id: "STALE", new_id: "CURRENT"}
        and updated["needs_recompute"] == [derived_id]
    )
    gate = call(premise, "gate", states, updated, {
        "intent": "CURRENT_QUERY", "requested_ids": [derived_id], "premise_ids": [], "action_ids": [],
    }, [verified])
    current = gate["usable_current_evidence"]
    checks["gate"] = [n["state_id"] for n in current] == [new_id]
    inputs = call(arithmetic, "numeric_inputs", current, {new_id: "N"})
    checks["numeric_inputs"] = [(i["ref"], i["number"], i["unit_text"]) for i in inputs] == [
        ("N", "24", "liters")]
    formula = {"status": "COMPUTABLE", "expression": "N / 2", "input_refs": ["N"],
               "reason": "Use half of the new capacity."}
    target = by_id[updated["needs_recompute"][0]]
    recomputed = call(arithmetic, "normalize_formula", formula, target, inputs)
    value = call(arithmetic, "calculate", formula["expression"], {i["ref"]: i["number"] for i in inputs})
    checks["normalize_formula"] = (
        recomputed["status"] == "RECOMPUTED" and recomputed["target_state_id"] == derived_id
        and recomputed["value"] == value
    )
    checks["calculate"] = value == "12"

    # Contradictory and ambiguous model responses must not become positive edges.
    ambiguous = call(typing, "normalize_relation_decision",
                     orientation | {"dependent_removed_prerequisite_loses_support": True},
                     candidate=candidate, nodes={key: by_id[key] for key in aliases})
    contradiction = call(verification, "normalize_verification",
                         judgement | {"dependent_if_prerequisite_invalid": "HOLDS"}, request)
    guards = {
        "ambiguous_direction": ambiguous["status"] == "AMBIGUOUS" and not ambiguous["candidate_edges"],
        "strict_but_holds": not contradiction["validation"]["passed"]
        and contradiction["final_decision"] == "UNRESOLVED",
    }
    return {
        "mode": "synthetic_offline_fixed_model_responses", "case_id": _CASE,
        "passed": all(checks.values()) and all(guards.values()),
        "checks": checks, "negative_checks": guards, "calls": dict(calls),
        "modules": sorted({name.rsplit(".", 1)[0] for name in calls}),
        "state_count": len(states), "candidate_count": proposals["candidate_count"],
        "dependency": {key: verified[key] for key in ("prerequisite", "dependent", "relation", "final_decision")},
        "statuses": updated["statuses"], "steps": updated["steps"],
        "current_inputs": inputs, "recomputation": recomputed,
    }
