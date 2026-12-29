"""Replay the six existing, signed batches. No inference or network calls."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from maintain import Ledger, Observation, RUNS, METRICS, SCOPES

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "04_第三阶段/开发实验_v3"
OUT = HERE / "回放"
META = HERE / "范围锁定.json"


def require(ok, where):
    if not ok:
        raise ValueError(f"核验失败 · {where}")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    raw = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        require(path.read_bytes() == raw, f"已有记录不同，勿覆盖 {path}")
    else:
        with path.open("xb") as dest:
            dest.write(raw)


def check_scope():
    meta = read(META)
    lines = (HERE.parents[1]/"README.md").read_text().splitlines()
    question, = [line[2:] for line in lines if line.startswith("> ")]
    require(sha256(question.encode()).hexdigest() == meta["question_sha256"], "研究问题原文")
    require(digest(HERE/"核验说明.md") == meta["protocol_sha256"], "核验说明")
    require(list(METRICS) == meta["metrics"] and list(SCOPES) == meta["scopes"], "指标和范围")
    require(meta["batches"] == list(range(1, 7)) and meta["series"] == "Sol-G", "批次范围")
    manifest = DATA/"sol-first/analysis/verified-files.json"
    require(digest(manifest) == meta["checksums_sha256"], "原档摘要")
    return read(manifest)


def ticks(number):
    # The original request clock was rounded per request, to 0.0001 seconds.
    d = Decimal(str(number)) * 10000
    require(abs(d - d.to_integral_value()) < Decimal("0.00001"), "累计时间单位")
    return int(d.to_integral_value())


def batch_records(k, previous, manifest):
    base = f"sol-first/{k}/"
    for name in ("checked.json", "index-private.json", "anonymous.json"):
        require(digest(DATA/base/name) == manifest[base+name], base+name)
    signed = read(DATA/base/"checked.json")
    require(signed["previous"] == previous and signed["subjects"] == manifest[base+"index-private.json"]
            and signed["anonymous"] == manifest[base+"anonymous.json"], base+"签收链")
    rows = read(DATA/base/"index-private.json")
    require(len(rows) == len(signed["fields"]) == len({r["token"] for r in rows}), "签收行数")
    require({r["token"] for r in rows} == set(signed["fields"]), "签收标记")
    expected = {f"{s}{k:02d}/{key}" for s in "ST" for key in RUNS}
    obs, refs = [], {}
    for i, row in enumerate(rows):
        task, arm = row["code"], row["key"]
        if arm not in RUNS:
            continue
        run = task + "/" + arm
        require(run in expected and run not in refs and row["status"] == "done", run)
        audit = signed["fields"][row["token"]]
        require(any(audit["eligible"] is v for v in (True, False, None)), "签收类型")
        cost = row["cost"]
        require(cost["input"] + cost["output"] == cost["total"], run+"用量")
        refs[run] = dict(batch=k, source=base+f"index-private.json#/{i}",
                         check=base+"checked.json#/fields/"+row["token"]+"/eligible",
                         raw=f"runs/G/{run}/final.json", sha256=row["sha256"], steps=row["steps"])
        obs.append(Observation(run, "tokens", cost["total"], run))
        obs.append(Observation(run, "wall", ticks(cost["wall"]), run))
        if arm != "I0":
            eligible = audit["eligible"]
            obs.append(Observation(run, "fields", None if eligible is None else int(eligible), run))
    require(set(refs) == expected, base+"交接集合")
    return obs, refs, manifest[base+"checked.json"]


def replay(end=6, out=OUT):
    require(1 <= end <= 6, "截止批次")
    manifest = check_scope()
    ledger = Ledger()
    prev = None
    for k in range(1, end+1):
        obs, refs, prev = batch_records(k, prev, manifest)
        ledger.advance(k)
        for item in obs:
            ledger.ingest(item)
        state = ledger.archive()
        save(out/f"批次{k}.json", dict(through=k, new=refs, state=state, signature=prev))
    return ledger


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="按签收顺序维护知识，不接入模型")
    parser.add_argument("--through", type=int, default=6, choices=range(1, 7))
    args = parser.parse_args()
    store = replay(args.through)
    print(f"通过第 {store.batch} 批，共 {len(store.events)} 条分项记录，{len(store.history)*9} 个时点判断。")
