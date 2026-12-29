"""事后边界。只比较 48 组中全覆盖的原有组合与 R，不对个案另选策略。"""
import sys
sys.dont_write_bytecode = True
from bisect import bisect_right
from collections import defaultdict
import json
from replay import (BATCH, HERE, csvrows, mr, series, MIX, name, keep_first, interleave,
                    unique, pack, verified, price, first_hit, persist)


def gather(fixed):
    source = csvrows(BATCH / "c" / "routes.csv")
    by = defaultdict(dict)
    by["R"] = {r["decision"]: verified(r) for r in source if r["method"] == "R"}
    assert len(by["R"]) == 44
    mixes = {name(a, b): (a, b) for a, b in MIX}
    for d, idx, ranks in mr.route(series("maven"), set(by["R"])):
        group = {
            "norm": {i: mr.norm(x["subject"]) for i, x in idx.hist.items()},
            "thread": {i: x["thread"] for i, x in idx.hist.items()},
            "title": {i: mr.title(x["subject"]) for i, x in idx.hist.items()},
        }
        for tag in fixed:
            mode, head, mix = tag.split("-")
            a, b = mixes[mix]
            top = keep_first(ranks[a], group[mode])
            other = keep_first(ranks[b], group[mode])
            ids = unique(ranks["Subject"][:int(head)] + interleave(top, other))
            by[tag][d["id"]] = pack(d, idx, ids)
    return by


def main():
    fixed = {r["method"]: r for r in csvrows(HERE / "variants.csv") if r["hits"] == r["needed"]}
    assert len(fixed) == 7
    packages = gather(fixed)
    fixed["R"] = next(r for r in csvrows(HERE / "curves.csv")
                      if r["batch"] == "3C" and r["method"] == "R" and r["k"] == "all")
    groups = json.loads((BATCH / "c" / "support.json").read_bytes())
    assert len(groups) == 16
    full, evidence = [], []
    for method, pk in packages.items():
        def costs(key, ids):
            base = price(key, ())
            row = [price(key, ids[:i]) - base for i in range(len(ids) + 1)]
            assert row[0] == 0 and all(x < y for x, y in zip(row, row[1:]))
            return row
        extras = {k: costs(k, ids) for k, ids in pk.items()}
        assert len(pk) == 44
        assert sum(x[-1] for x in extras.values()) == int(fixed[method]["extra"])
        assert sum(map(len, pk.values())) == int(fixed[method]["sent"])
        first, needs = {}, {}
        for k in groups:
            rank, proof = first_hit(pk[k], groups[k])
            assert rank and not first_hit(pk[k][:rank-1], groups[k])[0]
            first[k] = rank
            needs[k] = extras[k][rank]
            evidence.append(dict(method=method, decision=k, first_k=rank, first_extra=needs[k],
                                 witness=" ".join(proof)))
        kmax, limit = max(first.values()), max(needs.values())
        def at(cap_k, cap_tokens):
            return {k: min(cap_k, bisect_right(x, cap_tokens)-1) for k, x in extras.items()}
        def missed(js):
            return " ".join(k for k in first if js[k] < first[k])
        def total(js):
            assert not missed(js)
            return sum(extras[k][j] for k, j in js.items())
        k_only, budget_only = at(kmax, mr.PACK), at(mr.PACK, limit)
        k_keys = missed(at(kmax-1, mr.PACK))
        token_keys = missed(at(mr.PACK, limit-1))
        assert k_keys and token_keys
        full.append(dict(method=method, full_extra=int(fixed[method]["extra"]), min_k=kmax,
                         k_binding=k_keys, k_sent=sum(k_only.values()), k_extra=total(k_only),
                         min_extra_cap=limit, token_binding=token_keys,
                         cap_sent=sum(budget_only.values()), cap_extra=total(budget_only)))
        print(full[-1], flush=True)
    persist("prefixes.csv", full)
    persist("first_evidence.csv", evidence)


if __name__ == "__main__":
    main()
