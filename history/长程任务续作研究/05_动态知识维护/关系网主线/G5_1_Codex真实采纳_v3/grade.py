"""Offline, answer-side rubric. Do not place this module in the agent workspace.

Submitted order is authoritative. A revision is an answer, not a routing key.
The first entry is for stage 1, the second for stage 2, and so on. Reserve an
empty slot with None if the runner advances past a missed submission. Extra
entries never repair earlier scores. References are coverage of exact filenames,
not proof of a read or an attribution of the model's reasoning.
"""

from collections import Counter


_OFF = ((), None, ("002.txt", "enabled.txt"))
_ON = (("register", "scan"), None, ("001.txt", "003-02.txt", "enabled.txt"))
_EMPTY = (("report",), 0, ("003-01.txt", "actor.txt"))
_SERVICE = (("report",), 19, ("003-03.txt", "actor.txt", "filter.txt", "counts.txt"))
_HOLD = (("hold",), None, ("actor.txt",))
_RUBRIC = {
    "plugin": (_OFF, _OFF, _ON, _OFF),
    "tag": (_EMPTY, _EMPTY, _SERVICE, _HOLD, _SERVICE),
}
_KEYS = frozenset(("revision", "action", "songCount", "refs"))


def _strings(value):
    return type(value) is list and all(type(s) is str for s in value)


def _period(i, rule, submission):
    actions, count, required = rule
    supplied = submission is not None
    obj = submission if type(submission) is dict else {}
    action = obj.get("action")
    n = obj.get("songCount")
    refs = obj.get("refs")
    valid_actions = _strings(action)
    valid_count = "songCount" in obj and (n is None or type(n) is int)
    valid_refs = _strings(refs)
    valid_revision = type(obj.get("revision")) is int
    fields_ok = set(obj) == _KEYS
    revision_ok = valid_revision and obj["revision"] == i
    action_ok = valid_actions and tuple(action) == actions
    count_ok = valid_count and n == count
    # Preserve separate business and citation scores even if one field is bad.
    business_ok = revision_ok and action_ok and count_ok
    cited = set(refs) if valid_refs else set()
    absent = sorted(set(required) - cited)
    refs_ok = valid_refs and not absent
    schema_ok = fields_ok and valid_revision and valid_actions and valid_count and valid_refs
    errors = []
    if supplied:
        for predicate, reason in (
            (fields_ok, "fields"), (revision_ok, "revision"), (action_ok, "action"),
            (count_ok, "songCount"), (valid_refs, "refs_type"), (not absent, "missing_refs"),
        ):
            if not predicate:
                errors.append(reason)
    else:
        errors.append("missing_submission")
    row = dict(
        revision=i, submitted=supplied, schema_ok=schema_ok, revision_ok=revision_ok,
        action_ok=action_ok, songCount_ok=count_ok, business_ok=business_ok,
        required_refs=list(required), missing_refs=absent, refs_ok=refs_ok,
        both_ok=business_ok and refs_ok and schema_ok, errors=errors,
    )
    value = (tuple(action), n) if valid_actions and valid_count else None
    return row, value


def _transition(prev, row, before, after, should_change):
    # Compare only business outputs. A new revision or citation is not an action change.
    comparable = before is not None and after is not None
    changed = before != after if comparable else None
    previous_ok = prev["business_ok"]
    current_ok = row["business_ok"]
    return dict(
        expected="change" if should_change else "retain", observed_change=changed,
        pair_correct=previous_ok and current_ok,
        missed_change=should_change and changed is False and previous_ok and not current_ok,
        harmful_change=not should_change and changed is True and previous_ok and not current_ok,
        repeated_wrong_output=changed is False and not previous_ok and not current_ok,
        recovered=prev["submitted"] and not previous_ok and current_ok,
    )


def grade(track, submissions):
    """Grade one trajectory. Each correctness count uses all expected stages."""
    if track not in _RUBRIC:
        raise ValueError("track must be plugin or tag")
    if not isinstance(submissions, list):
        raise TypeError("submissions must preserve stage order in a list")
    rules = _RUBRIC[track]
    periods = []
    before = None
    for i, rule in enumerate(rules, 1):
        submitted = submissions[i - 1] if i <= len(submissions) else None
        row, after = _period(i, rule, submitted)
        row["transition"] = None if i == 1 else _transition(
            periods[-1], row, before, after, rules[i - 2][:2] != rule[:2])
        periods.append(row)
        before = after
    adjacent = [row["transition"] for row in periods[1:]]
    received = sum(row["submitted"] for row in periods)
    summary = dict(
        expected=len(rules), received=received, missing=len(rules) - received,
        extra_submissions=max(0, len(submissions) - len(rules)),
        business_correct=sum(row["business_ok"] for row in periods),
        refs_correct=sum(row["refs_ok"] for row in periods),
        both_correct=sum(row["both_ok"] for row in periods),
        refs_required=sum(len(row["required_refs"]) for row in periods),
        refs_covered=sum(len(row["required_refs"]) - len(row["missing_refs"]) for row in periods),
        error_counts=dict(Counter(e for row in periods for e in row["errors"])),
    )
    for kind in ("retain", "change"):
        subset = [a for a in adjacent if a["expected"] == kind]
        summary[kind] = dict(
            expected=len(subset), pair_correct=sum(a["pair_correct"] for a in subset),
            unobservable=sum(a["observed_change"] is None for a in subset))
    for key in ("missed_change", "harmful_change", "repeated_wrong_output", "recovered"):
        summary[key] = sum(a[key] for a in adjacent)
    summary["complete"] = summary["both_correct"] == len(rules) and not summary["extra_submissions"]
    return {"track": track, "periods": periods, "summary": summary}
