"""Offline acceptance check for batch B. Python 3.10+, no imports from the collector.

Run with python3 -B checks/source_check.py. Any inconsistency raises an error.
A prior receipt is compared byte-for-byte. No archive member is executed or unpacked.
"""
import configparser
import hashlib
import io
import json
import re
import tarfile
import unicodedata
from datetime import datetime, timezone
from email.parser import BytesHeaderParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
DATA = BASE / "data"
PACKAGES = {"P1": "pandas", "P2": "pillow", "P3": "pydantic"}
START = datetime(2024, 1, 1, tzinfo=timezone.utc)
INPUTS = {}


def check(ok, *details):
    if not ok:
        raise ValueError(details)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    out = {}
    for k, v in pairs:
        check(k not in out, "duplicate key", k)
        out[k] = v
    return out


def read(path):
    check(not path.is_symlink() and BASE in path.resolve().parents, "bad input path", path)
    raw = path.read_bytes()
    INPUTS[path.relative_to(BASE).as_posix()] = sha(raw)
    return raw


def load(path):
    return json.loads(read(path), object_pairs_hook=unique)


def utc(text):
    check(text.endswith("Z"), "expected UTC", text)
    return datetime.fromisoformat(text[:-1] + "+00:00")


def roster(project, meta):
    """Use actual datetime ordering and recompute the entire inclusive sdist interval."""
    pkg = PACKAGES[project]
    path = DATA / (pkg + ".json")
    registry = load(path)
    check(registry["info"]["name"].lower() == pkg, project, "package name")
    releases = []
    for version, files in registry["releases"].items():
        if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            for f in files:
                if f["packagetype"] == "sdist":
                    releases.append((utc(f["upload_time_iso_8601"]), version, f))
    releases.sort(key=lambda entry: entry[0])
    features = [(t, v, f) for t, v, f in releases if v.split(".")[-1] == "0" and not f["yanked"]]
    previous = max(t for t, _, _ in features if t < START)
    nodes = [r for r in features if r[0] >= START][:2]
    check(len(nodes) == 2 and nodes[0][0] < nodes[1][0], project, "feature windows")
    rows = []
    seen = set()
    last = None
    for t, version, f in releases:
        if not previous <= t <= nodes[-1][0]:
            continue
        check((last is None or t > last) and version not in seen, project, "duplicate or tied", version)
        last = t
        seen.add(version)
        name = f["filename"]
        digest = f["digests"]["blake2b_256"]
        check(f["yanked"] is False and name.lower() == f"{pkg}-{version}.tar.gz"
              and f["upload_time"] == t.strftime("%Y-%m-%dT%H:%M:%S")
              and f["url"] == f"https://files.pythonhosted.org/packages/{digest[:2]}/{digest[2:4]}/{digest[4:]}/{name}",
              project, version, "PyPI file metadata")
        raw = read(DATA / project / name)
        check(len(raw) == f["size"] and sha(raw) == f["digests"]["sha256"]
              and hashlib.blake2b(raw, digest_size=32).hexdigest() == digest, project, version, "sdist digest")
        rows.append(dict(v=version, utc=f["upload_time_iso_8601"], bytes=len(raw), name=name, url=f["url"],
                         sha=sha(raw), yanked=False, stage=1 + int(t > nodes[0][0])))
    expected = dict(package=pkg, registry=f"https://pypi.org/pypi/{pkg}/json",
                    registry_sha=INPUTS[f"data/{pkg}.json"], rows=rows,
                    time=[r[2]["upload_time_iso_8601"] for r in nodes], window=[r[1] for r in nodes])
    check(meta == expected, project, "selection differs from PyPI snapshots", expected["window"])
    check({a.name for a in (DATA / project).glob("*.tar.gz")} == {r["name"] for r in rows},
          project, "sdist filenames")
    return rows


def normalized(path):
    return unicodedata.normalize("NFC", path).casefold()


def archive(path, root, digest, cutoff, timestamp=None):
    """Stream regular files, keeping raw bytes only for the current version."""
    raw = read(path)
    check(sha(raw) == digest, path, "archive digest")
    contents, seen, times = {}, set(), set()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|gz") as tar:
        for m in tar:
            parts = m.name.split("/")
            check(parts[0] == root and not set(parts) & {"", ".", ".."} and "\\" not in m.name
                  and not any(ord(c) < 32 for c in m.name) and normalized(m.name) not in seen,
                  path, "unsafe or duplicate path", m.name)
            seen.add(normalized(m.name))
            if m.isdir():
                continue
            check(m.isfile() and len(parts) > 1 and 0 <= m.mtime <= cutoff
                  and (timestamp is None or timestamp == m.mtime), path, m.name, "type or time")
            times.add(m.mtime)
            body = tar.extractfile(m).read()
            check(len(body) == m.size, path, m.name, "truncated member")
            contents["/".join(parts[1:])] = body
        comment = tar.pax_headers.get("comment")
    check(contents, path, "empty archive")
    return contents, times, comment


def check_export(source, exported, commit, stamp, version):
    """Only the three Git format substitutions are allowed in pandas/_version.py."""
    if version == "2.3.0":
        # The sdist already expanded all three variables in this version.
        old = b'git_refnames = " (HEAD, tag: v2.3.0, origin/2.3.x)"'
        new = b'git_refnames = " (tag: v2.3.0)"'
        check(source.count(old) == 1 and source.replace(old, new) == exported, version, "refname metadata")
    expected = source
    for token, var in [(b"%d", "git_refnames"), (b"%H", "git_full"), (b"%ci", "git_date")]:
        marker = b"$Format:" + token + b"$"
        values = re.findall(rb'^\s*' + var.encode() + rb' = "([^"\n]*)"$', exported, re.M)
        check(len(values) == 1 and source.count(marker) == int(version != "2.3.0"), version, var)
        value = values[0].decode()
        if var == "git_full":
            check(value == commit, version, var)
        elif var == "git_date":
            check(datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z").timestamp() == stamp, version, var)
        else:
            check(not value or value.startswith(" (tag: v" + version) and value.endswith(")"), version, var)
        expected = expected.replace(marker, values[0])
    if version != "2.3.0":
        check(expected == exported, version, "unexpected export difference")


def cfg(raw):
    parser = configparser.RawConfigParser()
    parser.read_string(raw.decode())
    return {name: dict(parser[name]) for name in parser}


def supplement(project, row, src, record, git):
    version, pkg = row["v"], PACKAGES[project]
    cutoff = utc(row["utc"]).timestamp()
    is_pd = project == "P1"
    scope = "doc/" if is_pd else "docs/"
    check(not any(p.startswith(scope) for p in src), version, "supplement would overlap")
    if is_pd:
        revs = re.findall(rb'''__git_version__\s*=\s*["']([0-9a-f]{40})["']''', src["_version_meson.py"])
        check(len(revs) == 1 and version.encode() in src["_version_meson.py"], version, "meson revision")
        rev = revs[0].decode()
        repo, target, root = "pandas-dev/pandas", rev, f"pandas-{rev}"
    else:
        repo, target, root = "pydantic/pydantic", "refs/tags/v" + version, f"pydantic-{version}"
    path = DATA / (project + "docs") / (version + ".tar.gz")
    gh, times, commit = archive(path, root, record["sha"], cutoff)
    check(len(times) == 1 and re.fullmatch("[a-f0-9]{40}", commit or ""), path, "archive time or commit")
    stamp = next(iter(times))
    py = {k for k in src if k.startswith(pkg + "/") and k.endswith(".py")}
    check(py and py == {k for k in gh if k.startswith(pkg + "/") and k.endswith(".py")}, path, "python files")
    shared = src.keys() & gh.keys()
    changed = {k for k in shared if gh[k] != src[k]}
    docs = {k: v for k, v in gh.items() if k.startswith(scope)}
    expected = dict(v=version, url=f"https://codeload.github.com/{repo}/tar.gz/{target}", commit=commit,
                    sha=sha(path.read_bytes()), files=len(docs), scope=scope,
                    git_stamp=datetime.fromtimestamp(stamp, timezone.utc).isoformat(), sdist_py=len(py),
                    matched_py=len(py - changed), different=sorted(py & changed))
    check(record == expected, project, version, "supplement metadata")
    note = dict(commit=commit, git_stamp=expected["git_stamp"], github_sha256=expected["sha"],
                github_docs=len(docs), shared_files=len(shared), differences=sorted(changed),
                matched_package_py=expected["matched_py"], source_only=sorted(src.keys() - gh.keys()))
    if is_pd:
        check(commit == rev == git["commit"] and git["stamp"] == stamp and not docs
              and changed == {"pandas/_version.py"} and src.keys() - gh.keys() == {"PKG-INFO", "_version_meson.py"},
              path, "pandas Git metadata")
        check_export(src["pandas/_version.py"], gh["pandas/_version.py"], commit, stamp, version)
        docs, _, _ = archive(DATA / "P1git" / (version + ".tar.gz"), f"pandas-{version}", git["sha"], cutoff, stamp)
        check(docs.keys() == git["docs"].keys() and all(k.startswith(scope) for k in docs), path, "doc/ inventory")
        for name, raw in docs.items():
            oid = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            check(oid == git["docs"][name], version, name, "Git blob")
        note.update(git_doc_sha256=git["sha"], verified_blobs=len(docs),
                    export_difference="refnames only" if version == "2.3.0" else "three format placeholders")
    else:
        check(docs and not py & changed and all(k == "PKG-INFO" or k.startswith("pydantic.egg-info/")
                                               for k in src.keys() - gh.keys()), path, "pydantic Git metadata")
        if version in ("1.10.14", "1.10.15"):
            check(changed == {"setup.cfg"} and cfg(src["setup.cfg"]) == {
                **cfg(gh["setup.cfg"]), "egg_info": {"tag_build": "", "tag_date": "0"}}, path, "setup.cfg")
            note["cfg_difference"] = "Existing options match. The sdist adds [egg_info] tag_build='' and tag_date=0."
        else:
            check(not changed, path, "shared Pydantic content")
    return docs, note


def text_of(raw):
    if b"\0" not in raw:
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
    return None


def inventory(items):
    # Each item is (project/version/path, SHA-256, is_text, size).
    entries = sorted(items)
    check(len(entries) == len({normalized(e[0]) for e in entries}), "duplicate published paths")
    plain = [e for e in entries if e[2]]

    def digest(seq):
        return sha("".join(f"{k}\t{h}\n" for k, h, _, _ in seq).encode())
    return dict(files=len(entries), text=len(plain), binary=len(entries) - len(plain),
                empty=sum(e[3] == 0 for e in plain), files_sha256=digest(entries), text_sha256=digest(plain))


def reference_specs(project, meta):
    key = load(BASE / "cases" / project / "key.json")
    read(BASE / "cases" / project / "委托.md")
    available = {r["v"]: r for r in meta["rows"]}
    check(key and len({item["id"] for item in key}) == len(key), project, "key ids")
    refs = []
    for item in key:
        for stage in (1, 2):
            citations = item[f"t{stage}"]["refs"]
            check(citations and len(set(citations)) == len(citations), project, item["id"], stage, "refs")
            for ref in citations:
                m = re.fullmatch(r"([0-9]+\.[0-9]+\.[0-9]+)/([^:]+):([1-9][0-9]*)-([1-9][0-9]*)", ref)
                check(m and m[1] in available, project, ref, "unknown reference")
                origin = available[m[1]]
                check(origin["stage"] <= stage and utc(origin["utc"]) <= utc(meta["time"][stage - 1]),
                      project, ref, "future reference")
                refs.append(dict(item=item["id"], stage=stage, ref=ref, available_since=origin["stage"]))
    return len(key), refs


def audit(project, meta, extra, git):
    rows = roster(project, meta)
    nkeys, refs = reference_specs(project, meta)
    if extra:
        versions = [r["v"] for r in rows]
        check([r["v"] for r in extra] == versions, project, "supplement order")
        for folder in ([project + "docs", "P1git"] if project == "P1" else [project + "docs"]):
            check({f.name for f in (DATA / folder).glob("*.tar.gz")} == {v + ".tar.gz" for v in versions},
                  folder, "archive inventory")
        if project == "P1":
            check(set(git) == set(versions), project, "gitdoc versions")
    versions, files, first = [], [], []
    for i, row in enumerate(rows):
        v, name, cutoff = row["v"], row["name"], utc(row["utc"]).timestamp()
        src, _, _ = archive(DATA / project / name, name.removesuffix(".tar.gz"), row["sha"], cutoff)
        pkginfo = BytesHeaderParser().parsebytes(src["PKG-INFO"])
        check(pkginfo["Name"].lower() == PACKAGES[project] and pkginfo["Version"] == v and src["LICENSE"],
              project, v, "PKG-INFO or LICENSE")
        info = dict(v=v, stage=row["stage"], utc=row["utc"], sdist_sha256=row["sha"], sdist_files=len(src),
                    license_sha256=sha(src["LICENSE"]))
        docs = {}
        if extra:
            docs, info["supplement"] = supplement(project, row, src, extra[i], git.get(v))
            check(not src.keys() & docs.keys(), project, v, "duplicate paths across sources")
        merged = {**src, **docs}
        info["doc_files"] = sum(k.startswith(("doc/", "docs/")) for k in merged)
        check(info["doc_files"] > 0, project, v, "no documentation")
        entries = [(f"{project}/{v}/{k}", sha(body), text_of(body) is not None, len(body))
                   for k, body in merged.items()]
        info.update(inventory(entries))
        files.extend(entries)
        if row["stage"] == 1:
            first.extend(entries)
        for ref in refs:
            if not ref["ref"].startswith(v + "/"):
                continue
            path, span = ref["ref"].split("/", 1)[1].rsplit(":", 1)
            start, end = map(int, span.split("-"))
            check(path in merged, project, ref, "missing file")
            text = text_of(merged[path])
            check(text is not None, project, ref, "binary reference")
            lines = text.splitlines()
            selected = "\n".join(lines[start - 1:end])
            check(1 <= start <= end <= len(lines) and selected.strip(), project, ref, "empty or invalid range")
            ref.update(source=("P1git" if project == "P1" else "P3docs") if path in docs else "sdist",
                       file_lines=len(lines), file_sha256=sha(merged[path]), span_sha256=sha(selected.encode()))
        versions.append(info)
    check(all("span_sha256" in r for r in refs), project, "unverified reference")
    return dict(package=meta["package"], window=meta["window"], cutoff_utc=meta["time"], items=nkeys,
                ref_count=len(refs), distinct_refs=len({r["ref"] for r in refs}), refs=refs,
                versions=versions, t1=inventory(first), t2=inventory(files)), files


def main():
    read(Path(__file__).resolve())
    read(BASE / "取样约定.md")
    meta = load(DATA / "selection.json")
    extra = load(DATA / "supplement.json")
    git = unique((r["v"], r) for r in load(DATA / "gitdocs.json"))
    check(meta.keys() == PACKAGES.keys() and extra.keys() == {"P1", "P3"}, "projects")
    projects, files = {}, []
    for project in PACKAGES:
        result, entries = audit(project, meta[project], extra.get(project), git)
        projects[project] = result
        files.extend(entries)
    releases = [r for p in projects.values() for r in p["versions"]]
    check(len(releases) == 25, "unexpected sdist count")
    total = dict(**inventory(files), sdists=len(releases), supplemental_archives=sum("supplement" in r for r in releases),
                 git_doc_archives=len(git), git_blobs=sum(len(g["docs"]) for g in git.values()),
                 items=sum(p["items"] for p in projects.values()), refs=sum(p["ref_count"] for p in projects.values()))
    report = dict(status="pass", inputs_sha256=INPUTS, projects=projects, total=total,
                  rules=[
                      "UTC sdist upload cutoff, inclusive. t2 contains t1. Supplements inherit the sdist availability.",
                      "P1 full sdist + same-revision doc/ from P1git. P2 full sdist. P3 full sdist + tag docs/.",
                      "Text = regular UTF-8 file without NUL, including empty files. Other regular files count as binary.",
                      "Inventory SHA-256: UTF-8 sorted project/version/path, TAB, raw-file SHA-256, LF per member.",
                      "Refs use one-based inclusive str.splitlines() and span SHA-256 uses LF joins with no extra LF.",
                  ],
                  limits=[
                      "Offline verification against the saved registry, archives and Git manifest. No remote authenticity check.",
                      "P1 original Git commit/tree objects are absent. Each doc blob is matched to the saved listing.",
                      "P3 tag-to-commit identification uses the saved archive metadata and matching package source.",
                      "References checked for path, line range and time. No evaluation of answers or execution of upstream code.",
                  ])
    raw = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    path = HERE / "source_receipt.json"
    if path.exists():
        check(path.read_bytes() == raw, "existing receipt differs from current inputs")
    else:
        with path.open("xb") as f:
            f.write(raw)
    print(json.dumps(total, sort_keys=True), "receipt_sha256", sha(raw))


if __name__ == "__main__":
    main()
