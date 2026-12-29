"""Verify Git ancestry of pandas doc/ entries offline, with the Python standard library.

python3 -B checks/git_proof.py                      # read and verify only
python3 -B checks/git_proof.py --capture /path/p.git  # initial capture from a local bare repo

Only --capture uses Git. The gzipped JSON stores raw Git objects in base64, not
their parsed author fields. No blob contents, parent commits or sibling trees are
exported. The existing source_check.py independently checks the listed blob IDs
against each archived file and the commit IDs against the pandas sdists.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "data" / "gitdocs.json"
MANIFEST_SHA = "a7929d0118278cf8defd38a6dbb7e00f6d1d5c7a3c9edbb225ea4dc173f55fb2"
PROOF = HERE / "git_trees.json.gz"


def check(ok, *message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def entries(raw):
    """Parse Git's binary tree format, checking directory-aware byte ordering."""
    pos, previous, members = 0, b"", {}
    while pos < len(raw):
        end = raw.index(b"\0", pos)
        mode, name = raw[pos:end].split(b" ", 1)
        oid = raw[end + 1:end + 21]
        pos = end + 21
        check(mode in {b"40000", b"100644", b"100755", b"120000", b"160000"} and
              name not in (b"", b".", b"..") and b"/" not in name and name not in members
              and len(oid) == 20, "malformed or duplicate tree entry")
        key = name + (b"/" if mode == b"40000" else b"")
        check(previous < key, "out of order tree")
        previous = key
        members[name] = mode, oid.hex()
    return members


def trace(manifest, objects, proc=None):
    visited = set()

    def get(kind, oid):
        check(re.fullmatch("[a-f0-9]{40}", oid), "invalid Git id")
        if proc is not None and oid not in objects:
            proc.stdin.write(oid.encode() + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            check(len(header) == 3 and header[:2] == [oid.encode(), kind.encode()], "missing Git object", oid)
            body = proc.stdout.read(int(header[2]))
            check(len(body) == int(header[2]) and proc.stdout.read(1) == b"\n", "truncated Git object", oid)
            objects[oid] = [kind, base64.b64encode(body).decode("ascii")]
        check(oid in objects and objects[oid][0] == kind, "object type or presence", oid)
        if oid not in visited:
            raw = base64.b64decode(objects[oid][1], validate=True)
            framed = f"{kind} {len(raw)}\0".encode() + raw
            check(hashlib.sha1(framed).hexdigest() == oid, "object id mismatch", oid)
            visited.add(oid)
        return base64.b64decode(objects[oid][1], validate=True)

    counts = {}
    for row in manifest:
        version = row["v"]
        header, separator, _ = get("commit", row["commit"]).partition(b"\n\n")
        roots = re.findall(rb"^tree ([0-9a-f]{40})$", header, re.M)
        times = re.findall(rb"^committer [^\n]* ([0-9]+) [+-][0-9]{4}$", header, re.M)
        check(separator and len(roots) == 1 and len(times) == 1 and int(times[0]) == row["stamp"],
              "commit metadata", version)
        root = entries(get("tree", roots[0].decode()))
        check(b"doc" in root and root[b"doc"][0] == b"40000", "doc/ absent", version)
        pending, found = [(b"doc", root[b"doc"][1])], {}
        while pending:
            prefix, tree_id = pending.pop()
            for name, (mode, oid) in entries(get("tree", tree_id)).items():
                path = prefix + b"/" + name
                if mode == b"40000":
                    pending.append((path, oid))
                else:
                    key = path.decode("utf-8")
                    check(mode in (b"100644", b"100755") and key not in found, "unexpected doc entry", version, key)
                    found[key] = oid
        check(found == row["docs"], "doc/ listing differs", version)
        counts[version] = len(found)
    check(visited == objects.keys(), "unreferenced object in proof")
    check(len(counts) == len(manifest) == 10 and sum(counts.values()) == 3381, "coverage")
    return dict(versions=counts, commits=len(counts), unique_trees=len(objects) - len(counts),
                blob_entries=sum(counts.values()), unique_blobs=len({o for row in manifest for o in row["docs"].values()}))


def capture(repo, manifest):
    check(repo.is_dir(), "local bare repository required")
    cmd = ["git", "--no-lazy-fetch", "--no-replace-objects", "--git-dir=" + str(repo.resolve()),
           "cat-file", "--batch"]
    env = dict(PATH=os.environ["PATH"], GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    objects = {}
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as proc:
        trace(manifest, objects, proc)
        proc.stdin.close()
        check(not proc.stdout.read() and proc.wait() == 0, "incomplete git cat-file")
    payload = dict(format="git-sha1-raw-base64-v1", manifest_sha256=MANIFEST_SHA, objects=objects)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as stream:
        stream.write(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii"))
    if PROOF.exists():
        check(gzip.decompress(PROOF.read_bytes()) == gzip.decompress(buf.getvalue()), "capture differs")
    else:
        with PROOF.open("xb") as out:
            out.write(buf.getvalue())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="LOCAL_BARE_REPO")
    args = parser.parse_args()
    raw = MANIFEST.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == MANIFEST_SHA, "gitdocs.json has changed")
    manifest = json.loads(raw, object_pairs_hook=unique)
    if args.capture:
        capture(args.capture, manifest)
    archive = PROOF.read_bytes()
    proof = json.loads(gzip.decompress(archive), object_pairs_hook=unique)
    check(set(proof) == {"format", "manifest_sha256", "objects"} and proof["format"] == "git-sha1-raw-base64-v1"
          and proof["manifest_sha256"] == MANIFEST_SHA, "unexpected proof header")
    result = trace(manifest, proof["objects"])
    print(json.dumps(dict(status="pass", proof_sha256=hashlib.sha256(archive).hexdigest(), **result), sort_keys=True))


if __name__ == "__main__":
    main()
