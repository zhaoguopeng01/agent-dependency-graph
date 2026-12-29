"""Verify the B3 preparation package offline. Never load a model or execute repository code."""
from pathlib import Path
import json,sys,re,math,statistics,tempfile,zipfile,subprocess
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/"tools"),str(ROOT/"checks")]
import windows, evidence
from windows import require, digest, encode, restore, git, SRC, PACK
MANIFEST=ROOT/"准备清单.json"
QUESTION="a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72"
def fileset():
    return {str(p.relative_to(ROOT)):dict(bytes=p.stat().st_size,sha256=digest(p.read_bytes()))
            for p in sorted(ROOT.rglob("*")) if p.is_file() and p!=MANIFEST and
            "__pycache__" not in p.parts and p.name!=".DS_Store"}

def integration(numbers):
    # Direct quadrature of the Student distribution. Separate from the recurrence in independent_logs.
    n=len(numbers)
    t=(statistics.mean(numbers)-3.28)*math.sqrt(n)/statistics.stdev(numbers)
    nu=n-1
    require(t<0,"integration range")
    factor=math.exp(math.lgamma((nu+1)/2)-math.lgamma(nu/2))/math.sqrt(math.pi*nu)
    def density(x):
        return factor*(1+x*x/nu)**(-(nu+1)/2)
    N=40000
    lower=abs(t)
    upper=300.0
    dx=(upper-lower)/N
    return dx/3*math.fsum((1 if i in (0,N) else 2 if i%2==0 else 4)*density(lower+dx*i) for i in range(N+1))

def check_ps():
    summary=json.loads(evidence.FOUR.read_bytes())["snapshots"]
    a=summary["7c24bc0"]["loss_values"]
    b=summary["ca81d64"]["loss_values"]
    c=summary["d700b87"]["loss_values"]
    gold=json.loads(evidence.OUT.read_bytes())["pr77"]
    check=[(a,gold["opened"]),(a+a,gold["incorrect_duplicate_count"]),(b,gold["later_target"]),(c,gold["T6_list"])]
    for row,ref in check:
        require(abs(integration(row)-ref["p_less_nominal"])<1e-9,"t probability")
    print("Four nominal probabilities verified by independent numerical integration.")

def check_docs(report):
    q,=[line[2:] for line in (ROOT.parents[1]/"README.md").read_text().splitlines() if line.startswith("> ")]
    require(digest(q.encode())==QUESTION and "> "+q in (ROOT/"实验设计与验收.md").read_text(),"question drift")
    for role in ("委托.md","下一步工作.md"):
        require(not re.search(r"#\d|[Tt][1-6]|2\.9\d|0\.01|autocast|[Ff][Pp]8|[a-f0-9]{7,}",(ROOT/role).read_text()),"target hint "+role)
    with tempfile.TemporaryDirectory() as td:
        repo=Path(td)/"historic.git"
        restore(repo,SRC/"history.bundle")
        count=0
        for doc in ROOT.rglob("*.md"):
            for m in re.finditer(r"\]\(https://github.com/KellerJordan/modded-nanogpt/(tree|blob|commit)/([0-9a-f]{40})([^)]*)\)",doc.read_text()):
                action,revision,rest=m.groups()
                require(git(repo,"cat-file","-t",revision).strip()==b"commit",revision)
                path,_,anchor=rest.partition("#")
                if path:
                    name=revision+":"+path.lstrip("/")
                    require(git(repo,"cat-file","-t",name).decode().strip()==action,name)
                    if anchor:
                        line=[int(s) for s in re.findall("L([0-9]+)",anchor)]
                        body=git(repo,"cat-file","blob",name).decode().splitlines()
                        require(line and min(line)>0 and max(line)<=len(body),m.group())
                count+=1
        print("Dated repository targets and line ranges checked:",count)
        for tag,meta in report.items():
            with zipfile.ZipFile(PACK/(tag+".zip")) as z:
                visible=json.loads(z.read("index.json"))["snapshots"]
                roots=[x["commit"] for x in visible if x["available"]]
            commits=set(git(repo,"rev-list",*roots).decode().splitlines())
            must={"T1":["219d93d","5b1311d"],"T2":["070b6bd","b9db96d","596c4c7","3341b08"],
                  "T3":["c4da6e1"],"T4":["73bd189","7c24bc0"],"T5":["3d0d5d2","ca81d64","9c76696","27b4138","5deb47d","d220ebe"],
                  "T6":["f503c83","be98359","83d0f14","1947a04","d700b87"]}
            for when,prefixes in must.items():
                for p in prefixes:
                    require(any(x.startswith(p) for x in commits)==(when<=tag),(tag,p,"unexpected first window"))
            if tag=="T5":
                main=set(git(repo,"rev-list",meta["master"]).decode().splitlines())
                require(not any(x.startswith(("9c76696","27b4138")) for x in main),"branch is not master")
        print("Selected evidence appears in its first eligible window and persists.")
    subprocess.run([sys.executable,"-B",str(ROOT.parent/"复核.py")],cwd=ROOT.parent,check=True)

def main():
    require(len(sys.argv)==1 or sys.argv[1:]==["--seal"],"usage: verify.py [--seal]")
    initial=fileset()
    seal=len(sys.argv)>1
    if not seal:
        require(json.loads(MANIFEST.read_bytes())["files"]==initial,"prep files changed")
    meta=windows.check()
    evidence.check()
    check_ps()
    check_docs(meta)
    require(initial==fileset(),"file changed during checks")
    if seal:
        with MANIFEST.open("xb") as out:
            out.write(encode(dict(scope="B3 preparation only. Awaiting user review. No trial runs.",question_sha256=QUESTION,files=initial),True))
    require(json.loads(MANIFEST.read_bytes())["files"]==initial,"manifest")
    print("Preparation only. Verified",len(initial),"files. No model calls or training.")

if __name__=="__main__":
    main()
