"""Read-only version and integrity check for the local checkouts and G copies."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parent

def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git(name, *args):
    return subprocess.check_output(["/usr/bin/git","-C",str(BASE/name),*args],
        env=dict(GIT_NO_LAZY_FETCH="1",GIT_TERMINAL_PROMPT="0",PATH="/usr/bin:/bin",
                 GIT_OPTIONAL_LOCKS="0",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null"),
        text=True).strip()

def main():
    sources=json.loads((BASE/"settings.json").read_bytes())["sources"]
    for name,(repo,commit) in sources.items():
        if git(name,"rev-parse","HEAD")!=commit or git(name,"status","--porcelain","--untracked-files=all"):
            raise SystemExit("Changed source "+name)
        if git(name,"config","--local","--get","remote.origin.url")!="https://github.com/"+repo+".git":
            raise SystemExit("Unexpected remote "+name)
    project=BASE.parents[2]
    with (project/"01_关系网复用/迁移清单.csv").open(encoding="utf-8-sig") as f:
        copies=list(csv.DictReader(f))
    if len(copies)!=163 or any(checksum(project/p["目标相对路径"])!=p["副本SHA256"] for p in copies):
        raise SystemExit("Check the migrated G snapshot")
    local=[p for folder in ("sg","tests") for p in (BASE/folder).glob("*.py")]
    local.extend(BASE.glob("*.py"))
    local.extend(BASE/p for p in ["source.sha256","settings.json","requirements.in",
                                   "requirements.lock","rebuild.zsh"])
    print(json.dumps({"repositories":sources,"verified_G_copies":len(copies),
                      "local_sha256":{str(p.relative_to(BASE)):checksum(p) for p in sorted(local)}},
                     ensure_ascii=False,indent=2,sort_keys=True))

if __name__ == "__main__":
    main()
