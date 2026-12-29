"""P1a full evaluation. Replay the complete edit history on every call."""

from copy import deepcopy


def _ref(record):
    return f"{record['id']}@{record['rev']}"


def _evaluate(records, target, t, stage, audience, covered):
    applicable = [
        r for r in records
        if r["target"] in ("*", target)
        and r.get("stage", "*") in ("*", stage)
        and r.get("aud", "*") in ("*", audience)
        and r.get("lo", t) <= t <= r.get("hi", t)
    ]
    facts = [r for r in applicable if r["kind"] == "fact"]
    proofs = {r["id"]: _ref(r) for r in applicable if r["kind"] == "proof"}
    policies = [r for r in applicable if r["kind"] in ("rule", "ban", "permit")]
    values = {r["value"] for r in facts}
    issues = set()
    if not values:
        issues.add("missing")
    elif len(values) > 1:
        issues.add("conflict")

    supports = set()
    for rule in policies:
        if rule["kind"] != "rule":
            continue
        for group in rule["groups"]:
            if all(key in proofs for key in group):
                supports.update(proofs[key] for key in group)
                break
        else:
            issues.add("unsupported")

    kinds = {r["kind"] for r in policies}
    if "ban" in kinds:
        issues.add("policy_conflict" if "permit" in kinds else "banned")
    if not covered:
        issues.add("incomplete")
    return {
        "value": next(iter(values)) if len(values) == 1 else None,
        "sources": sorted(_ref(r) for r in facts),
        "rules": sorted(_ref(r) for r in policies),
        "supports": sorted(supports),
        "issues": sorted(issues),
        "action": "HOLD" if issues else "GO",
    }


class Full:
    def __init__(self):
        self._history = []

    def step(self, step):
        self._history.append(deepcopy((step.get("drop", ()), step.get("put", ()))))
        t = len(self._history)
        active = {}
        for drops, puts in self._history:
            for key in drops:
                active.pop(key, None)
            for record in puts:
                active[record["id"]] = record

        output = {}
        for target in dict.fromkeys(step["ask"]):
            output[target] = _evaluate(
                active.values(), target, t, step.get("stage", "draft"),
                step.get("aud", "public"), step.get("covered", True),
            )
        if step.get("joint", False) and any(v["issues"] for v in output.values()):
            for result in output.values():
                if not result["issues"]:
                    result.update(issues=["shared"], action="HOLD")
        return output, {"recomputed": list(output)}
