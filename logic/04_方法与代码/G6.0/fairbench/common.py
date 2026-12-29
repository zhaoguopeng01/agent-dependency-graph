"""Shared, model-free locked references and canonical JSON helpers."""
import hashlib
import importlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
SG = ROOT / "04_方法与代码/对照方法/StateGraph"
CASES = ROOT / "03_题库与标注/原始材料/StateChangeBench-v5/statechangebench_cases_001_050_v5.jsonl"
PAPER = ROOT / "04_方法与代码/关系网适配/StateChangeBench单组评测/paper_reference.json"
LOCK = {
    SG / "sg/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    SG / "sg/align.py": "89a5e60f38c7717dbca75b2a83410b0c16b2b36a8f69f549be354950987c1902",
    SG / "sg/gold.py": "d384a093c1244b2f561fd1ba769beee81b0b50851e8d7454f2a4662b8e6faeeb",
    SG / "sg/metrics.py": "78d5ad3324ca80d3fc157afeb49fa314b148a8be5cda45d46f5be5f73987c7f6",
    CASES: "77d9c6c90e01a5bc5c1838d64cf523bd828c9a88c6f13711586409b976f60725",
    PAPER: "9059cf9f88d7352259d04bff594bacec7fa414257387e3558537e888dd72ada5",
}
DEPTHS = ("D0", "D1", "D2", "D3+")


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def strict_loads(data):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, f"duplicate JSON key {k}")
            result[k] = v
        return result

    def number(s):
        raise ValueError(f"nonfinite JSON value {s}")

    obj = json.loads(data, object_pairs_hook=unique, parse_constant=number)
    canonical(obj)  # rejects overflows such as 1e999
    return obj


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def implementation_digest():
    """Commit the on-disk local method, evaluator and source-manifest bytes."""
    base = Path(__file__).resolve().parents[1]
    paths = [p for name in ("fairbench", "g60", "peers")
             for p in (base / name).rglob("*")
             if p.suffix in {".py", ".json"} and not p.name.startswith("test_")]
    paths.extend(base.glob("*.py"))
    paths.extend((base / "tests").glob("*.py"))
    paths.append(base / "fairbench/test_fairbench.py")
    paths.extend([base / "frozen-inputs.json", base / "公平性约定.md"])
    return digest({str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in paths})


def locked(path):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == LOCK[path], f"reference drift: {path}")
    return data


def scorers():
    """Resolve the original v5 implementation without touching the old code."""
    modules = ("sg", "sg.metrics", "sg.gold", "sg.align")
    paths = [SG / "sg" / (name.partition(".")[2] or "__init__") for name in modules]
    paths = [path.with_suffix(".py") for path in paths]
    for path in paths:
        locked(path)
    sys.path.insert(0, str(SG))
    try:
        loaded = []
        for name, path in zip(modules, paths, strict=True):
            module = importlib.import_module(name)
            require(Path(module.__file__).resolve() == path, f"shadowed module: {name}")
            loaded.append(module)
        return loaded[2].make_gold, loaded[3].align, loaded[1].score
    finally:
        sys.path.pop(0)
