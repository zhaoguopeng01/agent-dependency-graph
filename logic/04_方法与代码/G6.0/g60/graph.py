"""Versioned evidence and conservative truth maintenance over one sealed historical epoch."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import re
from .contracts import (Binding, Claim, Direct, FlatWrite, Observation, Write,
                        digest, index, require)


def quote(text, span):
    require(span.strip() and span in text, "unverifiable evidence span")


def parents(binding):
    if not binding:
        return set()
    return {link.parent for route in binding.routes for link in route} | {
        link.parent for link in binding.weak}


def numeric(v):
    if not re.fullmatch(r"[-+]?\d{1,24}(\.\d{1,12})?", v):
        raise ValueError("expected a decimal")
    return Fraction(v)


def operation(f, left, right):
    return {"+": left.__add__, "-": left.__sub__,
            "*": left.__mul__, "/": left.__truediv__}[f.op](right)


def arithmetic(b, claims):
    f = b.formula
    if not f:
        return None
    require((f.right_node is None) != (f.constant is None), "formula operand missing or repeated")
    used = {f.left} | ({f.right_node} if f.right_node else set())
    require(b.routes and any(used <= {x.parent for x in route if x.relation == "DERIVED_FROM"}
                             for route in b.routes), "formula unbound")
    quote(claims[b.target].quote, f.rule_quote)
    try:
        left = numeric(claims[f.left].value)
        right = numeric(claims[f.right_node].value if f.right_node else f.constant)
        actual = operation(f, left, right)
        return {"verified": actual == numeric(claims[b.target].value), "result": str(actual)}
    except (ValueError, ZeroDivisionError):
        return {"verified": False, "result": None}


class History:
    """Immutable source claims with append-only epochs of time-stamped support revisions."""

    def __init__(self):
        self.sources: dict[str, Observation] = {}
        self.claims: dict[str, Claim] = {}
        self.origin = {}
        self.archived = set()
        self.bindings: dict[str, Binding] = {}
        self.formulas = {}
        self.log = []

    def targets(self):
        return [c.model_dump() | {"source": self.origin[k], "archived": k in self.archived}
                for k, c in self.claims.items()]

    def public(self):
        return {"history": [o.model_dump() for o in self.sources.values()], "targets": self.targets()}

    def snapshot(self):
        return self.public() | {"dependencies": [b.model_dump() for b in self.bindings.values()],
                                "arithmetic": deepcopy(self.formulas)}

    def commit(self, event, write):
        # Transactional: failed validation cannot silently advance a historical version.
        copy = deepcopy(self)
        copy._append(event, write)
        self.__dict__.update(copy.__dict__)

    def _append(self, event: Observation, write: Write | FlatWrite):
        require(event.id not in self.sources, "observation reused")
        self.sources[event.id] = event
        require(bool(write.claims) == (write.context_reason is None), "context-only reason mismatch")
        require(len(set(write.archive)) == len(write.archive)
                and set(write.archive) <= self.claims.keys() - self.archived, "archive unknown or repeated")
        self.archived.update(write.archive)
        for c in write.claims:
            require(c.id not in self.claims, "immutable historical item ID reused")
            quote(event.text, c.quote)
            self.claims[c.id] = c
            self.origin[c.id] = event.id
            if c.initial == "HISTORICAL" or c.kind == "RECORD":
                self.archived.add(c.id)
        if isinstance(write, Write):
            for b in index(write.bindings, self.claims, exact=False).values():
                self.install(b)
        self.log.append({"ordinal": len(self.log) + 1, "source": event.id,
                         "write": write.model_dump(), "snapshot_sha256": digest(self.snapshot())})

    def install(self, b):
        require(b.target in self.claims and b.target not in self.archived,
                "cannot revise supports of archived or unknown target")
        require(b.routes or b.weak, "empty explanation")
        seen = set()
        for route in b.routes + ([b.weak] if b.weak else []):
            signature = frozenset((l.parent, l.window) for l in route)
            require(route and len(route) == len(signature), "empty or duplicate condition")
            require(signature not in seen, "duplicate route")
            seen.add(signature)
            for link in route:
                require(link.parent in self.claims and link.parent != b.target, "invalid premise")
                quote(self.claims[link.parent].quote, link.parent_quote)
                quote(self.claims[b.target].quote, link.target_quote)
                if link.window:
                    require(link.window in link.parent_quote or link.window in link.target_quote,
                            "window absent from historical evidence")
                if link.basis == "CALCULATION":
                    require(b.formula is not None and link.parent in {b.formula.left, b.formula.right_node},
                            "unverified numeric input")
        check = arithmetic(b, self.claims)
        self.bindings[b.target] = b
        self.formulas[b.target] = check

    def direct(self, d: Direct, update):
        require(d.target in self.claims, "unknown update target")
        c = self.claims[d.target]
        require(c.field == d.field, "change to another field")
        quote(c.quote, d.old_quote)
        quote(update.text, d.update_quote)
        require(bool(d.support) == (d.action == "RENEW"), "unexpected or missing substitute")
        if d.support:
            require(d.support.sufficient and (d.support.value, d.support.scope, d.support.use) ==
                    (c.value, c.scope, c.use), "substitute changes use, scope or value")
        require((d.action == "EXCEPTION") == bool(d.window), "scoped update lacks window")
        if d.window:
            quote(d.update_quote, d.window)
        if d.new_number is not None:
            require(d.action == "REPLACE", "unconfirmed numeric replacement")
            numbers = re.findall(r"(?<![\d.])[-+]?\d+(?:\.\d+)?(?!\d)", d.update_quote.replace(",", ""))
            require(d.new_number in numbers, "numeric replacement absent from update")
            numeric(c.value)


HIT = {"STALE", "NEEDS_RECOMPUTE"}


def infer(h, changes, *, grouped=True, uncertain=()):
    """Three-valued positive logic. Cycles require a grounded support path to turn true.
    No return edge can establish its own independent support. Re-evaluate after a repair.
    """
    state, direct, reasons, exceptions, weak = {}, set(), {}, {}, set()
    fresh, renewed, recomputed = {}, set(), {}
    for k, c in h.claims.items():
        d, b = changes.get(k), h.bindings.get(k)
        if k in h.archived:
            state[k], reasons[k] = "HISTORICAL", "already historical"
        elif k in uncertain:
            state[k], reasons[k] = "UNCERTAIN", "unresolved evidence dispute"
        elif d and d.action in {"RETRACT", "REPLACE"}:
            state[k] = "STALE" if d.action == "RETRACT" else "HISTORICAL"
            reasons[k] = d.action
            direct.add(k)
            if d.new_number is not None:
                fresh[k] = numeric(d.new_number)
        elif d and d.action == "RENEW":
            renewed.add(k)
            state[k], reasons[k] = "CURRENT", "independent incoming support"
        elif c.initial == "UNCERTAIN" or (d and d.action == "UNCERTAIN"):
            state[k], reasons[k] = "UNCERTAIN", "uncertain source"
        elif h.formulas.get(k) and not h.formulas[k]["verified"]:
            state[k], reasons[k] = "UNCERTAIN", "old value not reproducible"
        elif not b or not b.routes:
            state[k], reasons[k] = "CURRENT", "direct old warrant"
        if d and d.action == "EXCEPTION":
            exceptions[k] = d.window
        if d and d.action == "WEAK":
            weak.add(k)

    def condition(link):
        p = link.parent
        if link.basis == "INFERRED":
            return "?"
        if p in direct or state.get(p) in HIT:
            return "-"
        if state.get(p) != "CURRENT":
            return "?"
        if p in exceptions:
            if not link.window:
                return "?"
            if link.window.casefold() == exceptions[p].casefold():
                return "-"
            # Different strings may describe intersecting time spans.
            if not disjoint(link.window, exceptions[p]):
                return "?"
        return "+"

    def evaluate(k):
        b = h.bindings[k]
        routes = b.routes
        if not grouped:
            # Pairwise control keeps independently sufficient single sources, but
            # cannot distinguish alternative *conjunctions* of several conditions.
            mandatory = [l for r in b.routes if len(r) > 1 for l in r]
            routes = [r for r in b.routes if len(r) == 1]
            if mandatory:
                routes.append(mandatory)
        signs = [[condition(l) for l in route] for route in routes]
        good = [i for i, s in enumerate(signs) if all(v == "+" for v in s)]
        cut = [i for i, s in enumerate(signs) if "-" in s]
        return signs, good, cut

    def refreshed(k):
        b, c = h.bindings[k], h.claims[k]
        f = b.formula
        if not f or c.kind != "VALUE" or len(b.routes) != 1:
            return None
        # Only recompute a verified pure numerical use. A new input cannot restore
        # an authorization, a time window, or unrelated failed preconditions.
        operands = {f.left} | ({f.right_node} if f.right_node else set())
        route = b.routes[0]
        if (not fresh.keys() & operands or {x.parent for x in route} != operands or
            any(x.basis != "CALCULATION" or x.window or x.parent in exceptions
                or x.parent in weak for x in route)):
            return None
        def value(p):
            if p in fresh:
                return fresh[p]
            return numeric(h.claims[p].value) if state.get(p) == "CURRENT" else None
        a = value(f.left)
        v = value(f.right_node) if f.right_node else numeric(f.constant)
        if a is None or v is None or (v == 0 and f.op == "/"):
            return None
        return operation(f, a, v)

    # Finite least fixed point. Known signs never flip. Unexplained cycles stay unknown.
    rounds = []
    while True:
        resolved = {}
        for k in h.claims.keys() - state.keys():
            b = h.bindings[k]
            signs, good, cut = evaluate(k)
            if good:
                resolved[k] = ("CURRENT", "sufficient support")
            elif len(cut) == len(signs) and b.exhaustive:
                if b.formula and any(p not in state for p in parents(b)):
                    continue
                replacement = refreshed(k)
                if replacement is not None:
                    fresh[k] = replacement
                    recomputed[k] = str(replacement)
                    if replacement == numeric(h.claims[k].value):
                        resolved[k] = ("CURRENT", "same value after recomputation")
                        renewed.add(k)
                        continue
                resolved[k] = ("NEEDS_RECOMPUTE" if b.formula else "STALE", "all routes broken")
        if not resolved:
            break
        rounds.append(sorted(resolved))
        for k, (verdict, why) in resolved.items():
            state[k], reasons[k] = verdict, why
    for k in h.claims.keys() - state.keys():
        state[k], reasons[k] = "UNCERTAIN", "cycle, unverified or incomplete support"
    paths, alt = {}, []
    for k, b in h.bindings.items():
        signs, good, cut = evaluate(k)
        paths[k] = {"conditions": signs, "surviving": good, "lost": cut}
        if state[k] == "CURRENT" and good and cut:
            alt.append(k)
        if any(condition(link) == "-" for link in b.weak):
            weak.add(k)
    # Weak evidence only prompts local review. It never invalidates a downstream path.
    for k in weak:
        if state[k] == "CURRENT":
            state[k], reasons[k] = "DOWNWEIGHT", "weak influence"
    revoked = direct | {k for k, s in state.items() if s in HIT}
    return {"statuses": dict(sorted(state.items())), "invalidated": sorted(revoked),
            "alt_support": sorted(set(alt) | renewed), "recomputed": recomputed,
            "reasons": reasons, "rounds": rounds, "paths": paths,
            "exceptions": exceptions, "direct": sorted(direct)}


def disjoint(a, b):
    """Non-overlap only for explicit dates or distinct weekday tokens, never fuzzy text."""
    from datetime import date
    days = "monday tuesday wednesday thursday friday saturday sunday".split()
    if a.lower() in days and b.lower() in days:
        return a.lower() != b.lower()
    try:
        return date.fromisoformat(a) != date.fromisoformat(b)
    except ValueError:
        return False

