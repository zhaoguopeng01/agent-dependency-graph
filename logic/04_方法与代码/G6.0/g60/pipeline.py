"""Incremental observation -> sealed prefix -> direct update -> independent review -> projection."""
from copy import deepcopy

from .contracts import (Arbitration, Changes, Dialogue, FlatDecisions, FlatWrite, Reviews,
                        Write, digest, index, issue, require)
from .graph import History, infer, parents, quote


def agrees(a, b):
    return a is not None and b is not None and (
        a.action, a.window, a.new_number, a.support) == (
        b.action, b.window, b.new_number, b.support)


def _prediction(case, run, h, state):
    require(set(state["statuses"]) == h.claims.keys(), "not all old items adjudicated")
    return dict(case_id=case, run_id=run, observations=dict(h.origin),
                statuses=dict(state["statuses"]), invalidated=list(state["invalidated"]),
                alt_support=list(state["alt_support"]))


def _state(k, proof):
    if k in proof["invalidated"]:
        return "LOST"
    if proof["statuses"][k] in {"DOWNWEIGHT", "UNCERTAIN"}:
        return "UNKNOWN"
    return "HOLDS"


def _inspect(h, change, d, first, direct):
    response = d.ask("reverse", h.public() | {"update": change.model_dump()}, Reviews)
    reviews = index(response.checks, h.claims)
    disputes = {}
    for k, r in reviews.items():
        quote(h.claims[k].quote, r.old_quote)
        quote(change.text, r.update_quote)
        ids = set(r.parents)
        require(len(r.parents) == len(ids) and ids <= h.claims.keys() - {k}, "bad reverse IDs")
        if r.direct:
            require(r.direct.target == k, "reverse target mismatch")
            h.direct(r.direct, change)
        require(r.finding != "LOST" or r.parents or r.direct, "unsupported withdrawal")
        if k in h.archived:
            continue
        old = h.bindings.get(k)
        causes = []
        if r.finding != _state(k, first):
            causes.append("different conclusion")
        if ids - parents(old):
            causes.append("missing old dependency")
        if (r.direct or k in direct) and not agrees(r.direct, direct.get(k)):
            causes.append("unseen or conflicting direct change")
        if old and any(l.basis == "INFERRED" for route in old.routes for l in route):
            causes.append("inferred condition")
        if h.formulas.get(k) and not h.formulas[k]["verified"]:
            causes.append("calculation")
        if r.finding == "HOLDS" and ids and ids <= set(first["invalidated"]):
            causes.append("cited sources all revoked")
        if causes:
            disputes[k] = causes
    return reviews, disputes


def _arbitrate(h, d, reviews, disputes, direct):
    h2, direct2 = deepcopy(h), dict(direct)
    unresolved, verified, edits = set(), set(), []
    if not disputes:
        return h2, direct2, unresolved, verified, edits
    # No update, forward output, scores, graph or proposed verdict enters this request.
    # Only old endpoints are nominated. Re-derive even replacements independently.
    nominations = [{"target": k, "inspect": sorted(set(reviews[k].parents) | parents(h.bindings.get(k)))}
                   for k in sorted(disputes)]
    result = d.ask("check", h.public() | {"inspect": nominations}, Arbitration)
    for k, item in index(result.findings, disputes).items():
        c, review = h.claims[k], reviews[k]
        require(item.field == c.field, "dispute changed identity")
        quote(c.quote, item.old_quote)
        require((item.result == "REBUILD") == (item.binding is not None), "invalid repair authority")
        if item.result == "UNRESOLVED":
            unresolved.add(k)
            continue
        if review.direct:
            proposal, old = review.direct, direct.get(k)
            if old and not agrees(proposal, old):
                unresolved.add(k)
                continue
            if not old:
                if (proposal.action == "RENEW" or
                        (proposal.action in {"REPLACE", "RETRACT"}) != (review.finding == "LOST")):
                    unresolved.add(k)
                    continue
                direct2[k] = proposal
                edits.append({"target": k, "recovered_direct": proposal.model_dump()})
        elif k in direct:
            unresolved.add(k)
            continue
        if item.result == "INDEPENDENT":
            prior = h.bindings.get(k)
            require(prior and not prior.formula and not review.parents and
                    not review.direct and review.finding == "HOLDS" and item.old_quote == c.quote,
                    "independent warrant not established")
            del h2.bindings[k]
            h2.formulas.pop(k, None)
            edits.append({"target": k, "removed_parents": sorted(parents(prior)),
                          "at": len(h.sources) + 1, "independent_source": h.origin[k]})
            continue
        if item.binding:
            b = item.binding
            require(b.target == k, "cannot patch a different item")
            prior = h.bindings.get(k)
            allowed = parents(prior) | set(review.parents)
            require(parents(b) <= allowed, "repair lacks second source of old dependency")
            # Identity agreement never promotes an inferred condition. Only a rederived
            # explicit bridge or verified calculation can replace it.
            if review.finding == "UNKNOWN":
                unresolved.add(k)
                continue
            h2.install(b)
            verified.add(k)
            edits.append({"target": k, "added_parents": sorted(parents(b) - parents(prior)),
                          "removed_parents": sorted(parents(prior) - parents(b)),
                          "at": len(h.sources) + 1, "binding": b.model_dump()})
        b = h2.bindings.get(k)
        if item.result == "CONFIRM" and "missing old dependency" in disputes[k]:
            # A nomination alone cannot cause an edge to appear.
            if review.finding == "LOST" and k not in direct2 and not b:
                unresolved.add(k)
    return h2, direct2, unresolved, verified, edits


def _graph_update(h, update, dialogue, grouped, reverse):
    result = dialogue.ask("forward", h.snapshot() | {"update": update.model_dump()}, Changes)
    direct = index(result.changes, h.claims, exact=False)
    for x in direct.values():
        h.direct(x, update)
    fresh = {k for k, d in direct.items() if d.action == "RENEW"}
    first = infer(h, direct, grouped=grouped, uncertain=() if reverse else fresh)
    report = {"forward": first, "disputes": {}, "edits": [], "final": first}
    if not reverse:
        return report
    reviews, disputes = _inspect(h, update, dialogue, first, direct)
    h2, fixed, unclear, verified, edits = _arbitrate(h, dialogue, reviews, disputes, direct)
    final = infer(h2, fixed, grouped=grouped, uncertain=unclear)
    # A proposed link can be historical without being broken. Only evidence propagation
    # from the actual update may revoke it. Preserve conflicts the proofs cannot settle.
    # A change to one link can cause a downstream contradiction in a previously
    # uncontested item. Trace all items, without asking for another semantic vote.
    while True:
        conflicts = {k for k, r in reviews.items() if k not in h.archived and
                     _state(k, final) not in (r.finding, "UNKNOWN")} - unclear
        if not conflicts:
            break
        unclear.update(conflicts)
        final = infer(h2, fixed, grouped=grouped, uncertain=unclear)
    report.update(final=final, edits=edits, disputes=disputes, unresolved=sorted(unclear),
                  reviewed_graph=h2.snapshot(), verified=sorted(verified))
    return report


def _flat_update(h, update, d):
    visible = h.public() | {"update": update.model_dump()}

    def read(stage, wanted):
        obj = d.ask(stage, visible | {"inspect": sorted(wanted)}, FlatDecisions)
        decisions = index(obj.decisions, wanted)
        for k, decision in decisions.items():
            quote(h.claims[k].quote, decision.old_quote)
            quote(update.text, decision.update_quote)
        return decisions

    choices = read("whole", h.claims)
    check = read("whole_review", h.claims)
    diff = {k for k in choices if choices[k].action != check[k].action}
    if diff:
        choices.update(read("whole_resolve", diff))
    trans = {"REPLACE": "HISTORICAL", "RETRACT": "STALE", "RECOMPUTE": "NEEDS_RECOMPUTE",
             "WEAK": "DOWNWEIGHT", "UNCERTAIN": "UNCERTAIN"}
    states = {k: "HISTORICAL" if k in h.archived else trans.get(x.action, h.claims[k].initial)
              for k, x in choices.items()}
    invalid = [k for k, x in choices.items() if k not in h.archived
               and x.action in {"REPLACE", "RETRACT", "RECOMPUTE"}]
    return {"disputes": sorted(diff), "final": {"statuses": states,
            "invalidated": sorted(invalid), "alt_support": []}}


class Session:
    """An explicit ingestion boundary. A terminal failure must be retained, never retagged."""

    def __init__(self, method, respond, *, reverse=True):
        require(method in {"g60", "edge_cascade", "full_context"}, "unknown method")
        require(type(reverse) is bool and (reverse or method != "full_context"), "invalid ablation")
        self.method, self.reverse = method, reverse
        self.dialogue, self._h = Dialogue(respond), History()
        self._pin, self.phase = None, "history"

    def ingest(self, observation):
        require(self.phase == "history", "history is closed")
        self.phase = "failed"
        event = issue(observation, self._h.sources)
        flat = self.method == "full_context"
        payload = self._h.snapshot() if not flat else self._h.public()
        write = self.dialogue.ask("read" if flat else "write",
                                  payload | {"incoming": event.model_dump()}, FlatWrite if flat else Write)
        self._h.commit(event, write)
        self.phase = "history"
        return deepcopy(self._h.log[-1])

    def seal(self):
        require(self.phase == "history" and self._h.claims, "no open history with old items")
        self._pin = digest([self._h.snapshot(), self._h.log, self.dialogue.events])
        self.phase = "sealed"
        return self._pin

    def checkpoint(self):
        require(self.phase == "sealed", "checkpoint must precede any update")
        return {"pin": self._pin, "mode": "flat" if self.method == "full_context" else "graph",
                "history": self._h.public()["history"], "events": deepcopy(self.dialogue.events)}

    @classmethod
    def resume(cls, archive, method, respond, *, expected_pin, reverse=True):
        """Reuse exactly the same historical extraction across ablations. No fresh requests."""
        require(archive["pin"] == expected_pin, "checkpoint mismatch")
        require(archive["mode"] == ("flat" if method == "full_context" else "graph"),
                "incompatible extraction")
        tape = iter(archive["events"])

        def recorded(request):
            record = next(tape, None)
            require(record is not None and request == record["request"], "changed write")
            return record["response"]

        session = cls(method, recorded, reverse=reverse)
        for obs in archive["history"]:
            session.ingest(obs)
        require(session.seal() == expected_pin and session.checkpoint() == archive and
                next(tape, None) is None, "invalid historical record")
        session.dialogue.callback = respond
        return session

    def update(self, observation, *, case_id, run_id):
        require(self.phase == "sealed", "seal the historical graph before the single update")
        self.phase = "failed"
        require(all(type(x) is str and x and x == x.strip() for x in (case_id, run_id)), "invalid run")
        require(self._pin == digest([self._h.snapshot(), self._h.log, self.dialogue.events]),
                "historical record changed")
        update = issue(observation, self._h.sources)
        if self.method == "full_context":
            trace = _flat_update(self._h, update, self.dialogue)
        else:
            trace = _graph_update(self._h, update, self.dialogue, self.method == "g60", self.reverse)
        prediction = _prediction(case_id, run_id, self._h, trace["final"])
        packet = dict(method=self.method, reverse=self.reverse,
                      version="G6.0-offline.1", history_sha256=self._pin,
                      observations=[x.model_dump() for x in self._h.sources.values()] + [update.model_dump()],
                      versions=deepcopy(self._h.log), historical=self._h.snapshot(), trace=trace,
                      prediction=prediction, events=deepcopy(self.dialogue.events))
        self.phase = "closed"
        return packet | {"sha256": digest(packet)}


def run(method, case_id, run_id, history, update, respond, *, reverse=True, trace=None):
    if trace is not None:
        require(type(trace) is list and not trace, "fresh trace required")
    s = Session(method, respond, reverse=reverse)
    try:
        for entry in history:
            s.ingest(entry)
        s.seal()
        return s.update(update, case_id=case_id, run_id=run_id)
    except Exception as exc:
        if trace is not None:
            trace.append({"failure": type(exc).__name__, "detail": str(exc),
                          "stage": s.phase, "commits": deepcopy(s._h.log),
                          "events": deepcopy(s.dialogue.events)})
        raise


def verify(packet):
    """Recreate every typed write, request boundary and state from the sealed local trace."""
    require(digest({k:v for k,v in packet.items() if k != "sha256"}) == packet["sha256"],
            "packet changed")
    tape = iter(packet["events"])

    def replay(request):
        event = next(tape, None)
        require(event is not None and request == event["request"] and
                digest(request) == event["request_sha256"], "displaced reply")
        return event["response"]

    p = packet["prediction"]
    obs = packet["observations"]
    result = run(packet["method"], p["case_id"], p["run_id"], obs[:-1], obs[-1],
                 replay, reverse=packet["reverse"])
    require(next(tape, None) is None and result == packet, "trace or output mismatch")
    return True

