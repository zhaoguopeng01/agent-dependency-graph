"""Independent audit for the two E streams. Offline, deterministic receipts."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import runpy
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from pathlib import Path
from statistics import median
from time import process_time_ns, perf_counter_ns
from unittest.mock import patch

from adapt_e import Desk, DATES, PROJECT, GCN, topics, facts

HERE = Path(__file__).resolve().parents[1]
E = HERE.parents[1] / "E_有效性维护_v1"
OUT = HERE / "output"


def read(path):
    return json.loads(path.read_bytes())


def table(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))


def save(path, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        with path.open("xb") as f:
            f.write(raw)


def verify_sources():
    # Read-only: each of the 3 inherited scripts has been inspected. Replace
    # the time check writer to refuse absent files as well as byte changes.
    text = (E / "memory_e.py").read_text()
    assert text[text.index("def topics("):text.index("def tokens(")] in (HERE / "adapt_e.py").read_text()
    fixed = E / "audit"
    with redirect_stdout(io.StringIO()), patch.object(sys, "argv", ["verify"]):
        folder = fixed / "timecheck"

        def frozen(filename, raw):
            assert (folder / filename).read_bytes() == raw, filename

        replay = runpy.run_path(str(folder / "check.py"))["replay"]
        replay.__globals__["persist"] = frozen
        replay()
        for p in PROJECT:
            runpy.run_path(str(fixed / ("ref_" + p) / "verify.py"))["main"]()


def direct(history):
    """Recompute with no graph, no writes and no G4 state; same extraction only."""
    last = {field: (v, source) for source, result in history for field, v in result.items()}
    action, authority = last.get("action", ("CHECK", None))
    rows = {"action": (action, [authority] if authority else [],
                       "valid" if authority else "pending",
                       "collaboration" if authority else "no-authority")}
    if "external" in last:
        report, rid = last["external"]
        rows["external"] = (report, [rid], "valid", "external-report-only")
    if action not in ("DROP", "CHECK"):
        for field, (value, doc) in last.items():
            if field in ("action", "external"):
                continue
            limited = field == "area" and action == "LOW"
            sources = [doc] + ([authority] if limited and authority != doc else [])
            rows[field] = (value, sorted(sources), "valid", "historical-only" if limited else "official")
    return rows


def verify_prefix(desk, past, references):
    """Re-evaluate once per title hit; other messages must leave all subjects alone."""
    for p, g in desk.net.items():
        wanted = {(obj, field): record for (project, obj), history in past.items()
                  if project == p for field, record in direct(history).items()}
        actual = {key: (r["value"], r["sources"], r["status"], r["scope"])
                  for key, r in g.fields.items()}
        assert actual.keys() == wanted.keys(), (actual.keys() ^ wanted.keys())
        for k, v in wanted.items():
            assert actual[k] == v, (k, actual[k], v)
        visible = {(obj, source) for (project, obj), h in past.items()
                   if project == p for source, data in h}
        now = {r for r in references[p] if (r[0], r[2]) in visible}
        assert g.resolved == now, (g.resolved ^ now)
        assert g.waiting == references[p] - now
        assert not (g.resolved & g.waiting)


def verify_stream(docs):
    desk = Desk()
    values, trace, shifts, late = [], [], [], []
    index = {d["id"]: d["utc"] for d in docs}
    past, refs = defaultdict(list), {p: set() for p in PROJECT}
    cursor = 0
    for period, end in enumerate(DATES[1:], 1):
        while cursor < len(docs) and docs[cursor]["utc"] < end:
            d = docs[cursor]
            cursor += 1
            k = d["id"]
            waiting = {p: g.waiting.copy() for p, g in desk.net.items()}
            edits = desk.receive(d)
            if not edits:
                verify_prefix(desk, past, refs)
                continue
            for p, obj, patchset in edits:
                past[p, obj].append((k, facts(d, p, obj)[0]))
                numbered = set(re.findall(
                    r"(?:\bgcn(?: circular)?|\bcircular)\s*#?\s*([0-9]{4,6})\b", d["body"].lower()))
                refs[p].update((obj, k, old) for old in numbered if old != k)
                g = desk.net[p]
                resolved = sorted(waiting[p] & g.resolved)
                for ev, source, target in resolved:
                    assert obj == ev and target == k and index[source] < d["utc"]
                    late.append(dict(project=p, event=ev, source=source, cited_at=index[source],
                                     target=target, resolved_at=d["utc"]))
                trace.append(dict(prefix=cursor, project=p, event=obj, source=k, utc=d["utc"],
                                  anchors=desk.anchors[p, obj, k], edits=patchset,
                                  resolved_late=resolved, waiting=len(g.waiting), resolved=len(g.resolved)))
            verify_prefix(desk, past, refs)
        verify_prefix(desk, past, refs)
        rows = desk.shift(period)
        for p in PROJECT:
            shifts.append(dict(period=period, project=p, cutoff=end,
                               rows=sum(r["project"] == p for r in rows)))
        values.extend(rows)
    assert cursor == len(docs)
    old = read(E / "bench/state6.json")
    before = {(p, o, source, target) for p, o, k, target, source, tp in old["links"] if tp == "cites"}
    after = {(p, *ref) for p, g in desk.net.items() for ref in g.resolved}
    added = {(a["project"], a["event"], a["source"], a["target"]) for a in late}
    assert len(added) == 2 and after == before | added and not before & added, (late, after ^ before)
    return desk, values, trace, shifts, late, sorted(after)


def verify_gold(values, docs):
    # The two adjudications never enter the solver.
    gold = []
    for p in PROJECT:
        independent = table(E / "audit" / ("ref_" + p) / "gold.csv")
        assert independent == table(E / "audit" / "second" / (p + ".csv"))
        gold.extend(dict(project=p, **r) for r in independent)
    key = lambda x: (x["project"], x["period"], x["event"])
    candidates = {key(v): v for v in values}
    assert len(candidates) == len(values) == len(gold) == 57
    needed = {key(v) for v in table(E / "audit/second/coverage.csv") if v["missing_current"] != "-"}
    assert len(needed) == 18 and needed <= candidates.keys()
    for row in gold:
        assert candidates[key(row)] == row, (candidates.get(key(row)), row)
    errors = [r for r in table(E / "summary/units.csv") if r["method"] == "G" and r["verdict"] == "0"]
    assert len(errors) == 1
    er, = errors
    bad, = json.loads(er["answer"])
    ok = candidates[(er["p"], er["n"], er["event"])]
    answer = read(E / er["raw"])["answer"]
    source = next(d for d in docs if d["id"] == ok["external"])
    assert bad["external"] == "36349,36396" and ok["external"] == "36396"
    assert "20.5" in str(answer)
    original = next(l for l in source["body"].splitlines() if "|" in l and "OPD" in l)
    assert "20.8" in original
    return dict(fields=sum(len(r) - 3 for r in gold),
                filled=sum(v != "-" for r in gold for k, v in r.items() if k not in
                           ("project", "event", "period")), history_needed=len(needed),
                old_error=dict(original="20.8", response="20.5", external=bad["external"],
                               raw=er["raw"], expected_external=ok["external"]))


def verify_boundaries(desk, docs, trace):
    # These checks are historical diagnostics, not input to the adapter.
    g = desk.net["gw"]
    cutoff = next(i for i, t in enumerate(g.trace) if t["event"] == "36812")
    for key, v1, v2 in (("action", "KEEP", "LOW"), ("kind", "NSBH", "Terrestrial"),
                        ("area", "272", "272")):
        before = g.at(("S240422ed", key), cutoff)
        after = g.at(("S240422ed", key), cutoff + 1)
        assert before["value"] == v1 and after["value"] == v2
        if key == "area":
            assert before["scope"] == "official" and before["sources"] == ["36240"]
            assert after["scope"] == "historical-only"
    assert {t["source"] for t in trace for change in t["edits"]
            if t["utc"] >= DATES[0] and change["changes"] == ["sources"]} == {
                "36732", "36733", "36735", "36738"}
    # Missing numbers, wrong subjects and cross-project references stay unconfirmed.
    by_id = {doc["id"]: doc for doc in docs}
    unresolved = [(p, ev, k) for p, net in desk.net.items() for ev, _, k in net.waiting]
    assert len(unresolved) == 7 and sum(k not in by_id for p, ev, k in unresolved) == 2
    assert all((p, ev) not in topics(by_id[k]["title"]) for p, ev, k in unresolved if k in by_id)


def run():
    assert __debug__, "requires assertions"
    verify_sources()
    docs = read(E / "data/asof.json")
    desk, values, trace, shifts, late, links = verify_stream(docs)
    verify_boundaries(desk, docs, trace)
    stats = verify_gold(values, docs)
    tests = len(set((r["project"], r["event"]) for r in values))
    assert tests == 42
    assert len(shifts) == 12 and sum(s["rows"] > 0 for s in shifts) == 10
    assert len({t["source"] for t in trace if t["utc"] >= DATES[0]}) == 115
    # The map must be retained but carry explicit restricted scope after LOW.
    limited = desk.net["gw"].record(("S240422ed", "area"))
    assert limited["scope"] == "historical-only" and limited["sources"] == ["36240", "36812"]
    pending = {p: sorted(g.waiting) for p, g in desk.net.items()}
    details = dict(rows=values, shifts=shifts, trace=trace, resolved=links, waiting=pending)
    path = OUT / "e_details.json"
    save(path, details)
    return dict(archive=len(docs), selected_prefixes=len(trace), projects=list(PROJECT.values()),
                rows=len(values), objects=tests, shifts=shifts, **stats, late=late,
                citations=len(links), waiting=sum(len(v) for v in pending.values()),
                restricted=limited, detail_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def views(docs, mode):
    """Same six current full-state views and citations, without acceptance tables."""
    desk = Desk() if mode == "A" else None
    pos, out = 0, []
    history = defaultdict(list)
    refs = set()
    for end in DATES[1:]:
        while pos < len(docs) and docs[pos]["utc"] < end:
            doc = docs[pos]
            pos += 1
            if desk:
                desk.receive(doc)
            else:
                for project, obj in topics(doc["title"]):
                    values, pins = facts(doc, project, obj)
                    history[project, obj].append((doc["id"], values))
                    refs.update((project, obj, doc["id"], num)
                                for num in set(GCN.findall(doc["body"])) - {doc["id"]})
        if desk:
            fields = {(p, obj, field): (v["value"], v["sources"], v["status"], v["scope"])
                      for p, net in desk.net.items() for (obj, field), v in net.fields.items()}
            edges = {(p, *t) for p, net in desk.net.items() for t in net.resolved}
            waiting = {(p, *t) for p, net in desk.net.items() for t in net.waiting}
        else:
            fields = {(p, obj, field): v for (p, obj), h in history.items()
                      for field, v in direct(h).items()}
            ids = {(p, obj, k) for (p, obj), h in history.items() for k, _ in h}
            edges = {(p, obj, k, t) for p, obj, k, t in refs if (p, obj, t) in ids}
            waiting = refs - edges
        out.append((fields, edges, waiting))
    return out


def costs(repeats=16, record=False):
    """Timing is diagnostic only. No model use or repeated counting as new trials."""
    docs = read(E / "data/asof.json")
    arms = ["A", "full"]
    expected = views(docs, "full")
    assert expected == views(docs, "A")
    log = {mode: [] for mode in arms}
    for i in range(repeats):
        for mode in (arms if i % 2 == 0 else reversed(arms)):
            t0, w0 = process_time_ns(), perf_counter_ns()
            report = views(docs, mode)
            log[mode].append(((process_time_ns() - t0) / 1e6, (perf_counter_ns() - w0) / 1e6))
            assert report == expected
            del report
    summary = {mode: dict(repeats=repeats, cpu_ms=round(median(c for c, w in rows), 3),
                       wall_ms=round(median(w for c, w in rows), 3)) for mode, rows in log.items()}
    if record:
        save(OUT / "e_timing.json", dict(order="A-full then full-A, alternating",
             measurement=["process_cpu_ms", "wall_ms"], summary=summary, samples=log))
    return summary


if __name__ == "__main__":
    report = run()
    save(OUT / "e.json", report)
    print(json.dumps(report, ensure_ascii=False))
    print(costs())
