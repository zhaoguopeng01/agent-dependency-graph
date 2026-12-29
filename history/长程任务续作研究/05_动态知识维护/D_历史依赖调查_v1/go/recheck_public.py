"""Optional live, read-only checks against public GitHub. No credentials or disk writes."""
import argparse
import json
import subprocess
from hashlib import sha256
from build import items, jsondata, require
from capture import JULY, OTHER, SRC, normalize_minutes, normalize_notices, normalize_issue


def get(url):
    require(url.startswith(("https://api.github.com/repos/golang/", "https://raw.githubusercontent.com/golang/")),
            "non-public location")
    return subprocess.check_output(["/usr/bin/curl", "--disable", "--proto", "=https", "--fail",
                                    "--silent", "--show-error", "--max-time", "45",
                                    "--user-agent", "go-public-minutes-recheck/1", url])


def comments(n):
    page=1
    result=[]
    while True:
        data=json.loads(get(f"https://api.github.com/repos/golang/go/issues/{n}/comments?per_page=100&page={page}"))
        require(isinstance(data,list), "unexpected REST response")
        result.extend(c for c in data if c["created_at"]<"2025")
        if len(data)<100 or data[-1]["created_at"]>="2025":
            return result
        page+=1


def compare(live,stored):
    old={v["url"]:v for v in stored}
    now={v["url"]:v for v in live}
    changed=[u for u in old.keys()|now.keys() if old.get(u)!=now.get(u)]
    require(not changed, f"upstream changed or unavailable ({len(changed)}), first IDs {sorted(changed)[:3]}")
    print("matched",len(old),"public records")


def check_issue(n):
    live=comments(n)
    tag=f"/issues/{n}#"
    if n==33502:
        compare(normalize_minutes(live),items("minutes.jsonl"))
        return
    if n in JULY+OTHER:
        compare(normalize_issue(n,live),[e for e in items("issues.jsonl") if tag in e["url"]])
    if n in JULY:
        end,=[c for c in live if c["created_at"].startswith("2024-07") and c["body"].lstrip().startswith("No change in consensus, so")]
        selected=[{"issue":n,"comment":c["id"],"at":c["created_at"],"edit":c["updated_at"]} for c in live if c["created_at"]<=end["created_at"]]
        require(selected==[c for c in jsondata("july_index.json") if c["issue"]==n],"comment index changed")
    stored=[c for c in items("annual_notices.jsonl") if tag in c["url"]]
    if stored:
        compare(normalize_notices(live),stored)
    for target in jsondata("target_dates.json"):
        if target["issue"]!=n:
            continue
        if target["kind"]=="issuecomment":
            actual,=[v for v in live if v["html_url"]==target["url"]]
            require(actual["updated_at"]==target["comment_last_edit"],"comment version changed")
        else:
            actual=json.loads(get(f"https://api.github.com/repos/golang/go/issues/{n}"))
            if target["kind"]=="issue":
                require(target["url"].endswith("#issue-"+str(actual["id"])),"issue target")
        require(actual["created_at"]==target["created_at"],"created_at changed")


def check_files():
    for n in jsondata("editions.json"):
        path="go1."+n+".txt"
        live=get(f"https://raw.githubusercontent.com/golang/go/go1.{n}.0/api/{path}")
        require(live==(SRC/path).read_bytes(),path)
        print(path,sha256(live).hexdigest())


def check_commits():
    for c in jsondata("commits.json"):
        require(c["repo"] in {"golang/go","golang/net","golang/tools"} and len(c["sha"])==40,"repository and SHA")
        x=json.loads(get("https://api.github.com/repos/"+c["repo"]+"/commits/"+c["sha"]))
        require(x["sha"]==c["sha"] and c["reference"] in x["commit"]["message"], "commit reference")
        require(x["commit"]["committer"]["date"]==c["committed"],"commit time")
        patch,=[f["patch"] for f in x["files"] if f["filename"]==c["filename"]]
        require(all("+"+l in patch.splitlines() for l in c["added_declarations"]),"declaration changed")
        print(c["issue"],"matched",c["sha"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue",nargs="+",type=int)
    p.add_argument("--editions",action="store_true")
    p.add_argument("--commits",action="store_true")
    a=p.parse_args()
    if not (a.issue or a.editions or a.commits):
        p.error("choose --issue 33502, --editions, or --commits")
    if a.editions:
        check_files()
    if a.commits:
        check_commits()
    for number in a.issue or []:
        require(number>0, "positive Go issue number")
        check_issue(number)
