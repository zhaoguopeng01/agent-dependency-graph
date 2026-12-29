"""Deterministic, offline component checks. All fixtures below are synthetic."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
if __package__:
    from .adapter import MageAdapter, THRESHOLD
else:
    sys.path.insert(0, str(HERE))
    from adapter import MageAdapter, THRESHOLD


def check(ok, detail):
    if not ok:
        raise AssertionError(detail)


def refuses(exc, fn, *args):
    try:
        fn(*args)
    except exc:
        return
    raise AssertionError(f"expected {exc.__name__} from {fn.__name__}")


def serial(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def stable_hash(data):
    return sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":"),
                             sort_keys=True).encode()).hexdigest()


def short_trace(_text):
    # Fixed counter receipt, never a byte/character estimate for a real tokenizer.
    return 40


class Receipts:
    def __init__(self, *inputs):
        self.inputs = list(inputs)
        self.actions = []

    def __call__(self, kind, payload):
        self.actions.append({"kind": kind, "payload": deepcopy(payload)})
        check(self.inputs, "unexpected auxiliary decision")
        expected, response = self.inputs.pop(0)
        check(kind == expected, f"expected {expected}, got {kind}")
        if isinstance(response, Exception):
            raise response
        return deepcopy(response)

    def complete(self, adapter):
        check(not self.inputs, "unused receipt")
        logged = adapter.audit()["calls"]
        check(len(logged) == len(self.actions), "decision log lost a call")
        for event, row in zip(self.actions, logged):
            check(stable_hash(event["payload"]) == row["payload_sha256"], "mismatched call")
            check(event["kind"] == row["kind"], "mismatched intent")
            check("private-work@" not in serial(event), "checkpoint in decision")


PASS = ("maintain", {"ok": True, "reason": "The supplied trace supports this step."})
FAIL = ("maintain", {"ok": False, "reason": "Check the original location again."})
GENERATE = ("compress", {"summary": "A local measurement was read."})


def restart(m, receipts, count=short_trace):
    previous = m.audit()
    before = len(receipts.actions)
    other = MageAdapter.load(json.loads(serial(m.dump())), receipts, count)
    check(other.audit() == previous and m.view() == other.view(), "recovery changed state")
    check(len(receipts.actions) == before, "recovery caused another request")
    return other


def same_observation():
    with TemporaryDirectory(prefix="mage-shelves-", dir=HERE) as folder:
        return _read_shelves(Path(folder))


def _read_shelves(folder):
    for name in ("甲室", "乙室"):
        (folder / (name + ".tsv")).write_text(f"房间\t{name}\n库存\n12 件\n", encoding="utf-8")

    def read(arguments, checkpoint):
        content = (folder / arguments["file"]).read_text(encoding="utf-8").splitlines()
        observation = "\n".join(content[row - 1] for row in arguments["rows"])
        return m.observe("read", arguments, observation, checkpoint)

    cb = Receipts(PASS, FAIL, PASS, PASS, PASS)
    m = MageAdapter(cb, short_trace)
    m.advance(1, "Inspect the shelf records and retain their locations.")
    original = {"file": "甲室.tsv", "rows": [3]}
    read(original, "private-work@0")
    original["rows"].append(4)
    check(m.history("e1")["arguments"]["rows"] == [3], "mutation changed evidence")
    m.compress("12 件")
    read({"file": "乙室.tsv", "rows": [3]}, "private-work@1")
    failed = m.compress("12 件")
    check(failed["status"] == "revise" and failed["restore"] == "private-work@1",
          "diagnostic did not return the pre-action checkpoint")
    m = restart(m, cb)
    check(m.pending_restore == "private-work@1", "lost restoration after interruption")
    refuses(ValueError, m.confirm_restore, "unrelated")
    refuses(ValueError, m.advance, 2, "Another stage")
    check(m.view()["boundaries"] == ["s1"] and m.view()["recent"] == [], "bad prefix")
    check(m.view()["hints"]["diagnostics"][0]["branch"] == "b1", "lost diagnosis")
    check(m.view()["hints"]["raw_children"][0]["arguments"]["file"] == "乙室.tsv",
          "missing bottom child")
    check("summary" not in m.branch("b1")["segments"][0], "failed text became public")
    m.confirm_restore(failed["restore"])
    read({"rows": [3], "file": "乙室.tsv"}, "private-work@1b")
    m.compress("乙室记录为 12 件")
    audit = m.audit()
    check(audit["events"]["e2"]["node"] == audit["events"]["e3"]["node"],
          "identical sibling content failed to merge")
    check(audit["segments"]["s2"]["node"] == audit["segments"]["s3"]["node"],
          "identical ordered coverage failed to merge")
    check(audit["segments"]["s2"]["status"] == "rejected"
          and audit["segments"]["s3"]["status"] == "accepted", "lost version history")
    checkpoint = m.revise("s3", "Compare a second location from the same point.")
    check(checkpoint == "private-work@1b", "stale checkpoint reused")
    read({"file": "甲室.tsv", "rows": [3]}, checkpoint)
    m.compress("12 件")
    audit = m.audit()
    check(audit["events"]["e2"]["node"] != audit["events"]["e4"]["node"],
          "same observation merged different files at the same parent")
    check(audit["segments"]["s2"]["node"] != audit["segments"]["s4"]["node"],
          "same text merged different coverage at the same parent")
    read({"file": "乙室.tsv", "rows": [3]}, "private-work@2")
    text = "甲、乙各 12 件"
    note = folder / "note.txt"
    note.write_text(text, encoding="utf-8")
    check(note.read_text(encoding="utf-8") == text, "write not visible")
    m.observe("write", {"file": "note.txt", "text": text}, "saved", "private-work@3")
    check(m.history("e2")["observation"] == m.history("e4")["observation"] == "12 件",
          "same-value fixture did not read the intended lines")
    m.compress("甲、乙记录各 12 件")
    check(m.view()["path"][-1]["coverage"] == ["e5", "e6"], "ordered coverage lost")
    check([e["event"] for e in cb.actions[-1]["payload"]["trajectory"]] == ["e5", "e6"],
          "maintenance received different coverage")
    check(all(set(row["payload"]) == {"prompt", "output", "task", "stage", "trajectory",
                                     "summary"} for row in cb.actions), "unexpected context")
    history = m.branch("b2")
    history["segments"][0]["trajectory"][0]["arguments"].clear()
    check(m.history("e3")["arguments"]["file"] == "乙室.tsv", "branch replay altered evidence")
    check("private-work@" not in serial([m.view(), m.branch("b1")]), "host detail in view")
    cb.complete(m)
    return {"retained_prefix": "s1", "same_observation": "12 件",
            "siblings": ["e2", "e4"], "reused_occurrences": ["e2", "e3"],
            "same_text_different_coverage": ["s2", "s4"],
            "ordered_coverage": ["e5", "e6"], "checks": len(cb.actions),
            "restored_occurrence": checkpoint}, {"audit": m.audit(), "requests": cb.actions}


def failed_redo():
    cb = Receipts(FAIL, FAIL, PASS)
    m = MageAdapter(cb, short_trace)
    m.advance(1, "Check the readings.")
    m.observe("read", {"file": "a.txt"}, "7", "private-work@blank")
    m.compress("rejected-first")
    m = restart(m, cb)
    m.observe("read", {"file": "a.txt"}, "7", "private-work@blank")
    again = m.compress("rejected-second")
    check(again["status"] == "rejected" and again["restore"] is None, "unbounded retry")
    m = restart(m, cb)
    check("rejected-first" not in serial(m.view()) and "rejected-second" not in serial(m.view()),
          "failed candidate appeared in the current view")
    check(m.view()["path"][0]["trajectory"][0]["observation"] == "7", "missing original")
    m.observe("read", {"file": "b.txt"}, "8", "private-work@other")
    check(m.compress("8")["status"] == "accepted", "next segment skipped maintenance")
    cb.complete(m)
    return {"statuses": [s["status"] for s in m.audit()["segments"].values()],
            "automatic_revisions": len(m.audit()["branches"]), "checks": len(cb.actions)}


def late_evidence():
    """Minimal separate local host. The shared experiment host is tested separately."""
    cb = Receipts(PASS, ("review", {"target": "s1", "reason": "Review the room assignment."}),
                  PASS, ("finish", {"target": None, "reason": "No additional issue identified."}))
    with TemporaryDirectory(prefix="mage-check-", dir=HERE) as parent:
        home = Path(parent)
        work, inbox = home / "draft.txt", home / "first.txt"
        notice, log = home / "notice.txt", home / "meter.jsonl"
        seq = []

        def meter(name):
            seq.append(name)
            with log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"number": len(seq), "operation": name}) + "\n")

        def decide(kind, payload):
            meter(kind)
            return cb(kind, payload)

        def save():
            meter("save")
            key = f"private-work@{len(seq)}"
            (home / key).write_bytes(work.read_bytes())
            return key

        def first_submission():
            meter("submit")
            with inbox.open("xb") as stream:
                stream.write(work.read_bytes())

        m = MageAdapter(decide, short_trace)
        work.write_text("Empty schedule.", encoding="utf-8")
        m.advance(1, "Draft a schedule from the published room note.")
        room = home / "room.txt"
        room.write_text("Room A for practice.", encoding="utf-8")
        original = save()
        meter("read")
        m.observe("read", {"file": "room.txt"}, room.read_text(encoding="utf-8"), original)
        before = save()
        work.write_text("Room A for practice.", encoding="utf-8")
        meter("write")
        m.observe("write", {"file": "draft.txt", "text": work.read_text()}, "saved", before)
        m.compress("The first draft lists Room A for practice.")
        first_submission()
        archived = inbox.read_bytes()
        m.advance(2, "Read the new notice and review the draft.")
        notice.write_text("Room A is now reserved for storage.", encoding="utf-8")
        latest = notice.read_bytes()
        stage2 = save()
        meter("read")
        event = m.observe("read", {"file": "notice.txt"}, notice.read_text(), stage2)["event"]
        check("storage" not in serial(cb.actions[0]), "new evidence injected into prior check")
        diagnosis = m.review(event)
        check(diagnosis["target"] == "s1" and diagnosis["restore"] == original, "wrong boundary")
        check(cb.actions[-1]["payload"]["segments"][0]["coverage"] == ["e1", "e2"],
              "new evidence checked against unrelated work")
        journal = log.read_bytes()
        saved = home / "memory.json"
        saved.write_text(serial(m.dump()), encoding="utf-8")
        m = MageAdapter.load(json.loads(saved.read_text()), decide, short_trace)
        check(m.pending_restore == original, "restart lost pending restore")
        meter("restore")
        work.write_bytes((home / m.pending_restore).read_bytes())
        m.confirm_restore(original)
        check(work.read_text() == "Empty schedule.", "working copy not restored")
        check(m.view()["stage"] == 2 and m.view()["task"].startswith("Read the new"),
              "current task reverted")
        historical = m.view()["historical_review_evidence"]
        check(not m.view()["review_evidence"] and historical == [
            dict(m.history(event), on_active_path=False, historical=True, fresh_read_required=True)],
            "withdrawn evidence lost or surfaced as current")
        refuses(ValueError, m.review, event)
        check(notice.read_bytes() == latest, "actual release unavailable after rollback")
        check(m.branch("b1")["recent"][0]["event"] == event, "late event missing from archive")
        check(m.branch("b1")["segments"][0]["coverage"] == ["e1", "e2"], "lost old branch")
        restored = save()
        work.write_text("Room A for storage.", encoding="utf-8")
        meter("write")
        m.observe("write", {"file": "draft.txt", "text": work.read_text()}, "saved", restored)
        m.compress("Updated the draft to reserve Room A for storage.")
        check(m.finish()["status"] == "unchanged", "internal finish changed state")
        refuses(FileExistsError, first_submission)
        check(inbox.read_bytes() == archived and notice.read_bytes() == latest, "external rollback")
        check(log.read_bytes().startswith(journal) and len(log.read_bytes()) > len(journal),
              "external journal reverted")
        check([json.loads(row)["number"] for row in log.read_text().splitlines()]
              == list(range(1, len(seq) + 1)), "lost or duplicated metered event")
        check("private-work@" not in serial(m.view()), "host detail exposed")
        cb.complete(m)
        return {"stage": m.view()["stage"], "restored": original, "notice": notice.read_text(),
                "first_delivery": inbox.read_text(), "current_work": work.read_text(),
                "journal_entries_before_restore": len(journal.splitlines()),
                "journal_entries_after_continuation": len(seq), "decisions": len(cb.actions),
                "meter": "event count only, no monetary estimate"}, {
                    "audit": m.audit(), "requests": cb.actions, "journal": seq}


def thresholds():
    results = {}
    for count in (8191, 8192, 8193):
        auto = count >= THRESHOLD
        cb = Receipts(*([GENERATE, PASS] if auto else []))
        counted = []

        def counter(text):
            counted.append(json.loads(text))
            return count if len(counted) == 2 else 1

        m = MageAdapter(cb, counter)
        m.advance(2, "Read the local measurements.")
        m.observe("read", {"p": "a"}, "甲" * 3500, "private-work@a")
        check(len(serial(m.view()["recent"]).encode()) > THRESHOLD and not cb.actions,
              "byte threshold used in place of supplied tokens")
        out = m.observe("read", {"p": "b"}, "β", "private-work@b")
        check(out["status"] == ("accepted" if auto else "recorded"), "wrong threshold")
        check(counted[-1] == [m.history("e1"), m.history("e2")], "tokenized other content")
        if auto:
            check(counted[-1] == cb.actions[0]["payload"]["trajectory"]
                  == cb.actions[1]["payload"]["trajectory"], "coverage changed at threshold")
            check(m.view()["path"][0]["coverage"] == ["e1", "e2"] and not m.view()["recent"],
                  "threshold discarded or duplicated events")
        cb.complete(m)
        results[str(count)] = [r["kind"] for r in cb.actions]
    return results


def interruptions():
    cb = Receipts(GENERATE, ("maintain", TimeoutError("offline interruption")),
                  ("maintain", {"ok": "yes", "reason": "malformed"}), PASS)
    m = MageAdapter(cb, lambda _: THRESHOLD)
    m.advance(1, "Inspect.")
    refuses(TimeoutError, m.observe, "read", {"file": "a"}, "7", "private-work@0")
    check(m.view()["interrupted"] and not m.view()["path"], "interrupted candidate trusted")
    m = restart(m, cb)
    refuses(ValueError, m.observe, "read", {}, "", "wrong")
    refuses(ValueError, m.resume)
    m = restart(m, cb)
    check(m.resume()["status"] == "accepted" and len(m.audit()["events"]) == 1,
          "recovery replayed the tool or skipped verification")
    cb.complete(m)
    cb2 = Receipts(("compress", {"summary": ""}), GENERATE, PASS)
    n = MageAdapter(cb2, lambda _: THRESHOLD)
    n.advance(1, "Inspect.")
    refuses(ValueError, n.observe, "read", {}, "X", "v1")
    n = restart(n, cb2)
    check(n.resume()["status"] == "accepted", "generation recovery failed")
    cb2.complete(n)
    return {"maintenance": [r["status"] for r in m.audit()["calls"]],
            "generation": [r["status"] for r in n.audit()["calls"]],
            "tool_occurrences_per_run": 1}


def limits_and_replay():
    cb = Receipts(*([PASS] * 12))
    m = MageAdapter(cb, short_trace)
    m.advance(1, "Check.")
    refuses(ValueError, m.advance, 1, "out of order")
    refuses(ValueError, m.compress, "empty coverage")
    refuses(ValueError, m.observe, "Think", {}, "", "v1")
    refuses(ValueError, m.observe, "read", {"value": float("nan")}, "", "v1")
    for stage in range(1, 5):
        if stage > 1:
            m.advance(stage, "Check again.")
        for i in range(3):
            m.observe("read", {"file": "note"}, str(i), "v1")
            result = m.compress("Reading recorded.")
            previous = m.audit()
            refuses(ValueError, m.revise, "s404", "unknown")
            check(m.audit() == previous, "invalid boundary moved pointer")
            m.revise(result["target"], "Try another reading.")
            m.confirm_restore("v1")
            m = restart(m, cb)
        m.observe("read", {}, "X", "v1")
        previous = m.audit()
        refuses(ValueError, m.revise, "recent", "fourth")
        check(previous == m.audit() and m.view()["proactive_remaining"] == 0, "limit bypass")
    check(m.view()["branches"] == [f"b{i}" for i in range(1, 13)], "branch order changed")
    check(all(s["status"] == "raw" and s["trajectory"] for s in m.view()["path"]),
          "window transition synthesized a summary")
    cb.complete(m)
    n = m.dump()
    n["state"]["events"]["e1"]["snapshot"] = "forged"
    refuses(ValueError, MageAdapter.load, n, cb, short_trace)
    n = m.dump()
    n["state"]["segments"]["s1"]["summary"] = "unverified replacement"
    n["sha256"] = stable_hash(n["state"])
    refuses(ValueError, MageAdapter.load, n, cb, short_trace)
    return {"windows": 4, "accepted_proactive_revisions": 12, "blocked_fourth_revisions": 4,
            "raw_tails_retained": 3, "damaged_envelopes_rejected": 2}


def other_diagnostics():
    cb = Receipts(PASS, ("review", {"target": "s999", "reason": "invalid"}),
                  ("review", {"target": None, "reason": "No conflict."}),
                  ("finish", {"target": "recent", "reason": "Check the second reading."}),
                  ("finish", {"target": "recent", "reason": "Check the second reading."}))
    m = MageAdapter(cb, short_trace)
    m.advance(1, "Inspect.")
    m.observe("read", {}, "13", "v1")
    check(m.review("e1")["status"] == "skipped", "invented past evidence")
    m.compress("13")
    m.advance(2, "Inspect again.")
    m.observe("read", {}, "13", "v2")
    refuses(ValueError, m.review, "e1")
    refuses(ValueError, m.review, "e999")
    state = m.view()
    refuses(ValueError, m.review, "e2")
    check(m.view() == state, "invalid diagnostic moved state")
    check(m.review("e2")["status"] == "unchanged", "negative review discarded work")
    outcome = m.finish()
    check(outcome["status"] == "revise" and outcome["restore"] == "v2", "finish rollback")
    m.observe("read", {}, "13", "v2")
    check(m.finish()["status"] == "rejected" and m.pending_restore is None, "finish loop")
    check(m.view()["proactive_remaining"] == 3, "diagnostic spent an active revision")
    cb.complete(m)
    return {"wrong_target": "blocked", "negative_review": "unchanged",
            "draft_checks": ["revise", "rejected"], "proactive_remaining": 3}


def retired_evidence():
    """One withdrawn work-file observation must not repeatedly reopen earlier segments."""
    first = ("review", {"target": "s5", "reason": "Review the draft."})
    neutral = ("review", {"target": None, "reason": "No conflict in the new observation."})
    cb = Receipts(*([PASS] * 5), first, PASS, neutral)
    m = MageAdapter(cb, short_trace)
    m.advance(1, "Check the working draft.")
    for step in range(5):
        m.observe("read", {"file": "notes", "row": step + 1}, "read", f"work@{step}")
        m.compress("Reading recorded.")
    old = m.observe("read", {"file": "work/draft"}, "temporary text", "work@5")["event"]
    answer = m.review(old)
    check(answer["restore"] == "work@4", "wrong affected branch")
    m.confirm_restore(answer["restore"])
    m = restart(m, cb)
    before = m.audit()
    for _ in range(4):
        refuses(ValueError, m.review, old)
    check(m.audit() == before, "stale review moved state or consumed a callback")
    view = m.view()
    check(not view["review_evidence"] and view["historical_review_evidence"] == [
        dict(m.history(old), on_active_path=False, historical=True, fresh_read_required=True)
    ], "historical and current observations mixed")
    check(m.branch("b1")["recent"] == [m.history(old)], "past evidence no longer traceable")
    fresh = m.observe("read", {"file": "work/draft"}, "restored text", "work@4")["event"]
    m.compress("The restored version was read.")
    check(m.review(fresh)["status"] == "unchanged", "fresh active evidence blocked")
    check(m.view()["review_evidence"] == [m.history(fresh)], "active evidence not visible")
    check(cb.actions[-1]["payload"]["evidence"] == m.history(fresh)
          and "temporary text" not in serial(cb.actions[-1]["payload"]),
          "a withdrawn draft entered reevaluation")
    m.advance(2, "Inspect the next release.")
    refuses(ValueError, m.review, fresh)
    check(not m.view()["review_evidence"] and len(m.view()["historical_review_evidence"]) == 2,
          "previous-window evidence treated as a new observation")
    cb.complete(m)
    return {"withdrawn_event": old, "accepted_first_review": 1, "blocked_reuses": 4,
            "additional_decisions_on_reuse": 0, "historical_only": True,
            "restored_read_event": fresh, "fresh_review": "unchanged"}


def differential_paths():
    """Use an independent flat list of event IDs and pre-action checkpoints as oracle."""
    cb = Receipts()
    m = MageAdapter(cb, short_trace)
    live, tail, original, versions = [], [], {}, {}
    segments = events = restores = reloads = reviews = active_rewinds = automatic = 0
    for stage in range(1, 9):
        if tail:
            segments += 1
            live.append((f"s{segments}", list(tail), "raw"))
            tail.clear()
        m.advance(stage, f"Inspect local readings in window {stage}.")
        check(m.window(1)["task"].endswith("window 1."), "earlier task lost")
        refuses(ValueError, m.window, stage + 1)
        limit = 3
        failed = set()
        for tick in range(24):
            # A fixed byte stream varies locations, same-valued observations and
            # choices of old revision points independently of the implementation.
            stream = sha256(f"neutral-20261222/{stage}/{tick}".encode()).digest()
            events += 1
            eid = f"e{events}"
            versions[eid] = f"private-work@{events}"
            fields = {"shelf": stream[0] % 3, "row": stream[1] % 2}
            value = str(stream[2] % 2)
            record = m.observe("read", fields, value, versions[eid])
            original[eid] = dict(event=eid, stage=stage, action="read",
                                 arguments=fields, observation=value)
            check(record["event"] == eid, "event numbering skipped")
            tail.append(eid)
            restore_at = None
            outcome = None
            if live and stream[3] % 11 == 0:
                index = stream[4] % len(live)
                cb.inputs.append(("review", {"target": live[index][0],
                                              "reason": "Recheck the earlier reading."}))
                outcome = m.review(eid)["restore"]
                restore_at = index
                reviews += 1
            elif limit and stream[3] % 7 == 0:
                index = stream[4] % (len(live) + 1)
                key = "recent" if index == len(live) else live[index][0]
                outcome = m.revise(key, "Explore a different reading.")
                restore_at = index
                limit -= 1
                active_rewinds += 1
            elif stream[5] % 3:
                passed = stream[6] % 4 != 0
                cb.inputs.append(PASS if passed else FAIL)
                status = "accepted" if passed else "rejected"
                segments += 1
                result = m.compress(f"Reading {value}.")
                check(result["target"] == f"s{segments}", "unexpected branch identity")
                prefix = live[-1][0] if live else None
                if not passed and prefix not in failed:
                    failed.add(prefix)
                    restore_at = len(live)
                    outcome = result["restore"]
                    automatic += 1
                else:
                    check(result["status"] == status, "maintenance mismatch")
                    live.append((f"s{segments}", list(tail), status))
                    tail.clear()
            if restore_at is not None:
                start = tail[0] if restore_at == len(live) else live[restore_at][1][0]
                check(outcome == versions[start], "restored wrong pre-action version")
                if restores % 7 == 0:
                    m = restart(m, cb)
                    reloads += 1
                m.confirm_restore(outcome)
                restores += 1
                del live[restore_at:]
                tail.clear()
            view = m.view()
            actual = [(s["id"], s["coverage"], s["status"]) for s in view["path"]]
            check(actual == live and view["recent"] == [original[x] for x in tail],
                  "flat prefix and live tree diverged")
            check(view["proactive_remaining"] == limit, "wrong per-window allowance")
    m = restart(m, cb)
    for eid, row in original.items():
        check(m.history(eid) == row, "historical action changed")
    cb.complete(m)
    return dict(windows=8, events=events, segments=segments, restores=restores,
                review_revisions=reviews, proactive_revisions=active_rewinds,
                maintenance_revisions=automatic, reloads=reloads + 1,
                event_history_matches=True, active_path_matches=True)


def verify():
    i3, trace3 = same_observation()
    i4, trace4 = late_evidence()
    trace = {"I3": trace3, "I4": trace4}
    result = {"scope": "offline synthetic receipts and local host only",
              "I3": i3, "I4_local": i4, "failed_redo": failed_redo(),
              "threshold_token_receipts": thresholds(), "recovery": interruptions(),
              "revision_limits": limits_and_replay(), "diagnostics": other_diagnostics(),
              "flat_reference": differential_paths(), "withdrawn_evidence": retired_evidence(),
              "trace_sha256": sha256(serial(trace).encode()).hexdigest(),
              "passed": True}
    return result, trace


def run():
    return verify()[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare with archived results")
    parser.add_argument("--write", action="store_true", help="save archived results")
    args = parser.parse_args()
    check(not (args.check and args.write), "select one output mode")
    summary, evidence = verify()
    for name, value in [("verification.json", summary), ("trace.json", evidence)]:
        path = HERE / name
        if args.check:
            check(path.read_bytes() == serial(value).encode(), f"archive mismatch in {name}")
        elif args.write:
            path.write_text(serial(value), encoding="utf-8")
    if args.check:
        earlier = HERE / "history" / "v4_1"
        for name, expected in [
                ("verification.json", "7faa73b46cb178cb77c0e0a9bc785d3fdf884131ce4bcd4743d1834908c3af50"),
                ("trace.json", "626c84b7c887b84a9ab84b012afaff5e19bd9c1f68306997ce8b3a058c2e0dfb")]:
            check(sha256((earlier / name).read_bytes()).hexdigest() == expected,
                  "original fixture archive changed")
        baseline = json.loads((earlier / "trace.json").read_bytes())
        check(baseline["I3"] == evidence["I3"], "unexpected change in the initial I3 transcript")
        for key in ["I3", "I4"]:
            for left, right in zip(baseline[key]["audit"]["calls"],
                                   evidence[key]["audit"]["calls"], strict=True):
                check(left["kind"] == right["kind"] and left["response"] == right["response"],
                      "fixed decision receipt changed")
    print(serial(summary), end="")
