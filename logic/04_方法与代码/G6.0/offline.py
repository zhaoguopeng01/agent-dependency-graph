"""Local G6.0 verification only. No provider, live experiment or credential path."""
from pathlib import Path
import hashlib
import json
import os
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
BANK = ROOT / "03_题库与标注"
FORBIDDEN = (BANK / "原始材料", BANK / "答案与解析", BANK / "划分清单")
SOURCE = BANK / "题面/StateChangeBench-v5.jsonl"


def lock_environment(mode):
    if not sys.flags.isolated or not sys.dont_write_bytecode or sys.prefix == sys.base_prefix:
        raise SystemExit("Use ../对照方法/StateGraph/.venv/bin/python -IB offline.py <mode>")
    keep = {k: os.environ[k] for k in ("LANG","LC_ALL","TZ","TMPDIR") if k in os.environ}
    os.environ.clear()
    os.environ.update(keep, PATH="/usr/bin:/bin", OPENBLAS_NUM_THREADS="1",
                      OMP_NUM_THREADS="1", PYTHON_DOTENV_DISABLED="1")
    def guard(event, args):
        if (event.startswith("socket.") or event in
            {"os.system","os.exec","os.spawn","os.posix_spawn","subprocess.Popen"}):
            raise RuntimeError("offline guard: " + event)
        if event == "open" and isinstance(args[0], (str,bytes)):
            if mode in ("inputs","demo"):
                path = Path(os.fsdecode(args[0])).resolve()
                if any(path.is_relative_to(f) for f in FORBIDDEN) or (
                        mode == "demo" and path.is_relative_to(BANK)):
                    raise PermissionError("no reference access")
    sys.addaudithook(guard)
    os.chdir(BASE)
    sys.path.insert(0, str(BASE))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def frozen():
    import csv
    lock = json.loads((BASE/"frozen-inputs.json").read_text())
    groups = {}
    for path, group in lock.items():
        found = {str(x.relative_to(ROOT)):sha(x) for x in (ROOT/path).rglob("*")
                 if x.is_file() and x.name != ".DS_Store" and "__pycache__" not in x.parts}
        if found != group:
            raise ValueError("frozen dependency drift: " + path)
        groups[path] = len(group)
    with (ROOT/"01_关系网复用/迁移清单.csv").open(encoding="utf-8-sig") as f:
        originals = list(csv.DictReader(f))
    if len(originals) != 163 or not all(r["原件SHA256"] == r["副本SHA256"] ==
            sha(ROOT / r["目标相对路径"]) for r in originals):
        raise ValueError("migration source lock changed")
    folder = ROOT / "05_实验记录/G55-SCB-SOLO-001"
    lines = (folder/"SHA256SUMS").read_text().splitlines()
    if len(lines) != 132 or not all(sha(folder / line[66:]) == line[:64] for line in lines):
        raise ValueError("prior evidence changed")
    return dict(migration=163, solo_manifest=132, groups=groups,
                lock_sha256=sha(BASE/"frozen-inputs.json"))


def inspect_inputs():
    import fairbench
    import peers
    import g60
    from sg.inputs import validate_source, IDS
    from g60.contracts import require
    lock = json.loads((BASE/"frozen-inputs.json").read_text())
    source_id = str(SOURCE.relative_to(ROOT))
    require(sha(SOURCE) == lock["03_题库与标注/题面"][source_id] ==
            "c1594318956849f2eeb5bf1d37a6ff2743b77bd9afc625a8304695c337ecb502", "source drift")
    data = [fairbench.strict_loads(line) for line in SOURCE.read_bytes().splitlines()]
    require([r["case_id"] for r in data] == IDS, "id order")
    details = []
    for r in data:
        validate_source(r)
        published = {}
        for method in fairbench.METHODS:
            driver = peers if method in ("cup_cascade","stategraph") else g60
            records = driver.inspect_inputs(method, r["history"], r["new_observation"])
            published[method] = fairbench.input_digest(
                {"history":records[:-1],"new_observation":records[-1]})
        require(set(published.values()) == {fairbench.input_digest(r)}, "observations differ")
        details.append(dict(case_id=r["case_id"],observations=len(r["history"])+1,sha256=published))
    return dict(mode="source_transport_only", total=sum(x["observations"] for x in details),
                cases=len(details), predictions=0, responses=0, disclosures=details)


def run(mode):
    if mode == "inputs":
        return inspect_inputs()
    if mode == "audit":
        import fairbench
        import peers
        from fairbench.common import implementation_digest
        return dict(frozen=frozen(), reference=fairbench.audit_v5(),
                    peers=peers.verify_sources(), implementation_sha256=implementation_digest(),
                    python=sys.version, real_calls=0, formal_predictions=0)
    if mode == "demo":
        from tests.integration import five_way, mechanism_checks
        return dict(five_way=five_way(), mechanisms=mechanism_checks())
    if mode == "tests":
        import unittest
        suite = unittest.TestLoader().discover(str(BASE),top_level_dir=str(BASE))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful() or result.skipped or not result.testsRun:
            raise SystemExit(1)
        return {"ok":True,"cases":result.testsRun,"skipped":len(result.skipped)}
    raise SystemExit("Choose audit / inputs / tests / demo")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Choose audit / inputs / tests / demo")
    lock_environment(sys.argv[1])
    print(json.dumps(run(sys.argv[1]),ensure_ascii=False,sort_keys=True,allow_nan=False))

