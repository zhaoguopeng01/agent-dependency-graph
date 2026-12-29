"""Offline reader for one dated archive. Does not run or check out any files in the archive."""
from pathlib import Path
import argparse, json, tempfile, zipfile, re
from windows import PACK, REPORT, git, restore, digest, require

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("window",choices=["T"+str(k) for k in range(1,7)])
    q=p.add_mutually_exclusive_group()
    q.add_argument("--thread",type=int,help="PR or issue number")
    q.add_argument("--file",help="path in a visible revision")
    q.add_argument("--tree",help="directory in a visible revision, use . for root")
    q.add_argument("--commit",action="store_true",help="print commit header and change list")
    p.add_argument("--rev",default="master",help="master or 7-40 hex digits")
    p.add_argument("--lines",default="1-",help="1-based inclusive range, e.g. 10-30")
    a=p.parse_args()
    path=PACK/(a.window+".zip")
    report=json.loads(REPORT.read_text())[a.window]
    require(digest(path.read_bytes())==report["archive_sha256"],"data validation failed")
    with zipfile.ZipFile(path) as z:
        if a.thread is not None:
            found=0
            for line in z.read("events.jsonl").splitlines():
                v=json.loads(line)
                if v.get("number")==a.thread:
                    print(json.dumps(v,ensure_ascii=False,indent=1))
                    found+=1
            if not found:
                raise SystemExit("No such event in this archive.")
            return
        if not (a.file or a.tree or a.commit):
            print(z.read("index.json").decode(),end="")
            return
        require(re.fullmatch(r"master|[0-9a-f]{7,40}",a.rev),"invalid commit")
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp)/"window.bundle"
            bundle.write_bytes(z.read("history.bundle"))
            repo=Path(tmp)/"repo.git"
            restore(repo,bundle)
            matches=[r for r in git(repo,"rev-list","--all").decode().splitlines() if r.startswith(a.rev)]
            if a.rev=="master":
                rev=git(repo,"rev-parse","master").decode().strip()
            elif len(matches)==1:
                rev=matches[0]
            else:
                raise SystemExit("Unknown or ambiguous commit in this archive.")
            if a.commit:
                print(git(repo,"show","--no-ext-diff","--no-textconv","--format=fuller","--name-status",rev).decode())
                return
            files=git(repo,"ls-tree","-r","--name-only","-z",rev).decode().split("\x00")[:-1]
            if a.tree:
                for f in files:
                    if a.tree=="." or f.startswith(a.tree.rstrip("/")+"/"):
                        print(f)
                return
            require(a.file in files, "unknown file in this revision")
            data=git(repo,"cat-file","blob",rev+":"+a.file)
            require(b"\0" not in data,"binary file")
            m=re.fullmatch(r"([1-9]\d*)-([1-9]\d*)?",a.lines)
            require(m,"expected N-M or N-")
            lines=data.decode().splitlines()
            lo,hi=int(m.group(1)),int(m.group(2) or len(lines))
            for i in range(lo,min(hi,len(lines))+1):
                print(str(i)+"\t"+lines[i-1])

if __name__=="__main__":
    main()
