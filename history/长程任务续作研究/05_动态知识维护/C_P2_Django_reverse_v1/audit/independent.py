"""Offline G3 reverse lookup. Build once with --build, otherwise verify byte for byte."""

import argparse
import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
OUTPUT = HERE / "independent.json"
INPUTS = ("C_P2_Django_v1/inputs/T1.json", "C_P2_Django_v1/inputs/T2.json",
          "C_P2_Django_T3_v1/inputs/T3.json")
STATES = ("C_P2_Django_feedback_v2/runs/T1/G3/result.json",
          "C_P2_Django_feedback_v2/runs/T2/G3/result.json")
SOURCE = "C_P1c_执行_v1/g3.py"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def index(data):
    """A path groups versions. The versioned source ID and excerpt ID remain distinct."""
    full = {d["id"]: d for d in data["raw"]}
    docs = {d["id"]: d for d in data["raw"] + data["docs"]}
    meta = data["meta"]
    check(len(docs) == len(data["raw"]) + len(data["docs"]) and docs.keys() == meta.keys(),
          "duplicate ID or metadata mismatch")
    paths = {}
    for u, doc in docs.items():
        m = meta[u]
        f = m["src"]
        path = m["loc"]
        check(f in full and meta[f]["loc"] == path and meta[f]["tag"] == m["tag"], u)
        check(re.sub(r"#[0-9]+$", "", doc["file"]) == m["tag"] + "/" + path, u)
        paths[u] = path
        if u in full:
            check(u == f, u)
    by_path = {paths[u]: u for u in full}
    check(len(by_path) == len(full), "ambiguous full document")
    return by_path, paths, docs


def refs(row):
    # Independent equivalent of G3 reference(): all three edge types, one hop.
    return set(row["context"] + row["policy"]) | {
        u for group in row["evidence"] for u in group
    }


def union(groups):
    return set().union(*groups)


def excerpt(doc):
    # Only a diagnostic. Remove all generated line-range labels, preserving whitespace.
    return re.sub(r"^L[0-9]+-[0-9]+\n", "", doc["text"], flags=re.M)


def audit(period, inputs, results, hashes):
    stages = [index(data) for data in inputs]
    paths = {u: p for _, mapping, _ in stages for u, p in mapping.items()}
    docs = {u: d for _, _, mapping in stages for u, d in mapping.items()}
    check(len(paths) == sum(len(mapping) for _, mapping, _ in stages), "reused ID")
    events = results[-1]["state"]["events"]
    rows = []
    archive = set()
    for i, result in enumerate(results, 1):
        state = result["state"]
        check(result["stage"] == i and result["method"] == "G3", "wrong result")
        check(state["events"] == events[:i] and events[i - 1]["period"] == i,
              "history changed")
        archive.update(stages[i - 1][1])
        check(len(state["archive"]) == len(archive) and
              {d["id"]: d for d in state["archive"]} == {u: docs[u] for u in archive},
              "history differs from original inputs")
        items = events[i - 1]["items"]
        links = {r["key"]: refs(r) for r in items}
        check(len(links) == len(items) and union(links.values()) == set(result["final"]["ids"])
              and union(links.values()) <= archive, "invalid reference history")
        rows.append(links)
    check(len(events) == len(rows) == period - 1, "wrong cutoff")
    previous = union(rows[-1].values())
    old, new = stages[-2][0], stages[-1][0]
    common = old.keys() & new.keys()
    changed = {p for p in common if docs[old[p]]["text"].encode("utf-8") !=
               docs[new[p]]["text"].encode("utf-8")}
    # Evaluate each historical item against the full set of changed families.
    # Then expand matching keys over all historical events exactly once.
    all_refs = union(union(r.values()) for r in rows)
    seeds = {u for u in all_refs if paths[u] in changed}
    touched = {k for r in rows for k, ids in r.items() if ids & seeds}
    watch = union(ids for r in rows for k, ids in r.items() if k in touched)
    extra = watch - previous
    # A stricter control never pools a key across periods.
    local = union(ids for r in rows for ids in r.values() if ids & seeds)
    check(seeds <= local <= watch <= all_refs, "invalid expansion")

    def history(keys):
        return {f"T{i}": {k: sorted(r[k]) for k in sorted(keys & r.keys())}
                for i, r in enumerate(rows, 1)}

    triggers = {}
    for path in sorted(changed):
        matches = {u for u in seeds if paths[u] == path}
        hits = {f"T{i}": {k: sorted(ids & matches) for k, ids in r.items() if ids & matches}
                for i, r in enumerate(rows, 1)}
        keys = union(set(hit) for hit in hits.values())
        marginal = union(r.get(k, set()) for r in rows for k in keys) - previous
        triggers[path] = {
            "full_pair": [old[path], new[path]], "cited_versions": sorted(matches),
            "hits": hits, "keys": sorted(keys),
            "extra_same_path": sorted(marginal & matches),
            # Some other paths are themselves triggers. Do not add these lists together.
            "extra_other_paths": sorted(marginal - matches),
        }
    check(union(set(t["keys"]) for t in triggers.values()) == touched, "trigger mismatch")
    details = {}
    current = {d["id"] for d in inputs[-1]["docs"]}
    for u in sorted(extra):
        details[u] = {
            "path": paths[u],
            "source": next(data["meta"][u]["src"] for data in inputs if u in data["meta"]),
            "keys": sorted({k for r in rows for k in touched if u in r.get(k, set())}),
            "trigger_itself": u in seeds,
            "same_text_in_previous": sorted(v for v in previous if docs[u]["text"] == docs[v]["text"]),
            "same_body_in_previous": sorted(v for v in previous if excerpt(docs[u]) == excerpt(docs[v])),
            "same_body_in_incoming_excerpts": sorted(v for v in current if excerpt(docs[u]) == excerpt(docs[v])),
        }
    profiles = {k: {f"T{i}": sorted({paths[u] for u in r[k]})
                    for i, r in enumerate(rows, 1) if k in r}
                for k in union(set(r) for r in rows)}
    return {
        "previous": sorted(previous), "changed_paths": sorted(changed),
        "touched": sorted(touched), "extra": sorted(extra),
        "new_paths_excluded": sorted(new.keys() - old.keys()),
        "removed_paths_excluded": sorted(old.keys() - new.keys()),
        "unchanged_paths": sorted(common - changed),
        "triggers": triggers, "trigger_ids": sorted(seeds),
        "touched_history": history(touched), "watch": sorted(watch),
        "extra_trigger_ids": sorted(extra & seeds), "extra_nontrigger_ids": sorted(extra - seeds),
        "extra_detail": details,
        "alignment": {
            "path_profiles": profiles,
            "reused_keys_with_different_paths": sorted(
                k for k, profile in profiles.items() if len(set(map(tuple, profile.values()))) > 1),
            "extra_without_cross_period_key_join": sorted(local - previous),
            "extra_only_from_cross_period_key_join": sorted(extra - local),
            "caution": "数字编号没有语义标签。路径集合相同不能证明同一事项，变化也不能证明错配。"
        },
        "interpretation": (
            "每个触发路径的 other_paths 可能也是其他触发路径。全局先合并再扣除全部触发旧件。"
            "正文比对只去掉摘录的 L起-止 行号标记，不改变触发与去重。路径或编号不能证明信息增量。"
        ),
        "source_sha256": hashes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="create once, never overwrite")
    args = parser.parse_args()
    files = {p: (BASE / p).read_bytes() for p in (*INPUTS, *STATES, SOURCE)}
    output = {}
    for n in (2, 3):
        sources = (*INPUTS[:n], *STATES[:n-1], SOURCE)
        hashes = {p: hashlib.sha256(files[p]).hexdigest() for p in sources}
        output[f"T{n}"] = audit(n, [json.loads(files[p]) for p in INPUTS[:n]],
                                [json.loads(files[p]) for p in STATES[:n-1]], hashes)
    encoded = (json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if args.build:
        with OUTPUT.open("xb") as out:
            out.write(encoded)
    if OUTPUT.read_bytes() != encoded:
        raise SystemExit("independent.json differs from offline reconstruction")
    for period, entry in output.items():
        print(period, "verified", {k: len(entry[k]) for k in
              ("previous", "changed_paths", "trigger_ids", "touched", "extra", "extra_nontrigger_ids")})


if __name__ == "__main__":
    main()
