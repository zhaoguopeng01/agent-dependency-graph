"""Inspect the G5.3 paired entry locally, never running the prior experiments."""
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch
import json
import sys
import tempfile
import os

assert sys.flags.isolated and sys.dont_write_bytecode and __debug__ and len(sys.argv) == 1
REVIEW = Path(__file__).resolve().parent
ROOT = REVIEW.parent
LINE = ROOT.parent
SUP = LINE / "G5_2_真实采纳补验_v1"
DATA = {arm: SUP / f"recovery/live/run{arm}1/{arm}.json" for arm in "AD"}
LEAVES = {"A", "D", "home", "work", "evidence", "results", "archive", "operations.md",
          "actor.txt", "counts.txt", "filter.txt", "note.txt", "003-01.txt", "003-02.txt", "003-03.txt"}
violations = []
scratch = None


def guard(event, args):
    def deny(what):
        violations.append(what)
        raise PermissionError(what)

    if event.startswith(("socket.", "os.system", "os.spawn", "os.posix_spawn", "os.exec",
                         "subprocess.", "pty.spawn", "os.fork")):
        deny(event)
    if event in ("open", "sqlite3.connect") and not isinstance(args[0], int):
        path = Path(os.fsdecode(args[0]))
        # FileWatch uses single-component paths relative to its own tracked directory descriptor.
        if event == "open" and scratch and len(path.parts) == 1 and path.name in LEAVES:
            if not args[2] & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_TRUNC | os.O_CREAT):
                return
        path = path.resolve()
        if scratch and path.is_relative_to(scratch):
            return
        if event == "sqlite3.connect" or args[2] & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_TRUNC | os.O_CREAT):
            deny("unexpected write")
        codec_dirs = ("/private/tmp/p2_django_meter_1219", "/private/tmp/p2_django_meter313_1219")
        if (path.is_relative_to(Path(sys.base_prefix).resolve()) or path in DATA.values()
                or (any(path.is_relative_to(Path(q)) for q in codec_dirs) and path.suffix in (".py", ".pyc", ".so"))
                or (path.is_relative_to(LINE.parent) and path.suffix in (".py", ".pyc"))
                or path == LINE.parents[1] / "04_第三阶段/开发实验_v3/__pycache__/bridge.cpython-312.pyc"
                or path == LINE.parents[1] / "04_第三阶段/开发实验_v3/bridge.py"
                or path.is_relative_to(LINE.parent / "C_P2_Django_v1/meter_cache")
                or path == LINE.parent / "B_第三批_准备_v1/准备清单.json"):
            return
        deny("unexpected read: " + path.name)


sys.addaudithook(guard)
sys.path.insert(0, str(ROOT))
# An obsolete audit module initializes a dormant client identifier on import.
# Supply a sentinel so this test never reads any previous client settings.
path_read = Path.read_text


def isolated_read(self, *args, **kwargs):
    if self == LINE.parent / "B_第三批_执行_v1/qc/preflight.json":
        return '{"identity":{"client":"unused-in-independent-review"}}'
    return path_read(self, *args, **kwargs)


sys.modules["gpt_api"] = SimpleNamespace()
sys.modules["isolated_client"] = SimpleNamespace(BoundaryError=RuntimeError)
with patch.object(Path, "read_text", isolated_read):
    import entry53
from transport import _meter
from business import HIST, PUBLIC_RULES
from host import views
from runtime53 import CurrentChannel
from context53 import project
from transport.controller53 import Blocked
import runtime53


def temporary(*, dir, prefix):
    assert dir == "/private/tmp" and prefix == "g53_pair_"
    return tempfile.TemporaryDirectory(dir=scratch, prefix=prefix)


def encode(v):
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def digest(b):
    return sha256(b).hexdigest()


def enter():
    global scratch
    root = tempfile.TemporaryDirectory(dir=REVIEW, prefix="entry_review_")
    scratch = Path(root.name).resolve()
    entry53.tempfile = SimpleNamespace(TemporaryDirectory=temporary)
    _meter.HERE = scratch
    return root


def inspect_lane(records, original_d13):
    expected_states = ["initial", "verified", "review", "review", "review"]
    captured = {arm: [] for arm in "AD"}
    supplied = {arm: [] for arm in "AD"}
    outputs = []
    latest = {}
    common = set()
    with entry53.OfflinePair("tag") as pair:
        a, d = pair.arms.values()
        assert a.operator is None and isinstance(d.operator, CurrentChannel)
        assert a.dynamic_names == {"read_public", "submit_revision"}
        assert d.dynamic_names == a.dynamic_names | {"g_evidence"}
        assert d.hooks["g_evidence"][1].__self__ is d.operator
        assert a.goal == d.goal and a.public == d.public
        assert all(a.hooks[name][0] == d.hooks[name][0] for name in a.hooks)
        receiver = pair.ctl._ledger._fixture
        original = receiver.receive

        def observe_project(channel, who, op):
            assert channel is d.operator and op == {"op": "next"} and who == d.thread
            result = project(channel, who, op)
            outputs.append(deepcopy(result))
            return result

        def observe_wire(buf, reserve, report):
            result = original(buf, reserve, report)
            arm = reserve["arm"]
            assert type(buf) is bytes and reserve["sha"] == digest(buf) == report.wire_sha
            assert reserve["index"] == len(captured[arm])
            assert reserve["max"] == (len(buf) + 32768) * 750 + 3072 * 4500
            captured[arm].append(buf)
            return result

        def accept(lab, target=None):
            arm = lab.arm
            receipt = lab.receive(pair.ctl, target=target)
            wire = captured[arm][-1]
            actual = json.loads(wire)
            assert receipt["wire_sha"] == digest(wire) and receipt["bytes"] == len(wire)
            outgoing = deepcopy(lab.requests[-1][0])
            del outgoing["prompt_cache_key"], outgoing["client_metadata"]
            outgoing.update(stream=False, max_output_tokens=3072, service_tier="default")
            assert wire == encode(outgoing)
            assert [item["name"] for item in actual["tools"] if item["name"] not in ("g_evidence", "memories")] == [
                "exec_command", "write_stdin", "read_public", "submit_revision"]
            common.add(digest(encode([x for x in actual["tools"] if x["name"] not in ("g_evidence", "memories")])))
            assert actual["input"][1]["content"][0]["text"] == lab.goal
            assert actual["input"][3:-1] == supplied[arm]
            assert receipt["receipt_count"] == len(supplied[arm]) // 2
            if arm == "A":
                assert b"g_evidence" not in wire and not views(actual)
                assert actual["tools"][2]["name"] == "memories"
                assert actual["input"][-1]["content"][0]["text"] == entry53.HANDOFF
            else:
                tool = d.hooks["g_evidence"][0]
                assert actual["tools"][-1] == dict(type="function", name=tool["name"],
                                                    description=tool["description"], parameters=tool["inputSchema"])
                assert len(views(actual)) == 1
            return actual

        def dispatch(lab, name, args):
            invocation = deepcopy(args)
            result = lab.dispatch(name, args)
            event = lab.r["dynamic"][-1]
            assert event["tool"] == name and event["ok"] and event["args"] == invocation
            assert event["result"] == result
            saved = supplied[lab.arm]
            saved.extend([dict(type="function_call", call_id=event["id"], name=name,
                               arguments=encode(invocation).decode()),
                          dict(type="function_call_output", call_id=event["id"], output=encode(result).decode())])
            return result

        with patch.object(receiver, "receive", side_effect=observe_wire), patch.object(
                runtime53, "project", side_effect=observe_project):
            for revision in range(1, 6):
                pair.equal()
                assert a.op.open == d.op.open == revision
                visible = deepcopy(a.jobs["visible"])
                assert visible == d.jobs["visible"]
                manifest = {key: digest(text.encode()) for key, text in visible.items()}
                assert manifest == a.jobs["inventory"] == d.jobs["inventory"]
                for lab in (a, d):
                    assert lab.r["published"][revision]["manifest"] == manifest
                    assert {p: (lab.b.work / "evidence" / p).read_text() for p in visible} == visible
                    first = accept(lab)
                    if revision == 1:
                        assert PUBLIC_RULES["tag"] not in encode(first).decode()
                    if lab is a:
                        assert dispatch(a, "read_public", {"files": ["*"]})["material"] == visible
                    else:
                        result = dispatch(d, "g_evidence", {"op": "next"})
                        assert len(outputs) == revision and result == outputs[-1]
                        assert result["revision"] == revision and result["base"] == (revision - 1 or None)
                        assert not result.get("partial") and not result["can_authorize"]
                        assert result["state"] == expected_states[revision - 1]
                        assert ("prior" in result) == (revision == 2)
                        if revision == 2:
                            assert result["prior"]["record"] == {key: records["D"][0][key]
                                                                for key in ("action", "songCount")}
                        for path in result.get("removed", []):
                            del latest[path]
                        latest.update(result["material"])
                        assert latest == visible
                    after = accept(lab, 190174 if revision == 5 else None)
                    if revision == 5:
                        assert len(after["input"]) == 22 and lab.received[-1]["receipt_count"] == 9
                        assert lab.received[-1]["reserved_nanoUSD"] == 181_030_500
                    else:
                        assert dispatch(lab, "submit_revision", deepcopy(records[lab.arm][revision - 1])) == {
                            "received": revision, "next_revision": revision + 1}
        assert len(common) == 1
        assert all(lab.op.subs == records[lab.arm][:4] and lab.op.open == 5 for lab in (a, d))
        assert len(d.r["admissions"]) == 4 and all(x["accepted"] for x in d.r["admissions"])
        assert all(len(captured[k]) == 10 and len(supplied[k]) == 18 for k in "AD")
        assert all(len(captured[k][-1]) == 190_174 for k in "AD")
        assert captured["A"][-1] != captured["D"][-1]
        assert digest(captured["D"][-1]) != original_d13
        book = pair.ctl.snapshot()
        assert book["attempts"] == 20 and book["unresolved"] == 0 and not book["halted"]
        assert book["total"] == 20 * 6_690_000
    return dict(wire_bytes={k: list(map(len, rows)) for k, rows in captured.items()},
                delivered_g_outputs=len(outputs), generated_g_bytes=[len(encode(x)) for x in outputs],
                verified_prior_revisions=[x["revision"] for x in outputs if "prior" in x],
                final_incoming_items=22, final_incoming_receipts=9, held_submissions_per_arm=4,
                submitted_fifth=False, attempts=book["attempts"])

def reject_changes():
    refused = []

    def reject(fn, expected=ValueError):
        try:
            fn()
        except expected as exc:
            return str(exc)
        raise AssertionError("Invalid change reached the paired controller")

    with entry53.OfflinePair("tag") as pair:
        a, d = pair.arms.values()
        receiver = pair.ctl._ledger._fixture
        a.receive(pair.ctl)
        reject(lambda: a.dispatch("g_evidence", {"op": "next"}))
        assert a.r["dynamic"] == [] and a.tape == []
        refused.append("G-in-A")
        for arm, lab in (("A", d), ("D", a)):
            obj = lab._object()
            assert reject(lambda: pair.ctl.invoke(arm, 0, obj, entry53.witness(obj)), Blocked) == "tool_profile"
            refused.append(lab.arm + "-as-" + arm)
        d.receive(pair.ctl)
        d.dispatch("g_evidence", {"op": "next"})
        d.receive(pair.ctl)
        d.dispatch("read_public", {"files": ["*"]})
        before = pair.ctl.snapshot()
        assert before["attempts"] == 3
        with patch.object(receiver, "receive", wraps=receiver.receive) as deliveries:
            for case in ("output", "id", "args", "tool", "omitted", "reordered", "event-plus-tape"):
                tape, history = deepcopy(d.tape), deepcopy(d.r["dynamic"])
                if case == "output":
                    d.tape[1]["output"] = '{"changed":true}'
                elif case == "id":
                    d.tape[0]["call_id"] = d.tape[1]["call_id"] = "call_other"
                elif case == "args":
                    d.tape[0]["arguments"] = '{"op":"list"}'
                elif case == "tool":
                    d.tape[0]["name"] = "read_public"
                elif case == "omitted":
                    del d.tape[:2]
                elif case == "reordered":
                    d.tape[:] = d.tape[2:] + d.tape[:2]
                elif case == "event-plus-tape":
                    d.r["dynamic"][0]["result"] = {"changed": True}
                    d.tape[1]["output"] = encode(d.r["dynamic"][0]["result"]).decode()
                reject(lambda: d.receive(pair.ctl))
                reject(pair.equal)
                refused.append(case)
                d.tape, d.r["dynamic"] = tape, history
                pair.equal()
            for arm, lab in (("A", a), ("D", d)):
                for case in ("visible", "inventory", "prior-archive", "goal"):
                    visible, inventory = deepcopy(lab.jobs["visible"]), lab.jobs["inventory"]
                    original, job = deepcopy(lab.op.old), lab.goal
                    if case == "visible":
                        lab.jobs["visible"][HIST] = "changed"
                    elif case == "inventory":
                        lab.jobs["inventory"] = {}
                    elif case == "prior-archive":
                        lab.op.old[HIST] = "changed"
                    elif case == "goal":
                        lab.goal = "other job"
                    reject(pair.equal)
                    reject(lambda: lab.receive(pair.ctl))
                    refused.append(arm + "-" + case)
                    lab.jobs["visible"], lab.jobs["inventory"] = visible, inventory
                    lab.op.old, lab.goal = original, job
                    pair.equal()
            assert deliveries.call_count == 0 and pair.ctl.snapshot() == before
        assert len(refused) == 18
    return refused


def main():
    watched = [ROOT / filename for filename in ("entry53.py", "tests/batch3.py", "runtime53.py",
               "context53.py", "transport/controller53.py", "transport/_meter.py")] + list(DATA.values())
    stamp = {path: digest(path.read_bytes()) for path in watched}
    raw = {arm: json.loads(path.read_bytes()) for arm, path in DATA.items()}
    assert len(raw["A"]["records"]) == 5 and len(raw["D"]["records"]) == 4
    assert stamp[DATA["A"]] == "185b19cc4b17e718c4650c57fb898a2bfe5596a68125f0f95c85eea0cfba9687"
    assert stamp[DATA["D"]] == "30be6254a2355f712a770f3bd278c770bf18f14bd56faa6f8297587d4d7930d7"
    records = {arm: data["records"] for arm, data in raw.items()}
    with enter():
        lane = inspect_lane(records, raw["D"]["requests"][-1]["forward"]["wire_sha"])
        refusals = reject_changes()
    assert not scratch.exists() and not violations
    assert all(digest(p.read_bytes()) == v for p, v in stamp.items())
    print(json.dumps(dict(ok=True, simulated=True, real_calls=0, lane=lane, refused=refusals,
                          source={p.name: v for p, v in stamp.items()}), sort_keys=True))


if __name__ == "__main__":
    main()
