"""Read sealed evidence, verify contracts, then synthesize new contents from lengths."""
import ast
from collections import Counter
import json
from pathlib import Path

from . import _legacy as old
from .controller53 import OfflineController, sample_request, witness

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "G5_2_真实采纳补验_v1"
BASE = HERE.parents[1] / "G5_2_v1"
PINS = {
    OLD: "3c725b500138e9584f57afc449841aca96f79b4a93848b32cdc6984895184941",
    BASE: "5d29536c20864bdc4a800c41e678b740da446c73423e2af1a57d1ad3f78a527a",
}
COPIES = {
    "lab/isolated.py": "check",
    "lab/host.py": "js hashb digest outs",
    "lab/fee.py": "MODEL CAP ARM MAX_OUT require charge tally amount",
    "lab/funded.py": "payload prepare read_command operations",
    "lab/verify_lab.py": "forward",
    "suppl/profile_probe.py": "tools",
    "suppl/run_profile.py": "EXPECTED BALANCE",
    "recovery/drive.py": "fence",
    "recovery/client.py": "native local_abs safe_operations",
}
BOOKS = ("proof/04/budget.jsonl", "suppl/pair03/budget.jsonl",
         "recovery/live/runA1/budget.jsonl", "recovery/live/runD1/budget.jsonl")
SESSIONS = (
    ("proof/04/pair01/A.json", 0, 3),
    ("proof/04/pair02/A.json", 0, 14),
    ("proof/04/pair02/D.json", 0, 1),
    ("suppl/pair03/A.json", 1, 1),
    ("recovery/live/runA1/A.json", 2, 12),
    ("recovery/live/runD1/D.json", 3, 12),
)


def _read(path):
    assert path.resolve() == path and path.is_file()
    return path.read_bytes()


def _definitions(data):
    found = {}
    for n in ast.parse(data).body:
        if isinstance(n, ast.FunctionDef):
            name = n.name
        elif isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            name = n.targets[0].id
        else:
            continue
        assert name not in found
        found[name] = ast.dump(n)
    return found


def verify_sources():
    result = {}
    for root, pin in PINS.items():
        raw = _read(root / "SHA256SUMS")
        assert old.hashb(raw) == pin
        manifest = dict(line.split("  ", 1)[::-1] for line in raw.decode().splitlines())
        names = ["lab/fee.py", "lab/host.py", "lab/funded.py", "lab/verify_lab.py"]
        if root == OLD:
            names.extend([*COPIES, *BOOKS, *(x[0] for x in SESSIONS),
                          "recovery/diagnostic.json", "suppl/offline/probe3.json",
                          "05_逐期证据与成本.md", "02_接入与计费约定.md"])
        mapped = {}
        for path in sorted(set(names)):
            mapped[path] = old.hashb(_read(root / path))
            assert mapped[path] == manifest[path]
        result[root.name] = dict(manifest=pin, files=mapped)
    for path, digest in result[BASE.name]["files"].items():
        assert result[OLD.name]["files"][path] == digest
    local = _definitions(_read(HERE / "_legacy.py"))
    matched = []
    for path, names in COPIES.items():
        parent = _definitions(_read(OLD / path))
        for name in names.split():
            assert local[name] == parent[name]
            matched.append(name)
    assert b"len(buf)<=190_000" in _read(OLD / "lab/fee.py")
    assert b"0<n<=4_000_000" in _read(OLD / "lab/host.py")
    return dict(archives=result, definitions=matched)


def archive():
    """Reconcile the old accounts exactly once. No simulated charge enters them."""
    docs = {}
    accounts = [[json.loads(line) for line in _read(OLD / name).splitlines()] for name in BOOKS]
    prior = old.tally(accounts[0])
    assert prior == dict(total=67_622_550, arms=old.EXPECTED, attempts=18, unresolved=0)
    spent, counts = {k: 0 for k in "AD"}, {k: 0 for k in "AD"}
    charges = Counter()
    billed, responses, hashes = set(), set(), set()
    peak = 0
    for path, book, expected in SESSIONS:
        doc = json.loads(_read(OLD / path))
        a = doc["arm"]
        rows = doc["requests"][doc["main_from"]:]
        paid = [row for row in rows if "billing_id" in row]
        assert len(paid) == expected and paid == rows[:expected]
        assert len(rows) == expected + int(book == 3)
        if book >= 2:
            docs[a] = doc
        for j, row in enumerate(paid):
            n = row["billing_id"]
            assert (book, n) not in billed
            billed.add((book, n))
            t, u = accounts[book][2 * n - 2:2 * n]
            f = row["forward"]
            assert t["event"] == "reserve" and u["event"] == "finish"
            assert t["arm"] == u["arm"] == a and t["id"] == u["id"] == n
            assert t["index"] == u["index"] == j + (3 if path == "proof/04/pair02/A.json" else 0)
            assert f["wire_sha"] == t["sha"] and t["bytes"] == f["bytes"] <= 190_000
            assert t["max"] == (t["bytes"] + 32768) * 750 + 3072 * 4500
            assert u["usage"] == row["usage"] and u["response"] not in responses
            assert u["model"] == old.MODEL and u["tier"] in (None, "default") and u["status"] == "completed"
            assert u["charge"] == old.charge(u["usage"]) <= t["max"]
            assert charges[a] + t["max"] <= old.ARM
            peak = max(peak, sum(charges.values()) + t["max"])
            responses.add(u["response"])
            hashes.add(t["sha"])
            charges[a] += u["charge"]
            if book:
                if counts["A"] > 0:
                    state = dict(spent=spent, counts=counts, unknown=0,
                                 total=sum(old.EXPECTED.values()) + sum(spent.values()))
                    old.fence(a, state, t["max"])
                counts[a] += 1
                spent[a] += u["charge"]
    assert all(old.tally(log)["unresolved"] == 0 for log in accounts)
    assert len(billed) * 2 == sum(map(len, accounts)) == 86
    assert sum(charges.values()) == 161_980_350 and peak == 331_883_400
    assert counts == {"A": 13, "D": 12} and spent == {"A": 28_912_050, "D": 65_445_750}
    d = docs["D"]
    last = d["requests"][-1]
    failure_site = d["failures"][0]["line"][-3:]
    assert failure_site == [["run_profile.py", 75], ["fee.py", 82], ["fee.py", 15]]
    assert d["stopped"] and len(d["records"]) == 4 and len(docs["A"]["records"]) == 5
    assert not set(last) & {"billing_id", "usage", "actions", "done", "visible_output"}
    assert last["forward"]["wire_sha"] not in hashes and last["forward"]["bytes"] == 190_174
    assert d["requests"][-2]["forward"]["bytes"] == 180_005
    projection = old.amount(bytes(last["forward"]["bytes"]))
    old.fence("D", dict(spent=spent, counts=counts, unknown=0, total=sum(charges.values())), projection)
    return docs, dict(books=len(accounts), charged=len(billed), nanoUSD=sum(charges.values()),
                      peak_nanoUSD=peak, unresolved=0, pair03_counts=counts, pair03_spent_nanoUSD=spent,
                      original_d13=dict(sent=False, reservation=False, submission=False,
                                        failure_site=failure_site,
                                        wire_sha=last["forward"]["wire_sha"],
                                        bytes=last["forward"]["bytes"], old_limit=190_000,
                                        hypothetical_reserve_nanoUSD=projection,
                                        hypothetical_budget_fence_only=True))


def _size(node):
    return len(old.js(node).encode())


def _pad(node, holder, field, n, fill="X"):
    missing = n - _size(node)
    assert missing >= 0
    holder[field] += fill * missing
    assert _size(node) == n


def synthesize(arm, row):
    """Preserve the item type, position, call pairing, byte counts and envelope size only."""
    obj = sample_request(arm, native_fixture=True)
    items = obj["input"] = []
    ids = {}
    for k, shape in enumerate(row["request"]["items"]):
        kind = shape["type"]
        if kind == "message":
            role = shape["role"]
            part = dict(type="output_text" if role == "assistant" else "input_text",
                        text="合成" + str(k))
            node = dict(type=kind, role=role, content=[part])
            _pad(node, part, "text", shape["size"])
        elif kind == "reasoning":
            node = dict(type=kind, encrypted_content="DUMMY_")
            _pad(node, node, "encrypted_content", shape["size"])
        elif kind == "function_call":
            assert shape["call"] not in ids
            ids[shape["call"]] = f"call_synthetic_{k}"
            node = dict(type=kind, name=shape["name"], call_id=ids[shape["call"]], arguments="{}")
            _pad(node, node, "arguments", shape["size"], " ")
        else:
            assert kind == "function_call_output"
            node = dict(type=kind, call_id=ids[shape["call"]], output="模拟")
            _pad(node, node, "output", shape["size"])
        items.append(node)
    # Match outer length without changing the shared public schemas or the synthetic history.
    extra = next(tool for tool in obj["tools"] if tool["name"] in ("memories", "g_evidence"))
    extra["description"] = "Shape fixture "
    _pad(old.payload(obj), extra, "description", row["forward"]["bytes"])
    _pad(obj, obj, "prompt_cache_key", row["wire_bytes"])
    assert _size(old.payload(obj)) == row["forward"]["bytes"]
    return obj


def replay(docs):
    probe = json.loads(_read(OLD / "suppl/offline/probe3.json"))["report"]
    diagnostic = json.loads(_read(OLD / "recovery/diagnostic.json"))["transport"]
    assert probe["A"]["common"] == probe["D"]["common"]
    proof, common = {}, set()
    with OfflineController(native_fixture=True) as ctl:
        for arm, doc in docs.items():
            assert doc["isolation"]["deny_user_read"] and doc["isolation"]["version"] == "0.179.0"
            rows = doc["requests"][doc["main_from"]:]
            assert rows[0]["common_hash"] == probe[arm]["common"]
            previous = set()
            proof[arm] = []
            for i, row in enumerate(rows):
                old.forward(row)
                meta = row["metadata"]
                q = row["request"]
                f = row["forward"]
                assert meta["request_kind"] == "turn" and meta["thread_id"] == doc["main_thread"]
                assert not meta["compact"] and not meta.get("turn_trigger")
                assert row["live_eligible_tools"] == probe[arm]["tools"]
                assert q["nonmemory_tool_hash"] == probe[arm]["nonmemory"]
                assert set(f["tool_ids"]) - previous == {x["id"] for x in row["first_receipts"]}
                previous = set(f["tool_ids"])
                target = diagnostic[arm]["object_sizes"][i]
                assert target["bytes"] == f["bytes"] and target["forwarded"] == ("billing_id" in row)
                obj = synthesize(arm, row)
                assert old.tools(obj) == probe[arm]["tools"]
                stamp = witness(obj)
                common.add(stamp["request"]["nonmemory_tool_hash"])
                receipt = ctl.invoke(arm, i, obj, stamp)
                assert receipt["simulated"] and receipt["wire_sha"] != f["wire_sha"]
                assert receipt["bytes"] == f["bytes"] and receipt["item_count"] == f["count"]
                assert receipt["receipt_count"] == len(f["tool_ids"])
                assert old.hashb(old.js(old.payload(obj)).encode()) == receipt["wire_sha"]
                assert receipt["input_hash"] == old.digest(obj["input"]) != f["role_hash"]
                assert [_size(x) for x in obj["input"]] == [s["size"] for s in q["items"]]
                opaque = sum(_size(x) for x in obj["input"] if x["type"] == "reasoning")
                assert opaque == target["breakdown"].get("reasoning", 0)
                proof[arm].append(dict(ordinal=i + 1, original_sent="billing_id" in row,
                                       raw_bytes=stamp["wire_bytes"], wire_bytes=receipt["bytes"],
                                       items=receipt["item_count"], opaque_bytes=opaque,
                                       new_receipts=len(row["first_receipts"]),
                                       synthetic_sha=receipt["wire_sha"],
                                       synthetic_reserve_nanoUSD=receipt["reserved_nanoUSD"]))
        assert len(common) == 1
        state = ctl.snapshot()
        assert state["attempts"] == 25 and state["unresolved"] == 0
    last = proof["D"][-1]
    assert (last["items"], last["opaque_bytes"], last["new_receipts"]) == (95, 120_136, 3)
    return dict(simulated=True, source_content_reconstructed=False, profile="native tool names only",
                geometry=proof, equal_public_schema=True, synthetic_book=state)
