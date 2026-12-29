"""MAGE for continuous, staged work. Pure standard library, no model or file access.

The caller owns tool execution, metering, workspace versions and all external
records. Only the explicit public view and inspection results are agent inputs.
The audit log, persistence envelope and restoration IDs are host-only.
"""

from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite


THRESHOLD = 8192
ACTIVE_REVISIONS = 3
FORMAT = "mage-staged-v4.1"  # recovery format, independent of review eligibility
GUIDE = (
    "Use the public task and the current path to choose the next operation. "
    "Use Store(summary) after completing a subgoal. The recent events define its coverage. "
    "Use Backtrace(target, reason) to reopen a listed boundary before that segment. "
    "Use Review(event) to compare new evidence with earlier work and Finish() for an "
    "internal check. Inspect a prior task, event or branch by its ID as needed. Branch hints "
    "describe previous attempts only. Historical review evidence may refer to a "
    "withdrawn working copy. Read it again on the current path before using it. "
    "External releases and receipts remain in force. "
    "Only the shared submission tool delivers the work."
)
PROMPTS = {
    "compress": (
        "Summarize the supplied sequence for continuation. Preserve relevant evidence, "
        "decisions, constraints and uncertainty. Distinguish observations from inferences."
    ),
    "maintain": (
        "Check the proposed summary and its underlying steps against the task. "
        "Consider missing information, unsupported conclusions, execution errors and "
        "unmet requirements of this subgoal. Return ok=true only if justified. "
        "Give a brief evidence-based reason."
    ),
    "review": (
        "Compare the observed evidence with the earlier segments and their tasks. "
        "If earlier work needs revision, select the earliest affected eligible ID. "
        "Otherwise return a null target. Give a brief reason based on the records."
    ),
    "finish": (
        "Check progress against the current task using the supplied path. Select the "
        "earliest eligible boundary requiring further work or null if none is identified. "
        "Give a brief evidence-based reason. This check has no external effect."
    ),
}
OUTPUTS = {
    "compress": {"summary": "nonempty string"},
    "maintain": {"ok": "boolean", "reason": "nonempty string"},
    "review": {"target": "eligible ID or null", "reason": "nonempty string"},
    "finish": {"target": "eligible ID or null", "reason": "nonempty string"},
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return type(value) is str and bool(value.strip())


def _json_value(value):
    if type(value) is dict:
        return all(type(k) is str and _json_value(v) for k, v in value.items())
    if type(value) is list:
        return all(_json_value(item) for item in value)
    return (value is None or type(value) in (str, int, bool)
            or (type(value) is float and isfinite(value)))


def _wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value):
    return sha256(_wire(value).encode("utf-8")).hexdigest()


def _out(status, *, target=None, restore=None, **extra):
    return dict(status=status, target=target, restore=restore, **extra)


class MageAdapter:
    """One instance per isolated history. Both callbacks are synchronous and injected."""

    def __init__(self, decide, count_tokens):
        _require(callable(decide) and callable(count_tokens), "two callbacks required")
        self._decide = decide
        self._count = count_tokens
        self._d = {
            "windows": [], "events": {}, "segments": {}, "branches": {},
            "bottom": {"r0": {"children": []}}, "top": {"n0": {"children": []}},
            "active": [], "recent": [], "calls": [], "reviews": [],
            "pending": None, "pending_restore": None,
        }

    @property
    def _window(self):
        _require(self._d["windows"], "advance to an open stage first")
        return self._d["windows"][-1]

    @property
    def pending_restore(self):
        bid = self._d["pending_restore"]
        return self._d["branches"][bid]["restore"] if bid else None

    def confirm_restore(self, snapshot: str):
        """Called by the host after restoring only the private editable files."""
        _require(_text(snapshot) and self.pending_restore == snapshot, "wrong restoration")
        branch = self._d["branches"][self._d["pending_restore"]]
        branch["restored"] = True
        self._d["pending_restore"] = None

    def _ready(self):
        _require(self.pending_restore is None, "workspace restoration is pending")
        _require(self._d["pending"] is None, "resume the interrupted operation first")
        return self._window["stage"]

    def advance(self, stage: int, task: str):
        """Open one externally released task. An unfinished tail stays visible verbatim."""
        _require(type(stage) is int and stage >= 0 and _text(task), "invalid window")
        d = self._d
        _require(not d["windows"] or stage > self._window["stage"], "non-increasing stage")
        _require(self.pending_restore is None, "workspace restoration is pending")
        if d["recent"]:
            # No implicit model call or retroactive use of the new task.
            self._seal("raw", None, "stage_end", incomplete=d["pending"])
            d["pending"] = None
        d["windows"].append({"stage": stage, "task": task})

    def window(self, stage: int):
        """Reopen a previously released task by its public stage number."""
        _require(type(stage) is int, "integer stage required")
        for window in self._d["windows"]:
            if window["stage"] == stage:
                return dict(window)
        raise ValueError("unreleased stage")

    def _pointers(self):
        d = self._d
        segment = d["segments"][d["active"][-1]] if d["active"] else None
        prior = d["recent"] or (segment["coverage"] if segment else [])
        pb = d["events"][prior[-1]]["node"] if prior else "r0"
        return pb, segment["node"] if segment else "n0"

    @staticmethod
    def _intern(tree, prefix, parent, content):
        # Compare canonical JSON, keeping e.g. boolean true distinct from integer 1.
        children = tree[parent]["children"]
        key = _wire(content)
        for child in children:
            if _wire(tree[child]["content"]) == key:
                return child
        node = prefix + str(len(tree))
        tree[node] = {"parent": parent, "children": [], "content": content}
        children.append(node)
        return node

    def observe(self, action: str, arguments: dict, observation: str, snapshot: str):
        """Grow after a real ordinary action. snapshot is the PRE-action working version."""
        _require(_text(action) and _text(snapshot) and type(observation) is str,
                 "missing action, observation or snapshot")
        _require(type(arguments) is dict and _json_value(arguments), "JSON object required")
        _require(action.strip().lower() not in {"think", "store", "backtrace", "finish",
                                                "compress", "maintain", "revise", "review"},
                 "internal memory operations do not create public interactions")
        if self.pending_restore is not None:
            self.confirm_restore(snapshot)
        stage = self._ready()
        d = self._d
        pb, _ = self._pointers()
        content = dict(action=action, arguments=deepcopy(arguments), observation=observation)
        node = self._intern(d["bottom"], "r", pb, content)
        eid = "e" + str(len(d["events"]) + 1)
        # Re-execution of an identical node still has a fresh occurrence and checkpoint.
        d["events"][eid] = {"node": node, "snapshot": snapshot, "stage": stage}
        d["recent"].append(eid)
        d["pending"] = {"phase": "count", "source": "threshold"}
        return self.resume()

    def history(self, event: str):
        """Public replay of one real interaction, without storage or checkpoint fields."""
        d = self._d
        _require(_text(event) and event in d["events"], "unknown event")
        item = d["events"][event]
        return dict(event=event, stage=item["stage"],
                    **deepcopy(d["bottom"][item["node"]]["content"]))

    def _trace(self, events):
        return [self.history(e) for e in events]

    def _request(self, kind, **data):
        """One metered request through the sole external decision callback."""
        payload = dict(prompt=PROMPTS[kind], output=OUTPUTS[kind], **self._window, **data)
        calls = self._d["calls"]
        entry = dict(id="c" + str(len(calls) + 1), kind=kind, stage=self._window["stage"],
                     payload_sha256=_digest(payload), status="started")
        calls.append(entry)
        try:
            value = self._decide(kind, deepcopy(payload))
        except Exception as error:
            entry.update(status="interrupted", error=type(error).__name__)
            raise
        entry.update(status="invalid", response_type=type(value).__name__)
        if _json_value(value):
            entry["response"] = deepcopy(value)
        _require(type(value) is dict and set(value) == set(OUTPUTS[kind]),
                 "invalid response fields")
        if kind == "compress":
            _require(_text(value["summary"]), "empty generated summary")
        else:
            _require(_text(value["reason"]), "missing reason")
            if kind == "maintain":
                _require(type(value["ok"]) is bool, "boolean required")
            else:
                target = value["target"]
                _require(target is None or (_text(target) and target in data["eligible"]),
                         "target outside eligible boundaries")
        entry.pop("response_type")
        entry["status"] = "received"
        return entry

    def compress(self, summary: str):
        """Store an inline subgoal summary, charging only the separate verification."""
        self._ready()
        _require(_text(summary) and self._d["recent"], "summary and recent events required")
        self._d["pending"] = dict(phase="maintain", source="store", summary=summary)
        return self.resume()

    def resume(self):
        """Retry only the interrupted auxiliary operation, never replay the public tool."""
        d = self._d
        pending = d["pending"]
        _require(pending is not None and d["recent"], "no interrupted operation")
        trajectory = self._trace(d["recent"])
        event = d["recent"][-1]
        if pending["phase"] == "count":
            count = self._count(_wire(trajectory))
            _require(type(count) is int and count >= 0, "invalid token count")
            d["events"][event]["tokens"] = count
            if count < THRESHOLD:
                d["pending"] = None
                return _out("recorded", event=event)
            pending["phase"] = "compress"
        if pending["phase"] == "compress":
            generated = self._request("compress", trajectory=trajectory)
            pending.update(phase="maintain", summary=generated["response"]["summary"],
                           generation=generated["id"])
        checked = self._request("maintain", trajectory=trajectory, summary=pending["summary"])
        answer = checked["response"]
        status = "accepted" if answer["ok"] else "rejected"
        sid = self._seal(status, pending["summary"], pending["source"],
                         check=checked["id"], generation=pending.get("generation"),
                         reason=answer["reason"])
        d["pending"] = None
        if not answer["ok"]:
            # A single diagnostic redo at this boundary in this window. The next
            # candidate always goes through Maintain, including an identical replay.
            prefix = d["segments"][sid]["parent"]
            used = any(b["source"] == "maintain" and b["stage"] == self._window["stage"]
                       and b["prefix"] == prefix for b in d["branches"].values())
            if not used:
                restore = self._rollback(sid, answer["reason"], "maintain")
                return _out("revise", target=sid, restore=restore, event=event, reason=answer["reason"])
        return _out(status, target=sid, event=event, reason=answer["reason"])

    def _seal(self, status, summary, source, **metadata):
        d = self._d
        _, pt = self._pointers()
        raw = [d["events"][e]["node"] for e in d["recent"]]
        node = self._intern(d["top"], "n", pt, {"cover_nodes": raw})
        # A top node can have multiple checked versions. Each keeps its actual
        # occurrence IDs, so revisiting the node neither overwrites nor trusts them.
        sid = "s" + str(len(d["segments"]) + 1)
        d["segments"][sid] = dict(
            stage=self._window["stage"], node=node, status=status, summary=summary,
            parent=d["active"][-1] if d["active"] else None, coverage=d["recent"],
            source=source, **metadata)
        d["top"][node].setdefault("versions", []).append(sid)
        d["active"].append(sid)
        d["recent"] = []
        return sid

    def _used(self, source):
        return sum(b["stage"] == self._window["stage"] and b["source"] == source
                   for b in self._d["branches"].values())

    def revise(self, target: str, reason: str):
        """Backtrace to immediately BEFORE an active boundary. Return its host key."""
        self._ready()
        _require(self._used("proactive") < ACTIVE_REVISIONS, "active revision limit")
        return self._rollback(target, reason, "proactive")

    def _rollback(self, target, reason, source):
        d = self._d
        active = d["active"]
        _require(_text(reason) and _text(target), "target and reason required")
        _require(target in active or (target == "recent" and d["recent"]),
                 "unknown or inactive boundary")
        index = len(active) if target == "recent" else active.index(target)
        start = d["recent"] if target == "recent" else d["segments"][target]["coverage"]
        restore = d["events"][start[0]]["snapshot"]
        bid = "b" + str(len(d["branches"]) + 1)
        d["branches"][bid] = dict(
            stage=self._window["stage"], target=target, source=source, reason=reason,
            prefix=active[index - 1] if index else None, segments=active[index:],
            recent=d["recent"], restore=restore, restored=False)
        del active[index:]
        d["recent"] = []
        d["pending_restore"] = bid
        return restore

    def _segment(self, sid, *, full=False):
        item = self._d["segments"][sid]
        result = dict(id=sid, stage=item["stage"], status=item["status"],
                      coverage=list(item["coverage"]))
        if item["status"] == "accepted":
            result["summary"] = item["summary"]
        elif item["status"] == "rejected":
            result["reason"] = item["reason"]
        if full or item["status"] != "accepted":
            result["trajectory"] = self._trace(item["coverage"])
        return result

    def branch(self, branch_id: str):
        """Inspect an abandoned suffix as history. This does not activate its summaries."""
        d = self._d
        _require(_text(branch_id) and branch_id in d["branches"], "unknown branch")
        b = d["branches"][branch_id]
        return dict(id=branch_id, active=False, reason=b["reason"], stage=b["stage"],
                    prefix=b["prefix"], segments=[self._segment(s, full=True) for s in b["segments"]],
                    recent=self._trace(b["recent"]))

    def _live_events(self):
        ids = set(self._d["recent"])
        for sid in self._d["active"]:
            ids.update(self._d["segments"][sid]["coverage"])
        return ids

    def review(self, evidence_id: str):
        """Check new public evidence against earlier work. No result labels are inputs."""
        stage = self._ready()
        evidence = self.history(evidence_id)
        _require(evidence["stage"] == stage, "evidence must be observed in this window")
        _require(evidence_id in self._live_events(), "withdrawn evidence must be read again")
        d = self._d
        eligible = [sid for sid in d["active"]
                    if int(d["segments"][sid]["coverage"][-1][1:]) < int(evidence_id[1:])]
        if not eligible:
            return _out("skipped", event=evidence_id)
        tasks = {w["stage"]: w["task"] for w in d["windows"]}
        prior = [dict(self._segment(s, full=True), task=tasks[d["segments"][s]["stage"]])
                 for s in eligible]
        call = self._request("review", evidence=evidence, segments=prior, eligible=eligible)
        d["reviews"].append(dict(event=evidence_id, check=call["id"], candidates=eligible))
        return self._diagnosis(call, event=evidence_id)

    def finish(self):
        """Optional internal draft check. Never submits, grades or edits a file."""
        self._ready()
        d = self._d
        eligible = list(d["active"]) + (["recent"] if d["recent"] else [])
        if not eligible:
            return _out("skipped")
        call = self._request("finish", eligible=eligible, path=self.view())
        return self._diagnosis(call)

    def _diagnosis(self, call, **extra):
        target = call["response"]["target"]
        if target is None:
            return _out("unchanged", reason=call["response"]["reason"], **extra)
        if call["kind"] == "finish" and self._used("finish") >= 1:
            return _out("rejected", target=target, reason=call["response"]["reason"], **extra)
        restore = self._rollback(target, call["response"]["reason"], call["kind"])
        return _out("revise", target=target, restore=restore, reason=call["response"]["reason"], **extra)

    def _hints(self):
        d = self._d
        pb, pt = self._pointers()
        alternatives = [deepcopy(d["bottom"][c]["content"]) for c in d["bottom"][pb]["children"]]
        versions = [v for c in d["top"][pt]["children"] for v in d["top"][c]["versions"]]
        prior = []
        for sid in versions:
            item = d["segments"][sid]
            hint = dict(id=sid, stage=item["stage"], status=item["status"])
            if item["status"] == "accepted":
                hint["previous_summary"] = item["summary"]
            if item["status"] == "rejected":
                hint["reason"] = item["reason"]
            prior.append(hint)
        diagnostics = [dict(branch=bid, reason=b["reason"], source=b["source"],
                            target=b["target"], stage=b["stage"])
                       for bid, b in d["branches"].items()
                       if b["prefix"] == (d["active"][-1] if d["active"] else None)]
        return dict(raw_children=alternatives, prior_segments=prior, diagnostics=diagnostics)

    def view(self):
        """The public model view. Storage IDs and failed summary text stay private."""
        d = self._d
        live = self._live_events()
        evidence, historical = [], []
        for eid in dict.fromkeys(r["event"] for r in d["reviews"]):
            record = self.history(eid)
            if eid in live and record["stage"] == self._window["stage"]:
                evidence.append(record)
            else:
                historical.append(dict(record, on_active_path=eid in live,
                                       historical=True, fresh_read_required=True))
        return dict(
            guide=GUIDE, **self._window, stages=[w["stage"] for w in d["windows"]],
            path=[self._segment(sid) for sid in d["active"]],
            recent=self._trace(d["recent"]), hints=self._hints(),
            branches=list(d["branches"]), review_evidence=evidence,
            historical_review_evidence=historical,
            boundaries=list(d["active"]) + (["recent"] if d["recent"] else []),
            proactive_remaining=ACTIVE_REVISIONS - self._used("proactive"),
            interrupted=d["pending"] is not None, awaiting_restore=self.pending_restore is not None,
        )

    def audit(self):
        pb, pt = self._pointers()
        return dict(deepcopy(self._d), pointers={"bottom": pb, "top": pt})

    def dump(self):
        """Return a host-only JSON envelope. The caller binds it to the run identity."""
        state = deepcopy(self._d)
        return {"format": FORMAT, "state": state, "sha256": _digest(state)}

    @classmethod
    def load(cls, state, decide, count_tokens):
        """Rehydrate without issuing any requests, token counts or workspace operations."""
        _require(type(state) is dict and state.get("format") == FORMAT, "wrong format")
        data = state.get("state")
        _require(type(data) is dict and _json_value(data) and state.get("sha256") == _digest(data),
                 "damaged state")
        obj = cls(decide, count_tokens)
        _require(set(data) == set(obj._d), "incomplete state")
        obj._d = deepcopy(data)
        try:
            for key, prefix in (("events", "e"), ("segments", "s"), ("branches", "b"),
                                ("bottom", "r"), ("top", "n")):
                entries = obj._d[key]
                start = 0 if key in ("bottom", "top") else 1
                ids = [prefix + str(i + start) for i in range(len(entries))]
                obj._d[key] = {identifier: entries[identifier] for identifier in ids}
            obj._check()
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise ValueError("inconsistent MAGE state") from error
        return obj

    def _check(self):
        """Check paths and receipt links, including archived, inactive attempts."""
        d = self._d
        windows = [w["stage"] for w in d["windows"]]
        _require(windows == sorted(set(windows)), "invalid window order")
        for layer, root in (("bottom", "r0"), ("top", "n0")):
            tree = d[layer]
            children = [c for parent in tree.values() for c in parent["children"]]
            _require(sorted(children) == sorted(set(tree) - {root}), "invalid tree coverage")
            for p, node in tree.items():
                _require(all(tree[c]["parent"] == p for c in node["children"]), "invalid parent")
        for e in d["events"].values():
            _require(e["stage"] in windows and _text(e["snapshot"]), "invalid checkpoint")
            _require(e["node"] in d["bottom"] and e["node"] != "r0", "invalid raw node")
        for sid, s in d["segments"].items():
            parent = d["segments"][s["parent"]]["node"] if s["parent"] else "n0"
            top = d["top"][s["node"]]
            _require(top["parent"] == parent and sid in top["versions"], "invalid top path")
            raw = [d["events"][e]["node"] for e in s["coverage"]]
            _require(raw and raw == top["content"]["cover_nodes"], "wrong coverage")
            previous = "r0" if parent == "n0" else d["top"][parent]["content"]["cover_nodes"][-1]
            for eid, node in zip(s["coverage"], raw):
                _require(d["events"][eid]["stage"] == s["stage"], "mixed windows")
                _require(d["bottom"][node]["parent"] == previous, "non-contiguous segment")
                previous = node
            if s["status"] == "raw":
                _require(s["summary"] is None and s["source"] == "stage_end", "false raw tail")
                continue
            call = d["calls"][int(s["check"][1:]) - 1]
            _require(call["id"] == s["check"] and call["kind"] == "maintain"
                     and call["status"] == "received" and call["stage"] == s["stage"],
                     "missing verification")
            _require(s["status"] == ("accepted" if call["response"]["ok"] else "rejected"),
                     "incorrect verification state")
            task = d["windows"][windows.index(s["stage"])]
            payload = dict(prompt=PROMPTS["maintain"], output=OUTPUTS["maintain"],
                           **task, trajectory=self._trace(s["coverage"]), summary=s["summary"])
            _require(_digest(payload) == call["payload_sha256"], "unverified summary or trace")
        seen_s, seen_e = [], []
        for parent, segments, recent in [(None, d["active"], d["recent"])] + [
                (b["prefix"], b["segments"], b["recent"]) for b in d["branches"].values()]:
            for sid in segments:
                _require(d["segments"][sid]["parent"] == parent, "invalid branch")
                seen_s.append(sid)
                seen_e.extend(d["segments"][sid]["coverage"])
                parent = sid
            prior = d["segments"][parent]["coverage"][-1] if parent else None
            previous = d["events"][prior]["node"] if prior else "r0"
            for eid in recent:
                current = d["events"][eid]["node"]
                _require(d["bottom"][current]["parent"] == previous, "invalid tail")
                seen_e.append(eid)
                previous = current
        _require(sorted(seen_s) == sorted(d["segments"]) and sorted(seen_e) == sorted(d["events"]),
                 "missing or duplicate occurrence")
        pending = [b for b, row in d["branches"].items() if not row["restored"]]
        _require(pending == ([d["pending_restore"]] if d["pending_restore"] else []),
                 "inconsistent recovery marker")
        for b in d["branches"].values():
            head = d["segments"][b["segments"][0]]["coverage"] if b["segments"] else b["recent"]
            _require(b["restore"] == d["events"][head[0]]["snapshot"], "incorrect checkpoint")
