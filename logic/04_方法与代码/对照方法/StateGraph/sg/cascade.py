"""Offline fixture adapter. The unmodified v3 snapshot owns propagation and gating."""
from collections import defaultdict
from pathlib import Path

from stategraph.state import (
    alternative_support_v3 as support,
    cascade_propagation_v3 as cascade,
    premise_gate_v3 as premise,
)

_SNAPSHOT = Path(__file__).resolve().parents[1] / "paper_snapshot/stategraph/state"
for module in (support, cascade, premise):
    if Path(module.__file__).resolve().parent != _SNAPSHOT.resolve():
        raise ImportError("Use PYTHONPATH=paper_snapshot:. to load the local v3 snapshot")

_DECISION = {"STRICT": "STRICT_DEPENDENCY", "WEAK": "WEAK_DEPENDENCY", "NONE": "NO_DEPENDENCY"}
_STATUS = {"CURRENT", "STALE", "UNCERTAIN", "NEEDS_RECOMPUTE", "HISTORICAL"}


def _flag(value):
    if type(value) is not bool:
        raise ValueError("expected a boolean flag")
    return value


def _fixture_graph(states, edges):
    types = dict.fromkeys(states, "FACT")
    verified = []
    for item in edges:
        src, dst, relation = item["src"], item["dst"], item["relation"]
        if src not in types or dst not in types or item["strength"] not in _DECISION:
            raise ValueError("unknown endpoint or dependency strength")
        if relation not in {"DEPENDS_ON", "DERIVED_FROM", "AFFECTS_ACTION"}:
            raise ValueError("unknown dependency relation")
        recompute = _flag(item.get("recompute", False))
        if relation == "AFFECTS_ACTION":
            types[dst] = "ACTION"
        elif types[dst] != "ACTION" and (relation == "DERIVED_FROM" or recompute):
            types[dst] = "DERIVED_STATE"
        if _flag(item.get("scope_ok", True)):
            # The caller supplies already verified edges, never inferred here.
            verified.append({"prerequisite": src, "dependent": dst, "relation": relation,
                             "final_decision": _DECISION[item["strength"]],
                             "validation": {"passed": True, "source": "offline_fixture"}})
    nodes = [{"state_id": key, "node_type": types[key],
              "source_status": "RECOMPUTE" if status == "NEEDS_RECOMPUTE" else status}
             for key, status in states.items()]
    return nodes, verified


def _support_inputs(nodes, roots, verified, supports):
    statuses = {n["state_id"]: n["source_status"] for n in nodes}
    candidates = defaultdict(list)
    for item in supports:
        target, ids = item["target"], item["sources"]
        if (target not in statuses or not isinstance(ids, list)
                or any(key not in statuses for key in ids) or len(ids) != len(set(ids))):
            raise ValueError("invalid support target or source IDs")
        flags = [_flag(item[k]) for k in ("independent", "sufficient", "scope_ok")]
        if ids and all(flags):
            candidates[target].append(ids)
    assessments, rejected = [], []
    targets = {e["dependent"] for e in verified if e["final_decision"] != "NO_DEPENDENCY"}
    for target in sorted(targets - roots):
        if statuses[target] == "HISTORICAL":
            continue
        request = support.support_request(target, nodes, verified, roots, statuses)
        eligible = {n["state_id"] for n in request["eligible_sources"]}
        selected = []
        for group in candidates[target]:
            if eligible.issuperset(group):
                selected = list(group)
                break
            rejected.append({"target": target, "excluded_ids": sorted(set(group) - eligible)})
        # The snapshot expects one semantic decision per dependent. The fixture
        # supplies a negative decision by default, including when no group qualifies.
        response = {"support_ids": selected, "independence_established": bool(selected),
                    "fully_supported": bool(selected), "reason": "Offline support fixture"}
        decision = support.normalize_support(response, request)
        if not decision["validation"]["passed"]:
            raise ValueError(decision["validation"]["errors"])
        decision.pop("excluded_sources")  # avoid retaining one whole graph per node
        assessments.append(decision)
    return {"assessments": assessments}, rejected


def propagate(states, roots, edges, supports, *, query=None):
    """Replay one revision of pre-labelled states. No text inference or execution."""
    if any(not isinstance(key, str) or not key or value not in _STATUS
           for key, value in states.items()):
        raise ValueError("invalid state identity or status")
    if not isinstance(roots, list) or len(set(roots)) != len(roots) or any(
            states.get(key) != "STALE" for key in roots):
        raise ValueError("roots must be unique known STALE state IDs")
    nodes, verified = _fixture_graph(states, edges)
    inputs, rejected = _support_inputs(nodes, set(roots), verified, supports)

    # The snapshot requires an incoming assertion for each change. A synthetic
    # marker supplies only its ID. Keep it out of support candidates and answers.
    markers, decisions = [], []
    for index, root in enumerate(roots):
        incoming = f"__offline_replacement_{index}"
        while incoming in states:
            incoming += "_"
        markers.append({"state_id": incoming, "node_type": "FACT"})
        decisions.append({"incoming_state_id": incoming, "existing_state_ids": [root],
                          "transition": "MARK_STALE"})
    native = cascade.propagate(nodes + markers, {"decisions": decisions}, verified, inputs)
    kept = {step["dependent"] for step in native["steps"] if step["effect"] == "KEEP"}
    bindings = {a["dependent"]: a["support_ids"] for a in inputs["assessments"]
                if a["fully_supported"] and a["dependent"] in kept}
    statuses = {key: "NEEDS_RECOMPUTE" if native["statuses"][key] == "RECOMPUTE"
                else native["statuses"][key] for key in states}
    result = {
        "mode": "offline_verified_graph_fixture",
        "statuses": statuses,
        "invalidated": sorted(key for key in native["invalidated_state_ids"]
                              if key in roots or states[key] != "STALE"),
        "alt_support": sorted(bindings),
        "bindings": bindings,
        "rejected_supports": rejected,
        "trace": native["steps"],
        "needs_recompute": native["needs_recompute"],
        "downweighted": native["downweighted_state_ids"],
        "blocked_action_ids": native["blocked_action_ids"],
        "native": native,
    }
    if query is not None:
        result["gate"] = premise.gate(nodes, native, query, verified)
    return result
