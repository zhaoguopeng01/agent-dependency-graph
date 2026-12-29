"""Recompute an offline reference from the archived Django originals only."""
import argparse
from collections import Counter
from hashlib import sha1, sha256
from itertools import product
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUTPUT = HERE / "oracle.json"
REPO = "https://github.com/django/django"
STAGES = (
    (1, "C_P2_Django_v1", "4.2"),
    (2, "C_P2_Django_v1", "5.0"),
    (3, "C_P2_Django_T3_v1", "5.1"),
)


def check(condition, detail):
    if not condition:
        raise ValueError(f"Archive or input mismatch: {detail}")


def git_id(kind, data):
    return sha1(f"{kind} {len(data)}\0".encode("ascii") + data).hexdigest()


def originals(folder, manifest, tag):
    """Verify the local provenance records and the bytes of each listed document."""
    commit = (folder / "provenance/commit.git-object").read_bytes()
    release = (folder / "provenance/tag.git-object").read_bytes()
    revision = git_id("commit", commit)
    check(manifest["repository"] == REPO and manifest["commit"] == revision, folder)
    check(manifest["tag_object"] == git_id("tag", release), tag)
    check(release.splitlines()[:3] == [
        f"object {revision}".encode(), b"type commit", f"tag {tag}".encode()
    ], tag)
    files = {}
    for entry in manifest["files"]:
        path = entry["path"]
        check(path not in files and re.fullmatch(r"docs/(?:[\w-]+/)*[\w.-]+\.txt", path), path)
        check(entry["url"] == f"{REPO}/blob/{revision}/{path}", path)
        body = (folder / path).read_bytes()
        check(len(body) == entry["bytes"] and len(body.splitlines()) == entry["lines"], path)
        check(sha256(body).hexdigest() == entry["sha256"], path)
        check(git_id("blob", body) == entry["git_blob"], path)
        files[path] = body
    check(set(files) == {p.relative_to(folder).as_posix()
                         for p in (folder / "docs").rglob("*") if p.is_file()}, folder)
    return files


def inspect_excerpt(key, data, original):
    """Validate every interval by its line count. Never strip whitespace."""
    lines = original.splitlines(keepends=True)
    previous = total = intervals = 0
    position = 0
    payload = []
    while position < len(data):
        marker = re.compile(rb"L([1-9][0-9]*)-([1-9][0-9]*)\n").match(data, position)
        check(marker, (key, position))
        first, last = map(int, marker.groups())
        check(previous < first <= last <= len(lines), (key, first, last))
        expected = b"".join(lines[first - 1:last])
        position = marker.end()
        check(data.startswith(expected, position), (key, first, last))
        end = position + len(expected)
        # Some disjoint excerpts contain one additional LF before the next
        # locator. Keep it in the equality comparison, even for adjacent ranges.
        if data.startswith(b"\nL", end):
            end += 1
        payload.append(data[position:end])
        position = end
        previous = last
        total += last - first + 1
        intervals += 1
    check(intervals, key)
    return total == len(lines), b"".join(payload), intervals


def collect(stage, directory, tag, docs, raw):
    name = f"T{stage}"
    folder = ROOT / directory / "sources" / name
    input_bytes = (ROOT / directory / "inputs" / f"{name}.json").read_bytes()
    manifest_bytes = (folder / "manifest.json").read_bytes()
    dataset, manifest = map(json.loads, (input_bytes, manifest_bytes))
    check((manifest["stage"], manifest["tag"], manifest["cutoff"]) ==
          (name, tag, dataset["date"]), name)
    files = originals(folder, manifest, tag)
    meta = dataset["meta"]
    identifiers = [row["id"] for field in ("raw", "docs") for row in dataset[field]]
    check(len(identifiers) == len(meta) and set(identifiers) == set(meta), name)
    by_path = {}
    for row in dataset["raw"]:
        key = row["id"]
        path = meta[key]["loc"]
        check(re.fullmatch(f"{stage}F[0-9]{{2}}", key) and path not in by_path, key)
        check(meta[key]["tag"] == tag and meta[key]["src"] == key, key)
        check(row["file"] == f"{tag}/{path}" and row["text"].encode() == files[path], key)
        by_path[path] = key
        raw[key] = (name, path, files[path])
    check(set(by_path) == set(files), name)

    n_ranges = n_full = 0
    for row in dataset["docs"]:
        key = row["id"]
        path = meta[key]["loc"]
        source_id = by_path[path]
        match = re.fullmatch(f"{stage}D([0-9]{{2}})([a-z])", key)
        check(match and source_id == f"{stage}F{match[1]}", key)
        fragment = ord(match[2]) - ord("a") + 1
        check(row["file"] == f"{tag}/{path}#{fragment}", key)
        check(meta[key]["tag"] == tag and meta[key]["src"] == source_id, key)
        check(meta[key]["date"] == meta[source_id]["date"], key)
        whole, content, count = inspect_excerpt(key, row["text"].encode(), files[path])
        docs[key] = (name, path, files[path], whole, content)
        n_ranges += count
        n_full += int(whole and content == files[path])
    return {
        "tag": tag, "commit": manifest["commit"], "D": len(dataset["docs"]),
        "F": len(files), "ranges": n_ranges, "full_exact": n_full,
        "input_sha256": sha256(input_bytes).hexdigest(),
        "manifest_sha256": sha256(manifest_bytes).hexdigest(),
    }


def reference():
    docs, raw = {}, {}
    stages = {f"T{i}": collect(i, root, tag, docs, raw) for i, root, tag in STAGES}
    pairs = []
    counts = Counter()
    cross = Counter()
    for d, f in product(sorted(docs), sorted(raw)):
        ds, dp, original, whole, body = docs[d]
        fs, fp, target = raw[f]
        if dp != fp:
            counts["different_path"] += 1
        elif ds != fs:
            counts["other_snapshot_same_path"] += 1
            cross["same_original_bytes" if original == target else "different_original_bytes"] += 1
            cross["same_D_body_as_F" if body == target else "different_D_body_from_F"] += 1
        elif not whole:
            counts["same_original_partial"] += 1
        elif body != target:
            counts["same_original_full_bytes_differ"] += 1
        else:
            counts["same_original_full_exact"] += 1
            pairs.append([d, f])
    check(sum(counts.values()) == len(docs) * len(raw), "pair coverage")
    check(len(pairs) == sum(stage["full_exact"] for stage in stages.values()), "positive coverage")
    return {
        "rule": "同一归档快照、同一原件路径，D 的定位范围顺序无重叠且覆盖全部行，仅去定位行后与 F 逐字节相同。未列出的 D×F 均为负例。",
        "scope": "只核对本地归档与输入的一致性。跨快照同路径分别统计原件之间及 D 去定位行后与 F 之间的字节比较。",
        "stages": stages, "D": len(docs), "F": len(raw), "total": sum(counts.values()),
        "counts": dict(counts), "cross_snapshot_same_path": dict(cross), "pairs": pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="create oracle.json once")
    args = parser.parse_args()
    result = reference()
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    if args.build:
        with OUTPUT.open("xb") as handle:
            handle.write(encoded)
    check(OUTPUT.read_bytes() == encoded, OUTPUT)
    print("OK", result["total"], result["counts"], result["cross_snapshot_same_path"])


if __name__ == "__main__":
    main()
