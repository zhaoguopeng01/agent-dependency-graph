"""Offline local CPU timings for released H/G paths. Emit one JSON object on stdout."""

import argparse
import gc
import json
from pathlib import Path
from statistics import median
import sys
from time import thread_time_ns

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from shared_s import ONE, TOTAL, fmt, fp, history, pin, read, sources, stage, table, tag, tokens
from state_s import Desk, bind, evidence_packet, resolver
from paged_s import cover


REPEATS = 8
NOTICE = "登记分页未完成，未列事项需查。\n"
PHASES = ("resolver", "evidence_packet", "bind", "serialize")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_released(through):
    require(through in (2, 4, 6), "expected a completed two-stage batch")
    for batch in range(1, through // 2 + 1):
        gate = ROOT / "judge" / f"B{batch}" / "comparison.json"
        require(gate.is_file(), f"B{batch} has not been unblinded")


def accepted_changes(t, report, packet):
    """A failed extraction discards the entire set, including earlier short pages."""
    calls = [v for v in report["model"] if v["role"] == "extract"]
    if not packet["opening"]:
        require(not packet["active"] and not packet["shown"], "unexpected hidden packet")
        require(not any(v["role"] == "write" for v in report["model"]), "missing opening")
        return {"changes": []}, 0
    pages = packet["pages"] if t > 2 else [None]
    require(len(calls) == len(pages) > 0, "accepted page count mismatch")
    require(calls == report["model"][:len(calls)], "extraction order mismatch")
    require(sum(v["input"] + v["output"] for v in calls) <= TOTAL, "extraction over total")
    require(all(v["structured"] <= ONE for v in calls), "extraction over per-call limit")
    rows = []
    for call, page in zip(calls, pages):
        path = stage(t) / "calls" / call["key"]
        usage = read(path / "usage.json")
        require(all(call[k] == value for k, value in usage.items()), "usage mismatch")
        # Do not choose among several raw attempts or touch a rejected response.
        files = list(path.glob("try*/answer.json"))
        require(len(files) == 1, f"ambiguous accepted receipt {call['key']}")
        answer = json.loads(read(files[0])["raw"]["choices"][0]["message"]["content"])
        if page is not None:
            require(fp(answer) == page["response"], "accepted page hash mismatch")
            require(len(answer["changes"]) == page["count"] and answer["more"] == page["more"],
                    "accepted page metadata mismatch")
        rows.extend(answer["changes"])
    return {"changes": rows}, len(calls)


def load_case(t, mode):
    require_released(2 * ((t + 1) // 2))
    folder = stage(t) / mode
    result = table(t, mode)
    require((result["stage"], result["arm"]) == (t, mode), "wrong receipt")
    for field, name in (("input", "start"), ("packet", "handoff"),
                        ("before", "pre_state"), ("state", "state")):
        require(result[field] == pin(folder / f"{name}.json"), f"receipt mismatch {name}")
    start = read(folder / "start.json")
    packet = read(folder / "handoff.json")
    prior = read(stage(t - 1) / mode / "state.json") if t > 1 else {}
    # history(n) reads only stages strictly earlier than n.
    past = history(t + 1, mode)
    delivered = past.pop(tag(t))
    require(bool(delivered) == (result["status"] == "submitted"), "delivery mismatch")
    require(start["prior_state"] == fp(prior) and packet["previous"] == fp(past),
            "prior state or workfile mismatch")
    args = (t, *sources(t), past, read(ROOT / "archive" / "brief.json")["task"])
    if t <= 2:
        desk = scope = Desk(*args)
    else:
        desk, scope, gap = cover(*args)
        require(gap == packet["gap"] == start["gap"] and scope.visible == start["scope"],
                "gap selection mismatch")
    require(desk.visible == packet["desk"] == start["desk"], "desk mismatch")
    response, pages = accepted_changes(t, result, packet)
    backing = packet["extraction"]
    return dict(mode=mode, desk=desk, scope=scope, prior=prior, response=response,
                access=backing["older"] | backing["current"], delivered=delivered,
                before=read(folder / "pre_state.json"), final=read(folder / "state.json"),
                packet=packet, status=result["status"], pages=pages,
                state_bytes=(folder / "state.json").stat().st_size,
                repeat_packet=bool(packet.get("incomplete") and packet["opening"]))


def measure(case):
    """Mirror each actual local path. Packet assembly runs even if never delivered."""
    z, scope, q = case["desk"], case["scope"], case["packet"]
    original_index = scope.index
    double = case["repeat_packet"]
    gc.collect()
    try:
        t0 = thread_time_ns()
        st, alerts, graph = resolver(z, case["mode"], case["prior"], case["response"],
                                     case["access"])
        t1 = thread_time_ns()
        active, shown = evidence_packet(scope, st, alerts, graph)
        if double:
            scope.index = NOTICE + original_index
            active, shown = evidence_packet(scope, st, alerts, graph)
        t2 = thread_time_ns()
        bind(graph, st, z, case["delivered"])
        t3 = thread_time_ns()
        frame = fmt(st)
        t4 = thread_time_ns()
    finally:
        scope.index = original_index

    before = {k: v for k, v in st.items() if k not in ("trace", "draft_namespace")}
    require(before == case["before"] and alerts == q["review"], "pre-handoff replay mismatch")
    require(st == case["final"] and json.loads(frame) == st, "committed replay mismatch")
    if q["opening"]:
        require((active, shown) == (q["active"], q["shown"]), "delivered packet mismatch")
        require(active in q["opening"] and tokens(active) == q["initial_tokens"], "opening mismatch")
    else:
        require(q["initial_tokens"] == 0, "failed extraction has a visible packet")
    return dict(resolver=t1-t0, evidence_packet=t2-t1, bind=t3-t2, serialize=t4-t3, total=t4-t0)


def summarize(case, trials):
    counts = dict.fromkeys(PHASES, len(trials))
    if case["repeat_packet"]:
        counts["evidence_packet"] *= 2
    return dict(status=case["status"], delivered=bool(case["delivered"]),
                opening=bool(case["packet"]["opening"]), accepted_pages=case["pages"],
                incomplete=bool(case["packet"].get("incomplete")),
                state_bytes=case["state_bytes"], measured_calls=counts,
                median_ms={k: median(x[k] for x in trials) / 1e6 for k in trials[0]},
                thread_cpu_ns=trials)


def benchmark(t):
    cases = {mode: load_case(t, mode) for mode in "GH"}
    trials = {mode: [] for mode in "GH"}
    for mode in "GH":
        measure(cases[mode])
    for i in range(REPEATS):
        for mode in ("HG" if i % 2 == 0 else "GH"):
            trials[mode].append(measure(cases[mode]))
    g, h = cases["G"], cases["H"]
    equal = dict(desk=g["desk"].visible == h["desk"].visible,
                 prior_table=g["prior"].get("table", {}) == h["prior"].get("table", {}),
                 accepted_changes=g["response"] == h["response"], access=g["access"] == h["access"],
                 delivery=(g["delivered"] == h["delivered"]
                           if g["delivered"] or h["delivered"] else None),
                 active=(g["packet"]["active"] == h["packet"]["active"]
                         if g["packet"]["active"] or h["packet"]["active"] else None))
    difference = {key: median(a[key] - b[key] for a, b in zip(trials["G"], trials["H"])) / 1e6
                  for key in trials["G"][0]}
    return dict(stage=t, equal=equal, paired_median_G_minus_H_ms=difference,
                arms={k: summarize(cases[k], trials[k]) for k in cases})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, choices=(2, 4, 6), required=True)
    args = parser.parse_args()
    require(__debug__, "run without -O so the original invariants remain active")
    require_released(args.through)
    result = dict(through=args.through, clock="thread_time_ns", warmups_per_arm=1,
                  measured_pairs=REPEATS, measured_order=["HG", "GH"] * (REPEATS // 2),
                  scope="Own H/G paths. Empty deliveries and failed extractions retain local work. "
                        "Partial accepted extractions build the packet twice. Bind includes graph "
                        "normalization. Serialize is canonical fmt(final state) once. Excludes model, "
                        "source loading, prompt preparation, disk IO, verification and forced GC. "
                        "Two absent deliveries or absent openings are not scored as equal content.",
                  stages=[benchmark(t) for t in range(1, args.through + 1)])
    print(fmt(result))


if __name__ == "__main__":
    main()
