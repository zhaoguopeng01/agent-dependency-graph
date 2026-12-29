"""Offline source check for the researcher. Does not read any agent output."""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "03_第二阶段"
CHECKPOINTS = ("2022-01", "2022-09", "2023-05", "2025-04", "2025-05")
FILES = {
    "tracks.tsv": "2f4e8533130945196e9c28510637e4968f8e347c5d998efb04d7ed55de793cb7",
    "meta/catalog.json": "7fbb4f7c28449bfb38ea9b62ee0685bf45dbcfe561ee0afef497779b09db7133",
    "tc39_files.json": "f92ce1a3fffe3330b7c726d72de45d27f4104be1c61bc5fb4ef9188220320e76",
}
MARKS = {
    "N202110_oct-26": [582, 583],
    "N202112_dec-14": [778, 780, 781],
    "N202201_jan-24": [557, 571, 573],
    "N202201_jan-25": [27, 36, 40, 42, 50, 58, 60, 128, 130],
    "N202209_sep-14": [444, 454, 458, 460],
    "N202305_may-15": [234, 239, 272, 276],
    "G202305": [104],
    "N202307_july-12": [1456, 1458],
    "N202404_april-08": [277, 282],
    "N202504_april-14": [341, 345, 347, 361, 365],
    "N202505_may-28": [1059, 1065, 1067, 1071, 1093, 1105],
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inspect(through, show):
    for path, expected in FILES.items():
        check(sha256((ROOT / path).read_bytes()).hexdigest() == expected, path)
    first = (ROOT / "tracks.tsv").read_text().splitlines()[0].split("\t")[:2]
    check(first == ["T01", "Array.fromAsync"], first)
    catalog = json.loads((ROOT / "meta/catalog.json").read_bytes())
    git = {repo.split("/")[-1] + "/" + path: (hash_id, size)
           for repo, path, hash_id, size in json.loads((ROOT / "tc39_files.json").read_bytes())}
    available = {key: row for key, row in catalog.items() if row["month"] <= through}
    versions = json.loads((HERE / "版本核对.json").read_bytes())
    origins = json.loads((ROOT / "sources.json").read_bytes())["tc39"]
    for repo, commit in versions["repositories"].items():
        check(origins[repo] == commit, repo)
    fixed = {r["repo"] + "/" + r["file"]: r for r in versions["sources"]}
    check(len(fixed) == len(MARKS), "核验原件与目录数不同")
    for key, row in available.items():
        data = (ROOT / "sources" / row["path"]).read_bytes()
        git_id = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        check((git_id, len(data)) == git[row["path"]] == (row["git"], row["bytes"]), key)
    print(through, len(available), "份原件通过校验", sum(r["bytes"] for r in available.values()), "字节")
    for key, numbers in MARKS.items():
        if catalog[key]["month"] > through:
            continue
        path = ROOT / "sources" / available[key]["path"]
        stamp = fixed[available[key]["path"]]
        check(stamp["blob"] == available[key]["git"] and stamp["match_remote_excerpt"] and
              stamp["match_git_blob"], key)
        check(stamp["lines"][0] <= min(numbers) <= max(numbers) <= stamp["lines"][1], key)
        lines = path.read_text().split("\n")
        if show:
            print(path)
        for n in numbers:
            check(lines[n-1].strip(), f"{key} 第 {n} 行为空")
            if show:
                print(n, lines[n-1])
    memo = (HERE / "样例01_Array.fromAsync.md").read_text()
    for ref in re.findall(r"\]\(([^)]+)\)", memo):
        if ref.startswith("https://"):
            check(ref in {p["url"] for p in versions["external_pr_check_for_researcher_only"]}, ref)
            continue
        name, _, anchor = ref.partition("#L")
        path = (HERE / name).resolve()
        check(path.is_file(), ref)
        if anchor:
            check(any(int(anchor) in marks and path == ROOT / "sources" / catalog[key]["path"]
                      for key, marks in MARKS.items()), ref)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--through", choices=CHECKPOINTS)
    parser.add_argument("--show", action="store_true", help="打印指定时点内的原件行")
    args = parser.parse_args()
    for month in ([args.through] if args.through else CHECKPOINTS):
        inspect(month, args.show and (args.through or month == CHECKPOINTS[-1]))
