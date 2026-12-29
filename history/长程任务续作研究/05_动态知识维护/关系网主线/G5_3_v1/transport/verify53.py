"""Run only in a fresh isolated interpreter. Default mode compares frozen evidence."""
import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile


HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence53.json"
SOURCE = ("__init__.py", "_legacy.py", "_meter.py", "controller53.py",
          "replay53.py", "test_controller53.py", "verify53.py")
RUNTIME = SOURCE[:4]


def audit_guard():
    denied = Counter(network=0, process=0, private_path=0, outside_write=0)

    def reject(kind):
        denied[kind] += 1
        raise PermissionError(kind)

    def watch(event, args):
        if event.startswith("socket."):
            reject("network")
        if event.startswith(("subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork")) \
                or event in ("os.system", "pty.spawn"):
            reject("process")
        if event == "open" and isinstance(args[0], (str, bytes)):
            name = os.path.abspath(os.fsdecode(args[0]))
            if any(fragment in name for fragment in ("/.codex/", "/.ssh/", "/Keychains/",
                                                     "/g52key_", "/g53key_", "/auth.json")):
                reject("private_path")
            flags = args[2]
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                # TemporaryFile first dispatches the directory to its private opener.
                target = Path(name).resolve()
                if target != HERE and target.parent != HERE:
                    reject("outside_write")

    sys.addaudithook(watch)
    return denied


def initial_record():
    # Keep the original implementation inert. Read it only as bytes for comparison.
    archive = HERE / "initial53.zip"
    first = HERE / "evidence53_initial.json"
    assert archive.resolve() == archive and first.resolve() == first
    sha = lambda content: hashlib.sha256(content).hexdigest()
    assert sha(archive.read_bytes()) == "cbb5a0539a08b3a7fe8ca609c39b6b3baf7226e4672158e77d73f4e292c09a34"
    assert sha(first.read_bytes()) == "7e85aed82cc44c49e9e2e1a0dd07589911934c4e3b0843c49be941a64e1d452e"
    with zipfile.ZipFile(archive) as snapshot:
        assert len(snapshot.infolist()) == 10 and snapshot.testzip() is None
        assert snapshot.read("evidence53.json") == first.read_bytes()
        for path, original in json.loads(first.read_bytes())["source"]["files"].items():
            assert sha(snapshot.read(path)) == original
    return dict(initial_snapshot=sha(archive.read_bytes()), initial_evidence=sha(first.read_bytes()))


def source_contract():
    expected = {"hashlib", "json", "pathlib", "re", "shlex", "types", "contextlib", "dataclasses",
                "fcntl", "os", "stat", "sys", "tempfile", "threading", "copy", "_meter", "_legacy"}
    names = set()
    for filename in RUNTIME:
        tree = ast.parse((HERE / filename).read_bytes())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(n.name for n in node.names)
            if isinstance(node, ast.ImportFrom):
                if node.module is None:
                    names.update(n.name for n in node.names)
                else:
                    names.add(node.module)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"exec", "eval", "__import__", "open", "compile"}
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id == "os":
                    assert node.attr in {"fstat", "getuid", "fsync", "SEEK_END"}
    assert names <= expected
    return dict(runtime_imports=sorted(names), files={
        name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in SOURCE})


def main():
    if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):
        raise SystemExit("Run Python with -I -B and assertions enabled.")
    if sys.argv[1:] not in ([], ["--record"], ["--check-only"]):
        raise SystemExit("No external, model, path or account options are supported.")
    blocked = audit_guard()
    sys.path.insert(0, str(HERE.parent))
    import unittest
    from transport import replay53, test_controller53

    signatures = source_contract()
    initial = initial_record()
    sealed = replay53.verify_sources()
    docs, accounting = replay53.archive()
    synthesis = replay53.replay(docs)
    tests = unittest.defaultTestLoader.loadTestsFromModule(test_controller53)
    names = sorted(case.id().split(".")[-1] for suite in tests for case in suite)
    result = unittest.TestResult()
    tests.run(result)
    if not result.wasSuccessful() or result.skipped or result.testsRun != len(names):
        failed = [test.id() for test, _ in result.failures + result.errors + result.skipped]
        raise SystemExit("Failed checks: " + ", ".join(failed))
    assert len(names) == 21 and signatures == source_contract() and initial == initial_record()
    assert replay53.verify_sources() == sealed and not any(blocked.values())
    report = dict(version="G5.3 offline transport v1.1", initial=initial, actual_model_calls=0,
                  actual_cost_nanoUSD=0, synthetic_only=True, audit=dict(blocked),
                  source=signatures, origin=sealed, historical_accounting=accounting,
                  simulation=synthesis, tests=names,
                  observations=test_controller53.OBSERVED)
    output = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if sys.argv[1:] == ["--record"]:
        fd = os.open(EVIDENCE, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(output)
            f.flush()
            os.fsync(f.fileno())
    if sys.argv[1:] != ["--check-only"]:
        assert EVIDENCE.resolve() == EVIDENCE and EVIDENCE.read_bytes() == output, "evidence mismatch"
    assert not any(blocked.values())
    print(json.dumps(dict(ok=True, simulated=True, tests=len(names), real_calls=0,
                          real_cost_nanoUSD=0, archived_charges=accounting["charged"],
                          sizes={a: len(v) for a, v in synthesis["geometry"].items()},
                          original_d13_sent=False, synthetic_d13_bytes=synthesis["geometry"]["D"][-1]["wire_bytes"],
                          frozen_comparison=sys.argv[1:] != ["--check-only"],
                          evidence_sha256=hashlib.sha256(output).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    main()
