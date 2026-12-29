"""Loaded by tools/verify.py in a fresh macOS sandbox. No app, API or evaluator."""
from pathlib import Path
import os
import json
import sys
import tempfile

line, arm, track = sys.argv[1:]
base = Path(line)
box = Path.cwd()
assert __debug__ and arm in ("A", "D") and track in ("plugin", "tag")
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
assert box.name == arm and box.parent.parent == base / "runtime"
assert Path(os.environ["HOME"]) == box / "home"
assert Path(os.environ["CODEX_HOME"]) == box / "codex"
assert Path(tempfile.gettempdir()) == box / "tmp"
assert not any(k.endswith("_API_KEY") or k in ("PYTHONPATH", "CARGO_HOME") for k in os.environ)
sys.path[:0] = [str(base / q) for q in (
    "src/G5_3_v1", "src/G4_rc4_v1", "src/G4_rc6_v1", "env/vendor")]

# Test the effective policy with the extra read-only source mounts present.
assert (box/"sentinel").read_text() == arm
for canary in (box.parent/"outside", box.parent/("D" if arm=="A" else "A")/"sentinel"):
    for operation in (canary.read_bytes, lambda: canary.write_text("leak")):
        try:
            operation()
        except PermissionError:
            pass
        else:
            raise AssertionError("access outside private arm")

from entry53 import LocalArm, OfflineController
from inherit53 import VERSION
from g53 import fp
from transport._meter import wire_limit, Blocked
import codec8
import packet10
import rescue10

assert VERSION == "G5.3 / v4.r3" and codec8.tokens("G5.3 independent 交接") == 8
assert Path(os.environ["TIKTOKEN_CACHE_DIR"]) == base / "env/meter_cache"
wire_limit(4_000_000)
try:
    wire_limit(4_000_001)
except Blocked:
    pass
else:
    raise AssertionError("oversized request not blocked")

with OfflineController(native_fixture=True) as controller:
    lab = LocalArm(arm, track, box)
    try:
        d = arm == "D"
        first = lab.receive(controller, target=190_174)
        if d:
            material = lab.dispatch("g_evidence", {"op": "next"})
            assert material["can_authorize"] is False and lab.operator
        else:
            assert not lab.operator and "g_evidence" not in lab.hooks
            material = lab.dispatch("read_public", {"files": ["*"]})
        second = lab.receive(controller)
        lab.check_history()
        assert (material["revision"] == lab.jobs["revision"] == 1 and
                material["material"] == lab.jobs["visible"] and not lab.op.subs)
        assert (first["simulated"] and second["simulated"] and
                (first["receipt_count"], second["receipt_count"]) == (0, 1))
        assert not lab.calls and not controller.snapshot()["unresolved"]
        assert len(lab.r["requests"]) == 2
        for row in lab.r["requests"]:
            req = row["request"]
            assert ("memories" in req["tools"]) == (not d)
            assert ("g_evidence" in req["tools"]) == d
            assert len(req["views"]) == int(d)
        if d:
            expected = dict(head=fp(lab.operator.g._heads), actions=fp(lab.operator.g.x["actions"]))
        result = dict(peer_and_external_denied=True, version=VERSION, track=track, arm=arm, simulated=True,
                      public=lab.public, common_tools=req["nonmemory_tool_hash"],
                      goal=fp(lab.goal), inputs=fp(material["material"]),
                      files=len(lab.jobs["visible"]), first_bytes=first["bytes"],
                      oversized_rejected=True, tool_receipts=[0,1], submissions=0,
                      g_view=bool(req["views"]), native_memory_fixture=not d)
    finally:
        lab.close()
    assert (box / "research.db").exists() == d
    if d:
        assert lab.r["audit_ns"] and lab.operator.tip
        seal = dict(tip=lab.operator.tip, pins=lab.operator.pins,
                    scope=lab.operator.scope, release=lab.operator.version)
        with (box / "pointer.json").open("x") as f:
            json.dump(seal,f)
        result["recovery"] = dict(**expected, tip=seal["tip"], scope=seal["scope"])
        result["same_process_restore"] = True

allowed = [base / "src", base / "env/vendor", Path(sys.base_prefix)]
for name in sys.path:
    assert any(Path(name).is_relative_to(p) for p in allowed), "external path"
modules = set()
for mod in tuple(sys.modules.values()):
    path = getattr(mod, "__file__", None)
    if not path or path.startswith("<"):
        continue
    origin = Path(path).resolve()
    assert any(origin.is_relative_to(p) for p in allowed), "external import"
    if origin.is_relative_to(base / "src"):
        modules.add(origin)
result["private_source_modules"] = len(modules)
print(json.dumps(result,sort_keys=True))
