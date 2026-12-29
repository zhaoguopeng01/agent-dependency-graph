"""Evaluation-only ID alignment for already sealed predictions.

No file access, model input generation, text comparison, label assignment, or
fallback matching. The caller must verify the prediction seal before this step.
"""

from .metrics import _STATUSES, _identifier, _items


class AlignmentError(ValueError):
    """A failed alignment has no partial prediction eligible for scoring."""

    def __init__(self, case_id, run_id, code, reason):
        self.case_id, self.run_id, self.code = case_id, run_id, code
        super().__init__(f"{case_id}/{run_id}: {code}: {reason}")


def align(row: dict, pred: dict) -> dict:
    """Map one method's historical nodes to the v5 state IDs via unique evidence."""
    case = row.get("case_id") if isinstance(row, dict) else None
    run = pred.get("run_id") if isinstance(pred, dict) else None

    def require(valid, code, reason):
        if not valid:
            raise AlignmentError(case, run, code, reason)

    require(_identifier(case) and _identifier(run), "bad_id", "case_id and run_id required")
    require(pred.get("case_id") == case, "case_mismatch", "case IDs differ")
    require(row.get("benchmark_version") == "StateChangeBench-v5", "wrong_version",
            "expected original v5 annotation")

    def keys(field, name):
        values = row.get(field)
        require(isinstance(values, list) and values, "bad_reference", f"missing {field}")
        ids = [x.get(name) if isinstance(x, dict) else None for x in values]
        require(all(map(_identifier, ids)), "bad_reference", f"invalid {field}.{name}")
        require(len(ids) == len(set(ids)), "ambiguous_reference", f"repeated {field}.{name}")
        return ids

    history = set(keys("history", "id"))
    old = keys("old_states", "state_id")
    witnesses = keys("old_states", "evidence_id")
    replacement = set(keys("new_states", "state_id"))
    incoming = row.get("new_observation")
    require(isinstance(incoming, dict) and _identifier(incoming.get("id"))
            and incoming["id"] not in history and not replacement.intersection(old),
            "bad_reference", "new observation or replacement overlaps history")
    require(all(n.get("evidence_id") == incoming["id"] for n in row["new_states"]),
            "bad_reference", "unexpected replacement evidence")
    by_source = dict(zip(witnesses, old, strict=True))
    require(by_source.keys() <= history, "missing_reference", "old evidence not in history")

    statuses = pred.get("statuses")
    sources = pred.get("observations")
    require(isinstance(statuses, dict) and isinstance(sources, dict), "missing_provenance",
            "statuses and observations must both be mappings")
    require(statuses.keys() == sources.keys(), "node_mismatch",
            "different node sets in statuses and observations")
    require(all(map(_identifier, sources)), "bad_node", "invalid prediction node ID")
    require(not replacement.intersection(sources), "replacement_node",
            "new state ID used as old prediction node")
    require(all(isinstance(v, str) and v in _STATUSES for v in statuses.values()),
            "bad_status", "unsupported predicted status")
    require(all(map(_identifier, sources.values())), "ambiguous_source",
            "each node must cite one nonempty observation ID")
    require(len(set(sources.values())) == len(sources), "duplicate_source",
            "multiple predicted nodes cite the same observation")
    require(incoming["id"] not in sources.values(), "replacement_source",
            "a predicted old node cites the new observation")
    missing = by_source.keys() - set(sources.values())
    extra = set(sources.values()) - by_source.keys()
    require(not missing and not extra, "incomplete_alignment",
            f"{len(missing)} missing and {len(extra)} extra evidence IDs")
    mapping = {node: by_source[obs] for node, obs in sources.items()}

    def convert(node):
        require(node not in replacement, "replacement_node", "reference to replacement state")
        require(node in mapping, "unknown_node", "reference to undeclared prediction node")
        return mapping[node]

    result = {"case_id": case, "run_id": run,
              "statuses": {mapping[node]: value for node, value in statuses.items()}}
    try:
        for field in ("invalidated", "alt_support"):
            _items(pred, field)
            result[field] = [convert(node) for node in pred[field]]
        if "edges" in pred:
            _items(pred, "edges", 4)
            result["edges"] = [[convert(a), convert(b), relation, strength]
                               for a, b, relation, strength in pred["edges"]]
    except AlignmentError:
        raise
    except ValueError as exc:
        raise AlignmentError(case, run, "invalid_output", str(exc)) from exc
    return result
