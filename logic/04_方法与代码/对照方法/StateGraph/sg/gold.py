"""Evaluation-only projection of StateChangeBench v5. Never used to build model inputs."""

from .metrics import _RELATIONS, _check, _identifier, _items


_DEPTH = {"D0": 0, "D1": 1, "D2": 2, "D3_PLUS": 3}
_STRENGTH = {"STRICT": "STRICT", "SOFT": "WEAK"}


def _convert(row):
    case = row["case_id"]

    def require(ok, reason):
        _check(ok, f"{case}: {reason}")

    def ids(field, name):
        values = row[field]
        require(isinstance(values, list), f"invalid {field}")
        keys = [record[name] for record in values]
        require(all(map(_identifier, keys)) and len(keys) == len(set(keys)),
                f"invalid or duplicate {field} ID")
        return set(keys)

    require(row["benchmark_version"] == "StateChangeBench-v5", "expected StateChangeBench-v5")
    states = ids("old_states", "state_id")
    new = ids("new_states", "state_id")
    require(states and new and not states & new, "missing or overlapping old/new state IDs")
    topology = row["gold_topology"]
    stratum = row["depth_stratum"]
    depth = topology["structural_depth"]
    require(type(depth) is int and depth >= 0 and stratum in _DEPTH
            and _DEPTH[stratum] == min(depth, 3) and stratum == topology["stratum"],
            "inconsistent depth labels")
    roots = ids("root_revisions", "old_state_id")
    require(roots == {topology["root_state_id"]} and roots <= states, "inconsistent root IDs")
    revision = row["root_revisions"][0]
    require(revision["new_state_id"] in new, "missing replacement state")

    direct = _items(row, "gold_direct_invalidated_states")
    targets = _items(row, "gold_propagated_invalidated_states")
    invalid = _items(row, "gold_invalidated_states")
    keep = _items(row, "gold_keep_states")
    uncertain = _items(row, "gold_uncertain_states")
    downweighted = _items(row, "gold_downweighted_states")
    scoped = _items(row, "gold_scoped_override_states")
    require(uncertain <= states | new, "unknown uncertain state")
    uncertain_old = uncertain & states
    groups = (invalid, keep, uncertain_old, downweighted)
    require(set().union(*groups) == states and sum(map(len, groups)) == len(states),
            "old-state partition mismatch")
    require(direct <= roots and not (targets & roots) and invalid == direct | targets,
            "direct/downstream partition mismatch")
    require(depth or not targets, "D0 cannot have downstream targets")
    require(scoped <= roots & keep, "scoped root must remain globally preserved")
    effects = {"invalidate": direct, "scoped_suspend": scoped, "uncertain": uncertain_old & roots}
    require(effects.get(revision["effect"]) == roots, "inconsistent direct effect")
    statuses = row["gold_status_after"]
    require(set(statuses) == states, "incomplete gold statuses")
    for state in states:
        if state in targets:
            allowed = {"stale"}
        elif state in direct:
            allowed = {"historical", "stale"}
        elif state in uncertain_old:
            allowed = {"uncertain"}
        elif state in downweighted | scoped:
            allowed = {"current"}
        else:
            allowed = {"historical", "current"}
        require(statuses[state] in allowed, "status conflicts with gold label")

    ids("dependency_edges", "edge_id")
    edges = []
    for e in row["dependency_edges"]:
        source, dest = e["prerequisite"], e["dependent"]
        require(source in states and dest in states and source != dest, "invalid edge endpoints")
        require(e["relation"] in _RELATIONS and e["strength"] in _STRENGTH,
                "unknown v5 relation or strength")
        edges.append((source, dest, e["relation"], _STRENGTH[e["strength"]]))
    require(len(set(edges)) == len(edges), "edge projection would merge distinct entries")
    triples = {edge[:3] for edge in edges}

    # gold_propagation includes non-invalidation effects. Use the explicit
    # propagated-invalidated list, and check the recorded paths independently.
    paths = ids("gold_propagation", "state_id")
    require(paths == roots | targets | uncertain_old, "propagation path coverage mismatch")
    for step in row["gold_propagation"]:
        state, distance = step["state_id"], step["depth"]
        require(type(distance) is int and 0 <= distance <= depth
                and ((distance == 0) == (state in roots)), "invalid propagation depth")
        effect = "scoped_suspend" if state in scoped else statuses[state]
        require(effect == step["effect"], "inconsistent propagation effect")
        if distance:
            require((step["via_prerequisite"], state, step["relation"]) in triples,
                    "path uses an unknown dependency")
    return {
        "case_id": case, "depth": depth, "states": sorted(states),
        "roots": sorted(roots), "direct_roots": sorted(direct),
        "targets": sorted(targets), "preserved": sorted(keep),
        "edges": [list(edge) for edge in sorted(edges)],
        "strict_pairs": [[src, dst] for src, dst, relation, strength in sorted(edges)
                         if relation == "DEPENDS_ON" and strength == "STRICT"],
    }


def make_gold(rows: list[dict]) -> list[dict]:
    """Project raw v5 rows for sg.metrics.score. No predictions, file I/O, or filtering."""
    _check(isinstance(rows, list) and rows, "expected nonempty list of v5 rows")
    gold = []
    seen = set()
    for index, row in enumerate(rows):
        _check(isinstance(row, dict) and _identifier(row.get("case_id")), f"invalid case at {index}")
        case = row["case_id"]
        _check(case not in seen, f"duplicate case {case}")
        seen.add(case)
        try:
            gold.append(_convert(row))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{case}: malformed v5 annotation ({exc})") from exc
    return gold
