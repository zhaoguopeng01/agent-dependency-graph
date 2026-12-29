"""Build/check six dated data-only archives from local evidence. No checkout or remote access."""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile, zipfile, re
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources"
PACK = ROOT / "windows"
REPORT = ROOT / "checks" / "windows.json"
PROJECT = "KellerJordan/modded-nanogpt"
MAIN = "refs/heads/master"
FIXED = ["b9ecef3c6c", "ffe3fb6561", "c4da6e1963", "73bd1899b5", "3d0d5d20bf", "d700b8724c"]
GAPS = {"2d11a2c634", "ff743c2d20", "79a69afab0", "3b71e51ea4"}
EMPTY = "1970-01-01 00:00:00"
ENV = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
           GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")

def require(x, why):
    if not x:
        raise ValueError(why)

def encode(x, pretty=False):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       indent=1 if pretty else None, separators=None if pretty else (",",":"))+"\n").encode()

def digest(b):
    return hashlib.sha256(b).hexdigest()

def git(repo, *args, data=None, alternate=None):
    env = ENV.copy()
    if alternate:
        env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str(alternate/"objects")
    return subprocess.run(["git","-c","pack.threads=1","-c","core.hooksPath=/dev/null",
                            "--git-dir="+str(repo), *map(str,args)],
                           input=data, stdout=subprocess.PIPE, check=True, env=env).stdout

def init(repo):
    git(repo,"init","--bare","-q","--initial-branch=master","--template=")

def restore(repo, bundle):
    init(repo)
    git(repo,"fetch","--quiet","--no-tags","--no-write-fetch-head",bundle,"refs/heads/*:refs/heads/*")
    git(repo,"fsck","--full","--no-dangling","--no-progress")

def iso(t):
    return t[:19].replace(" ","T")+"Z"

def read_sources():
    rows = [json.loads(s) for s in (SRC/"events/gh.jsonl").read_text().splitlines()]
    require(all(x["repo_name"]==PROJECT and '2024-10-01'<=x['created_at']<'2025-02-03' for x in rows),"scope")
    require(all(x[k][:10] <= x["created_at"][:10] for x in rows for k in ("updated_at","merged_at","closed_at")), "later metadata")
    rows = list({encode(r):r for r in rows}.values())
    closed = json.loads((SRC/"closures.json").read_text())["rows"]
    actual = {(e["number"],e["created_at"][:10],e["merged_at"]!=EMPTY) for e in rows
              if e["created_at"] >= '2025' and e['event_type']=='PullRequestEvent' and e["action"]=='closed'}
    require(actual == {(e["number"],e["closed"][:10],e["merged"]) for e in closed} and len(actual)==len(closed), "closure disagreement")
    first = min(x["closed"][:10] for x in closed if x["merged"])
    dates = sorted({x['closed'][:10] for x in closed if x['closed'][:10]>=first})[:6]
    require(len(dates)==6 and dates[0]=="2025-01-16" and dates[-1]=="2025-02-02","interval")
    raw = []
    for f in sorted((SRC/"archive").glob("*.json")):
        d = json.loads(f.read_text())
        if "proposals" in d:
            require(json.loads(f.with_name(f.name.replace(".pr.","." )).read_text())["sha256"]==d["sha256"],f)
            for p in d["proposals"]:
                require(any(x["number"]==p["number"] and x["head_sha"]==p["head"] and
                            x["body"]==p["body"] and iso(x["created_at"])[:13]==p["at"][:13] and
                            x["event_type"]=="PullRequestReviewEvent" for x in rows), p["id"])
        else:
            require(all(r["repo"]==PROJECT for r in d["rows"]), f)
            raw.extend(d["rows"])
    require(any(x["number"]==77 and x["action"]=="opened" and any(
        y.get("number")==77 and y["action"]=="opened" and x["head_sha"]==y["head"] and x["body"]==y["body"]
        and iso(x["created_at"])==y["at"] for y in raw) for x in rows), "first proposal")
    pushes = {(x['ref'],x['at']):x for x in raw if x["type"]=="PushEvent"}
    def match(e):
        p = pushes[(e["ref"],iso(e["created_at"]))]
        require(p["size"]==e["push_size"] and p["actor"]==e["actor_login"],p["id"])
        return p
    primary = {}
    secondary = {}
    for e in sorted(rows,key=lambda r:r["created_at"]):
        if e["event_type"]!="PushEvent" or e["created_at"]<"2025":
            continue
        day = e["created_at"][:10]
        if e["ref"]==MAIN:
            for cut in dates:
                if day<=cut:
                    primary[cut]=e
        else:
            secondary[(e["ref"],day)]=e
    primary = {d:match(primary[d]) for d in dates}
    require([primary[d]["head"][:10] for d in dates]==FIXED,"tip")
    others = [match(e) for e in secondary.values()]
    return dates, rows, primary, others, closed

def events_by(cut, rows):
    out = []
    for r in rows:
        if r["created_at"][:10]>cut:
            continue
        # The ClickHouse 'merged' default is unreliable. Preserve merged_at. The review
        # event body is the PR as of review, not a quote by the reviewing actor.
        v = {k:x for k,x in r.items() if k not in ("repo_name","merged") and x not in ("",EMPTY,"none",0)}
        if r["event_type"]=="PullRequestReviewEvent":
            v["proposal_text_at_review"] = v.pop("body","")
        v["created_at"] = iso(r["created_at"])
        for k in ("merged_at","updated_at","closed_at"):
            if k in v:
                v[k] = iso(v[k])
        out.append(v)
    original = {r["comment_id"]:r for r in out if "comment_id" in r}
    for n in json.loads((SRC/"events/native.json").read_text()):
        if n["updated_at"][:10]>cut:
            continue
        require(n["created_at"]<=n["updated_at"] and n["created_at"][:10]==n["updated_at"][:10],n["id"])
        prior = original.get(n["id"])
        if prior:
            require(prior["number"]==n["n"] and prior["actor_login"]==n["actor"],n["id"])
            if prior.get("body","")==n["body"]:
                continue
        out.append(dict(created_at=n["updated_at"],original_created_at=n["created_at"],
                        event_type="CommentRevision" if prior else "CommentSnapshot",
                        number=n["n"],comment_id=n["id"],actor_login=n["actor"],url=n["url"],body=n["body"]))
    return sorted(out,key=lambda v:(v["created_at"],v["event_type"],v.get("number",0),v.get("comment_id",0)))

def refs(repo):
    return {r.split()[0]:r.split()[1] for r in git(repo,"for-each-ref","--format=%(refname) %(objectname)").decode().splitlines()}

def view(cut, rows, dates, primary, others, all_commits):
    events = events_by(cut, rows)
    entries = []
    def record(when, branch, sha, **source):
        require(re.fullmatch(r"[a-f0-9]{40}",sha) and when[:10]<=cut,sha)
        present = sha in all_commits
        require(present == (sha[:10] not in GAPS), (branch,sha,present))
        entries.append(dict(at=when, name=branch,commit=sha,available=present,**source))
    for d in dates:
        if d<=cut:
            r = primary[d]
            record(r["at"],"main/"+d,r["head"],source=r["ref"],event_id=r["id"])
    for r in others:
        if r['at'][:10]<=cut:
            record(r["at"],"branches/"+r["ref"].split("/")[-1]+"/"+r["at"][:10],r["head"],
                   source=r["ref"],event_id=r["id"])
    seen = set()
    for e in events:
        if e['created_at']<'2025' or not e.get("head_sha"):
            continue
        key = e["number"],e["head_sha"]
        if key in seen:
            continue
        seen.add(key)
        record(e["created_at"],"pr/"+str(key[0])+"/"+key[1][:12],key[1],source="PR",number=key[0])
    entries.sort(key=lambda r:(r["at"],r["name"]))
    tips = {"refs/heads/"+r["name"]:r["commit"] for r in entries if r["available"]}
    tips[MAIN] = primary[cut]["head"]
    index = dict(repository=PROJECT,through=cut+"T23:59:59Z",master=tips[MAIN],snapshots=entries)
    return index, b"".join(map(encode,events)), tips

def archive(path, repo, temp, index, events, tips):
    stage = temp/"stage.git"
    init(stage)
    intended = "".join("create "+k+" "+s+"\n" for k,s in sorted(tips.items()))
    git(stage,"update-ref","--stdin",data=intended.encode(),alternate=repo)
    git(stage,"bundle","create",temp/"build.bundle","--branches",alternate=repo)
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path,mode="x") as z:
        for name, data in [("index.json",encode(index,True)), ("events.jsonl",events),
                           ("history.bundle",(temp/"build.bundle").read_bytes())]:
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_STORED if name.endswith(".bundle") else zipfile.ZIP_DEFLATED)

def inspect_pack(path,repo,temp,index,events,tips):
    with zipfile.ZipFile(path) as z:
        require(z.namelist()==["index.json","events.jsonl","history.bundle"] and z.comment==b"",path)
        require(z.read("index.json")==encode(index,True) and z.read("events.jsonl")==events,"metadata or text")
        (temp/"verify.bundle").write_bytes(z.read("history.bundle"))
    dst = temp/"project.git"
    restore(dst,temp/"verify.bundle")
    require(refs(dst)==tips,"refs")
    expected = set(git(repo,"rev-list","--objects","--no-object-names",*sorted(set(tips.values()))).splitlines())
    got = set(git(dst,"cat-file","--batch-all-objects","--batch-check=%(objectname)").splitlines())
    require(expected==got,"missing/extra object")
    history = git(dst,"log","--all","--format=%H %ct").decode().splitlines()
    cutoff = int(datetime.fromisoformat(index["through"][:19]).replace(tzinfo=timezone.utc).timestamp())
    require(all(int(line.split()[1])<=cutoff for line in history),"future commit")
    commits = {line.split()[0] for line in history}
    e = [json.loads(row) for row in events.splitlines()]
    require(max(x.get("number",0) for x in e)<80 and all(x["created_at"]<=index["through"] for x in e),"future event")
    day = index["through"][:10]
    for needle,start in [("3341b0888a","2025-01-17"),("7c24bc0a57","2025-01-26"),
                         ("ca81d64087","2025-02-01"),("9c76696613","2025-02-01"),
                         ("3d0d5d20bf","2025-02-01"),("d700b8724c","2025-02-02")]:
        require(any(c.startswith(needle) for c in commits)==(day>=start), (needle,day))
    require(any(r.get("number")==77 for r in e)==(day>="2025-01-26"),"PR chronology")
    file_sizes = [int(r.split(b"\t")[0].split()[3]) for r in git(dst,"ls-tree","-rl","master").splitlines()]
    obj = git(dst,"cat-file","--batch-all-objects","--batch-check=%(objectname) %(objecttype) %(objectsize)").decode().splitlines()
    blobs = {r.split()[0]:int(r.split()[2]) for r in obj if r.split()[1]=="blob"}
    details = dict(date=day,master=index["master"],events=len(e),comments_adjusted=sum(
        x["event_type"] in ("CommentRevision","CommentSnapshot") for x in e),
        commits=len(commits),objects=len(got),visible_refs=len(tips),main_files=len(file_sizes),
        main_bytes=sum(file_sizes),distinct_file_blobs=len(blobs),distinct_file_bytes=sum(blobs.values()),
        missing=[r["commit"] for r in index["snapshots"] if not r["available"]],
        events_sha256=digest(events),archive_sha256=digest(path.read_bytes()))
    return details,got,events,commits

def check(build=False):
    dates, rows, primary, others, closed = read_sources()
    report = {}
    with tempfile.TemporaryDirectory() as root:
        repo=Path(root)/"all.git"
        restore(repo,SRC/"history.bundle")
        all_commits = set(git(repo,"rev-list","--all").decode().splitlines())
        for f in json.loads((SRC/"native_files.json").read_text()):
            require(git(repo,"rev-parse",f['ref']+":"+f['path']).decode().strip()==f["sha"], f["url"])
        last, prior = set(), b""
        for t,day in enumerate(dates,1):
            tag = "T"+str(t)
            path = PACK/(tag+".zip")
            index, events, tips = view(day, rows, dates, primary, others, all_commits)
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                if build:
                    archive(path,repo,Path(tmp),index,events,tips)
                meta, got, txt, commits = inspect_pack(path,repo,Path(tmp),index,events,tips)
            require(last<=got and txt.startswith(prior),"history dropped")
            last,prior = got,txt
            main_history=set(git(repo,"rev-list",tips[MAIN]).decode().splitlines())
            for c in closed:
                if c["merged"]:
                    require((c["merge_commit"] in main_history)==(day>=c["closed"][:10]),"merge")
            meta["main_push"] = primary[day]["at"]
            meta["push_id"] = primary[day]["id"]
            meta["closures"] = [r["number"] for r in closed if r["closed"][:10]==day]
            meta["merges"] = [r["number"] for r in closed if r["closed"][:10]==day and r["merged"]]
            report[tag] = meta
            print(tag,day,tips[MAIN][:10],meta["main_push"],meta["events"],meta["main_files"],meta["commits"],
                  meta["distinct_file_blobs"],meta["distinct_file_bytes"],"unavailable",len(meta["missing"]),flush=True)
    if build:
        REPORT.open('xb').write(encode(report,True))
    require(REPORT.read_bytes()==encode(report,True),"report changed")
    return report

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",action="store_true",help="One-time, never overwrite archives.")
    check(ap.parse_args().build)
