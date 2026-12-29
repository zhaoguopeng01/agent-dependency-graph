"""离线复验完整包及其有效件前缀。检索阶段不访问标签，结果阶段才查充分组。"""
import sys
sys.dont_write_bytecode = True
import csv
import json
from collections import defaultdict
from functools import lru_cache
from itertools import product
from diverse import HERE, BATCH, mr, series, unique, interleave, keep_first, diverse, persist

CUTS = (1, 2, 3, 4, 5, 6, 8, 12, 16, 24, 32, "all")
BASE = ("B", "Subject", "Text", "Recent")
MIX = (("Subject", "Text"), ("Text", "Subject"), ("B", "Text"), ("Text", "B"))
MODES = ("norm", "thread", "title")
HEAD = (0, 2, 4, 8)
FIXED = "norm-2-ST"
MAIL = {x["id"]: x for p in mr.P for x in series(p)}


def csvrows(path):
    with path.open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


@lru_cache(maxsize=None)
def price(key, prior):
    d = MAIL[key]
    assert len(set(prior)) == len(prior)
    docs = [MAIL[i] for i in prior]
    assert all(x["project"] == d["project"] and x["ts"] < d["ts"] for x in docs)
    return mr.packsize(d, docs)


def verified(row):
    prior = tuple(row["prior"].split())
    key = row["decision"]
    assert price(key, prior) == int(row["tokens"]) <= mr.PACK
    if "extra" in row:
        assert int(row["tokens"]) - int(row["extra"]) == price(key, ())
    return prior


def pack(d, idx, ids):
    docs, total, _ = mr.pack(d, [idx.hist[i] for i in ids])
    prior = tuple(x["id"] for x in docs)
    assert price(d["id"], prior) == total
    return prior


def name(a, b):
    return a[0] + b[0]


def equal_turns(a, b):
    """每路每回合贡献一个未出现的编号，另一侧耗尽后继续。"""
    seen, out = set(), []
    iters = iter(a), iter(b)
    while True:
        before = len(out)
        for source in iters:
            key = next((v for v in source if v not in seen), None)
            if key is not None:
                seen.add(key)
                out.append(key)
        if before == len(out):
            return out


def gather_ab(part, rows):
    methods = (*BASE, "Root", "Pair", "Sparse")
    out = {m: {} for m in (*methods, "GatedSubject", "GatedB")}
    for (key, method), row in rows.items():
        if method not in methods:
            continue
        out[method][key] = verified(row)
        if method in ("B", "Subject"):
            # 仅用归档中是否存在该件真实邮件串的先前邮件，沿用 Sparse 的门控。
            header = verified(rows[key, "Header"])
            assert not header or int(row["header"]) == 1
            out["Gated" + method][key] = () if int(row["header"]) else out[method][key]
    return out


def gather_c(rows):
    targets = {k for k, method in rows if method == "C"}
    frozen = {r["decision"]: verified(r) for r in csvrows(HERE / "diverse.csv")}
    assert set(frozen) == targets
    out, test, orders = defaultdict(dict), defaultdict(dict), {}
    for d, idx, ranks in mr.route(series("maven"), targets):
        key = d["id"]
        for m in ("Root", "Thread", "H", "K", "R"):
            out[m][key] = verified(rows[key, m])
        for m in BASE:
            out[m][key] = pack(d, idx, ranks[m])
        for m in ("B", "Text"):
            assert out[m][key] == verified(rows[key, m])
        mixes = {name(a, b): interleave(ranks[a], ranks[b]) for a, b in MIX}
        for a, b in MIX[:2]:
            mixes["Equal" + name(a, b)] = equal_turns(ranks[a], ranks[b])
        for m, rank in mixes.items():
            out[m][key] = pack(d, idx, rank)
        fixed = diverse(idx, ranks)
        assert pack(d, idx, fixed) == frozen[key]
        out["Diverse"][key] = frozen[key]
        orders[key] = {**{m: ranks[m] for m in BASE}, **mixes, "Diverse": fixed}
        # 所有探索变体全部列出。不得按个案挑选，亦不据此更改 Diverse。
        groups = {
            "norm": {i: mr.norm(x["subject"]) for i, x in idx.hist.items()},
            "thread": {i: x["thread"] for i, x in idx.hist.items()},
            "title": {i: mr.title(x["subject"]) for i, x in idx.hist.items()},
        }
        for mode, group in groups.items():
            first = {m: keep_first(ranks[m], group) for m in ("B", "Subject", "Text")}
            for a, b in MIX:
                alt = interleave(first[a], first[b])
                for n in HEAD:
                    ids = unique(ranks["Subject"][:n] + alt)
                    tag = f"{mode}-{n}-{name(a,b)}"
                    test[tag][key] = pack(d, idx, ids)
        assert test[FIXED][key] == out["Diverse"][key]
    return out, test, orders


def first_hit(prior, groups):
    pos = {key: j for j, key in enumerate(prior, 1)}
    eligible = [(max(pos[i] for i in g), g) for g in groups if set(g) <= pos.keys()]
    return min(eligible, default=("", []), key=lambda pair: pair[0])


def calculate(part, rows, methods, cuts, orders=None, probes=False):
    label = json.loads((BATCH / part / "support.json").read_bytes())
    tight = {}
    if part != "c":
        cfg = json.loads((BATCH / part / "tasks.json").read_bytes())
        tight = {k: cfg[k].get("tight", v) for k, v in label.items()}
    meta = {k: r for (k, m), r in rows.items() if m == "C"}
    cross = {k for k, r in meta.items() if r.get("level") == "跨轮"}
    assert (len(meta), len(label)) == {"a": (69, 9), "b": (95, 18), "c": (44, 16)}[part]
    assert not cross - label.keys()
    if part != "c":
        assert set(label) == {k for k, r in meta.items() if r["core"] != "current"}
    else:
        assert set(label) == {k for k, r in meta.items() if r["level"] != "当件"}
    assert all(not verified(r) for r in meta.values())
    costs = {k: price(k, ()) for k in meta}
    cohort = "3" + part.upper()
    summary, detail = [], []
    ranks = {k: dict(batch=cohort, decision=k, kind=meta[k].get("level") or meta[k]["core"])
             for k in sorted(label)}
    for method, packages in methods.items():
        assert packages.keys() == meta.keys()
        for key in ranks:
            prior = packages[key]
            index, found = first_hit(prior, label[key])
            ranks[key][method] = index or "-"
            if not probes and (key, method) in rows:
                original = rows[key, method]
                assert bool(index) == bool(int(original["hit"]))
                if tight:
                    assert bool(first_hit(prior, tight[key])[0]) == bool(int(original["tight"]))
            if key in cross and not probes:
                raw = orders[key].get(method)
                raw_rank = first_hit(raw, label[key])[0] if raw is not None else ""
                detail.append(dict(decision=key, method=method, first_raw=raw_rank,
                                   first_packed=index, witness=" ".join(found),
                                   prefix_tokens=price(key, prior[:index]) if index else "",
                                   count=len(prior), tokens=price(key, prior)))
        for cut in cuts:
            pk = packages if cut == "all" else {k: ids[:cut] for k, ids in packages.items()}
            extra = {k: price(k, ids) - costs[k] for k, ids in pk.items()}
            assert all(0 <= extra[k] <= mr.PACK - costs[k] for k in meta)
            hit = {k for k in label if first_hit(pk[k], label[k])[0]}
            strict = {k for k in tight if first_hit(pk[k], tight[k])[0]}
            assert strict <= hit
            summary.append(dict(batch=cohort, method=method, k=cut, rounds=len(meta),
                         needed=len(label), hits=len(hit), tight=len(strict) if tight else "",
                         cross=len(hit & cross) if cross else "",
                         q1=sum(meta[k]["period"] == "Q1" for k in hit) if cross else "",
                         mjj=sum(meta[k]["period"] == "MJJ" for k in hit) if cross else "",
                         sent=sum(map(len, pk.values())), extra=sum(extra.values()),
                         on_current=sum(extra[k] for k in meta if k not in label),
                         misses=" ".join(sorted(label.keys() - hit)),
                         strict_only_misses=" ".join(sorted(hit - strict)) if tight else ""))
    return summary, detail, list(ranks.values())


def main():
    summary, ab, check = [], [], []
    for part in "abc":
        print("replay", part, flush=True)
        rows = {(r["decision"], r["method"]): r for r in csvrows(BATCH / part / "routes.csv")
                if r.get("core") != "unknown"}
        if part == "c":
            methods, variants, orders = gather_c(rows)
        else:
            methods, orders = gather_ab(part, rows), None
        records, pairs, ranks = calculate(part, rows, methods, CUTS, orders)
        summary.extend(records)
        if part == "c":
            controls = calculate(part, rows, variants, ["all"], probes=True)[0]
            assert len(controls) == len(MODES) * len(HEAD) * len(MIX)
            persist("variants.csv", controls)
            persist("cross.csv", pairs)
            persist("ranks_c.csv", ranks)
        else:
            ab.extend(ranks)
        # 原满包必须复现源统计，含成本分母及组级命中。
        for r in csvrows(BATCH / part / "retrieval.csv"):
            m = r["method"]
            if m not in methods:
                continue
            u = next(x for x in records if x["method"] == m and x["k"] == "all")
            assert u["hits"] == int(r.get("hits", r.get("hit")))
            assert u["extra"] == int(r["extra"])
            assert u["sent"] == int(r.get("n", r.get("docs")))
            assert u["on_current"] == int(r["on_current"])
            if part != "c":
                assert u["tight"] == int(r["tight"])
            check.append((part, m))
    persist("ranks_ab.csv", ab)
    persist("curves.csv", summary)
    print("matched source methods:", len(check), "per-period rows:", len(summary))


if __name__ == "__main__":
    main()
