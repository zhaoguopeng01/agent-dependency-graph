"""Run python3 -B audit/guard.py [--build] on the independently verified archives.

Only the initial --build writes guard.json. Mutants and choices stay in memory.
These are diagnostic probes, not additional observations of the task.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from equivalence import Index


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def rejected(name, call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError(f"accepted invalid case: {name}")


def load():
    snapshots, hashes = [], {}
    for j in (1, 2, 3):
        home = BASE.parent / ("C_P2_Django_T3_v1" if j == 3 else "C_P2_Django_v1")
        root = home / "sources" / f"T{j}"
        inputs = (home / "inputs" / f"T{j}.json").read_bytes()
        manifest = (root / "manifest.json").read_bytes()
        snapshots.append((j, json.loads(inputs), json.loads(manifest), root))
        hashes[f"T{j}"] = dict(input_sha256=sha256(inputs).hexdigest(),
                               manifest_sha256=sha256(manifest).hexdigest())
    return snapshots, hashes


def visible_checks(index, rows):
    counts = Counter()
    for uid, row in rows.items():
        valid = rows["1F01" if uid != "1F01" else "2F01"]
        variants = {
            "unknown_id": dict(row, id="unknown"),
            "other_known_id": dict(row, id=valid["id"]),
            "file_suffix": dict(row, file=row["file"] + "#99"),
            "role": dict(row, role=row["role"] + " "),
            "body": dict(row, text=row["text"] + " "),
            "directory_without_text": {k: v for k, v in row.items() if k != "text"},
            "extra_field": dict(row, memo=""),
        }
        for name, altered in variants.items():
            rejected((uid, name), lambda: index.visible([altered]))
            counts[name] += 1
        rejected(uid, lambda: index.visible([row, deepcopy(row)]))
        counts["duplicate_visible_id"] += 1
    return dict(counts)


def snapshot_checks(snapshots):
    # Probe guardrails independently of the upstream archive signatures.
    refused, unpaired = Counter(), Counter()
    for snapshot in snapshots:
        j, b, _, _ = snapshot
        first, other = b["docs"][:2]
        uid = first["id"]
        fid = b["meta"][uid]["src"]
        second = b["meta"][other["id"]]["src"]
        for case in ("wrong_stage", "manifest_path_collision", "raw_id_collision",
                     "view_id_collision", "second_full_view", "wrong_source",
                     "wrong_location", "wrong_tag", "wrong_file", "wrong_role", "raw_byte"):
            _, data, manifest, _ = probe = deepcopy(snapshot)
            doc, meta = data["docs"][0], data["meta"][uid]
            if case == "wrong_stage":
                manifest["stage"] = "T99"
            elif case == "manifest_path_collision":
                manifest["files"].append(deepcopy(manifest["files"][0]))
            elif case == "raw_id_collision":
                data["raw"].append(deepcopy(data["raw"][0]))
            elif case == "view_id_collision":
                data["docs"].append(deepcopy(doc))
            elif case == "second_full_view":
                clone = dict(doc, id=f"{j}D99a")
                data["docs"].append(clone)
                data["meta"][clone["id"]] = deepcopy(meta)
            elif case == "wrong_source":
                meta["src"] = second
            elif case == "wrong_location":
                meta["loc"] = data["meta"][second]["loc"]
            elif case == "wrong_tag":
                meta["tag"] = "other"
            elif case == "wrong_file":
                doc["file"] = other["file"]
            elif case == "wrong_role":
                doc["role"] += " "
            else:
                data["raw"][0]["text"] += " "
            rejected((j, case), lambda: Index.from_verified([probe]))
            refused[case] += 1
        text = first["text"]
        header, _, body = text.partition("\n")
        for case, altered in {
            "wrong_start": header.replace("L1-", "L2-") + "\n" + body,
            "wrong_end": "L1-1\n" + body,
            "header_missing": body,
            "header_repeated": header + "\n" + text,
            "byte_missing": text[:-1],
            "byte_added": text + " ",
        }.items():
            _, data, _, _ = probe = deepcopy(snapshot)
            data["docs"][0]["text"] = altered
            index = Index.from_verified([probe])
            check(uid in index.seals and fid in index.seals and
                  uid not in index.aliases and fid not in index.aliases, (j, case))
            unpaired[case] += 1
    return dict(rejected=dict(refused), no_alias=dict(unpaired))


def scope_checks(index, snapshots, rows):
    bodies, partial, full = {}, {}, {}
    for _, data, _, root in snapshots:
        for source in data["raw"]:
            bodies[source["id"]] = source["text"].encode()
        for view in data["docs"]:
            uid = view["id"]
            meta = data["meta"][uid]
            raw = (root / meta["loc"]).read_bytes()
            header, sep, body = view["text"].encode().partition(b"\n")
            check(sep, uid)
            bodies[uid] = body
            exact = header == f"L1-{len(raw.splitlines())}".encode() and body == raw
            (full if exact else partial)[uid] = meta["src"]
    check((len(rows), len(full), len(partial)) == (164, 52, 36), "archive scope")
    seen = {uid: index.visible([row]) for uid, row in rows.items()}
    for uid in rows:
        check(index.lookup(uid, seen[uid]) == uid and index.lookup(uid, frozenset()) is None, uid)
    for uid, fid in full.items():
        both = index.visible([rows[uid], rows[fid]])
        for a, b in ((uid, fid), (fid, uid)):
            check(index.lookup(a, both) == a and index.lookup(a, seen[b]) == b, (a, b))
    for uid, fid in partial.items():
        check(index.lookup(uid, seen[fid]) is None and index.lookup(fid, seen[uid]) is None, uid)
    only_partial = index.visible([rows[uid] for uid in partial])
    for fid in set(partial.values()):
        check(index.lookup(fid, only_partial) is None, fid)
    same = [(a,b) for a,b in permutations(rows, 2) if a[0] != b[0] and bodies[a] == bodies[b]]
    check(len(same) == 172, "cross-stage identical body coverage")
    for a, b in same:
        check(index.lookup(a, seen[b]) is None, (a, b))
    return dict(records=len(rows), exact_pairs=len(full), partial_views=len(partial),
                partial_sources=len(set(partial.values())), identical_body_cross_stage_directed=len(same),
                cross_stage_example=list(same[0]))


def choices(index, rows):
    # Deliberately keep repeated references and an already-visible reference in one slot.
    raw, view, other = "3F01", "3D01a", "2F01"
    records = [rows[view], rows["1F01"]]
    good = dict(key="B", policy=[raw], context=[raw], evidence=[[raw, view, raw], [raw]], memo=raw)
    unchanged = dict(key="C", policy=["1F01"], context=[], evidence=[[view]])
    fixed = dict(key="B", policy=[view], context=[view], evidence=[[view, view, view], [view]], memo=raw)
    clean = dict(items=[good, unchanged], read=[raw, other])
    before = deepcopy((clean, records))
    out, audit = index.resolve(clean, records)
    check((clean, records) == before, "caller data mutated")
    check(out == dict(items=[fixed, unchanged], read=[raw, other]), "slot rewrite")
    check(audit["may_compile"] and not audit["blocks"] and not audit["held_keys"], "valid choice blocked")
    positions = [("policy", 0), ("context", 0), ("evidence[0]", 0), ("evidence[0]", 2), ("evidence[1]", 0)]
    check([(e["slot"], e["position"]) for e in audit["edits"]] == positions, "repeated reference")
    for e in audit["edits"]:
        check((e["key"], e["source"], e["original"], e["resolved"], e["proof"]["view"]) ==
              ("B", raw, raw, view, view), "edit provenance")
    again, log = index.resolve(out, records)
    check(again == out and not log["edits"] and log["may_compile"], "repeat resolution")
    bad = dict(key="A", policy=[other], context=[raw], evidence=[["3D99a", other]])
    mixed = dict(items=[bad, good, unchanged], read=[raw, other])
    before = deepcopy((mixed, records))
    result, trace = index.resolve(mixed, records)
    check((mixed, records) == before, "mixed case mutated")
    check(result == dict(items=[dict(bad, context=[view]), fixed, unchanged], read=[raw, other]), "lost group")
    check(not trace["may_compile"] and trace["held_keys"] == ["A"] and
          trace["intact_keys"] == ["B", "C"], "gate or unrelated keys")
    check(trace["edits"][1:] == audit["edits"] and trace["edits"][0]["key"] == "A", "mixed edits")
    check(trace["blocks"] == [
        dict(key="A", slot="policy", position=0, original=other, reason="unread"),
        dict(key="A", slot="evidence[0]", position=0, original="3D99a", reason="unknown"),
        dict(key="A", slot="evidence[0]", position=1, original=other, reason="unread"),
    ], "block provenance")
    invalid = {
        "duplicate_item_key": dict(read=[], items=[good, deepcopy(good)]),
        "empty_items": dict(read=[], items=[]),
        "missing_read": dict(items=[good]),
        "read_null": dict(read=[None], items=[good]),
        "read_not_array": dict(read=raw, items=[good]),
        "items_not_array": dict(read=[], items=good),
    }
    for name, kwargs in {
        "key_empty": dict(key=""),
        "key_blank": dict(key=" "),
        "policy_null": dict(policy=[None]),
        "context_blank": dict(context=[" "]),
        "evidence_null": dict(evidence=[[None]]),
        "evidence_integer": dict(evidence=[[0]]),
        "evidence_flat": dict(evidence=[raw]),
        "policy_not_array": dict(policy=raw),
        "context_not_array": dict(context=None),
    }.items():
        invalid[name] = dict(read=[], items=[dict(good, **kwargs)])
    for name, variant in invalid.items():
        rejected(name, lambda: index.resolve(variant, records))
    return dict(repeated_edits=len(audit["edits"]), stable_on_repeat=True, rejected=sorted(invalid),
                mixed={k:trace[k] for k in ("held_keys","intact_keys","blocks","may_compile")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    snapshots, hashes = load()
    index = Index.from_verified(snapshots)
    rows = {x["id"]: x for _, data, _, _ in snapshots for x in data["raw"] + data["docs"]}
    report = dict(scope="Offline diagnostics on verified archives and structured choices only",
                  hashes=hashes, verified=scope_checks(index, snapshots, rows),
                  visible_rejected=visible_checks(index, rows), mutants=snapshot_checks(snapshots),
                  references=choices(index, rows))
    encoded = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    target = Path(__file__).with_suffix(".json")
    if args.build:
        with target.open("xb") as output:
            output.write(encoded)
    check(target.read_bytes() == encoded, "guard.json differs from rerun")
    print("guard OK", report["verified"], "visible rejects", sum(report["visible_rejected"].values()))


if __name__ == "__main__":
    main()
