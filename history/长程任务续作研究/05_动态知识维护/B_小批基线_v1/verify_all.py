"""No network, experiment reruns or changed answers. Require frozen artifacts before verification."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import argparse

ROOT=Path(__file__).resolve().parent
INDEX=ROOT/"evidence.lock.json"
PIN="c85ecb2a5af85ddc44f4f836c759c95e4959a52a7b9a85c119f8d9c266edc395"
APP="99c78b4cf5597dcf1838ac345f6ec9cff1e174e322c1e8e06125d22690c6158e"

def check(v,k):
    if not v: raise ValueError(k)

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def read(f):
    return json.loads((ROOT/f).read_bytes())

def run(*cmd,cwd=ROOT):
    c=subprocess.run([sys.executable,"-B",*map(str,cmd)],cwd=cwd,capture_output=True,text=True)
    if c.returncode:raise RuntimeError(str(cmd)+"\n"+c.stdout+c.stderr)
    return c.stdout+c.stderr

def snapshot():
    files={}
    for f in sorted(ROOT.rglob("*")):
        if not f.is_file() or f==INDEX or "__pycache__" in f.parts or f.name in (".DS_Store",".only_sol"):continue
        check(not f.is_symlink() and not f.name.endswith(".pending"),f)
        files[str(f.relative_to(ROOT))]=digest(f)
    return {"scope":"本批完成后本地留存记录，非事先注册。外部原件与调用程序由各自清单复核。","sha256":files}

def verify(n):
    check(sys.flags.optimize==0,"不得禁用断言")
    check(digest(ROOT/"protocol.lock.json")==PIN,"开始前实验约定")
    check(digest(ROOT/"audit/program.lock.json")==APP,"独立核对版本")
    for k,v in read("audit/program.lock.json")["files"].items():check(digest(ROOT/k)==v,k)
    prev=datetime.fromisoformat(read("protocol.lock.json")["utc"])
    for t in range(1,n+1):
        for stem in ("handoffs.csv","judgments.csv","summary.json","context.csv","landmarks.csv"):
            check((ROOT/f"results/至第{t}批"/stem).is_file(),(t,stem))
        check((ROOT/f"audit/behavior/截至{t}.json").exists(),t)
        log=read(f"qc/release{t}.json")
        begin=datetime.fromisoformat(read(f"qc/schedule{t}.json")["utc"])
        end=datetime.fromisoformat(log["utc"])
        times=[datetime.fromisoformat(read(f"runs/{m}/{t}/final.json")["finished"]) for m in "FSLR"]
        check(prev<begin<=min(times) and max(times)<end,(t,"批次时序"))
        prev=end
        for k,v in log["files"].items():check(digest(ROOT/k)==v,k)
        run("run_sol.py","verify",t)
        run("review.py","release",t)
        run("summarize.py",t)
        run("audit/recount.py",t)
        print("第",t,"批原件重放、匿名还原、判分与独立复算通过",flush=True)
    run("audit/check.py",n)
    run("audit/behavior.py",n)
    if n==5:
        check((ROOT/"results/至第5批/逐期验收与开销.md").is_file(),"验收明细")
        run("evidence.py",5,"--save")
    else:run("landmarks.py",n)
    tests=run("-m","unittest","-q","test_offline",cwd=ROOT/"audit")
    check("Ran 15 tests" in tests and "OK" in tests,"审计回归用例")
    s=read(f"results/至第{n}批/summary.json")["total"]
    check(s["n"]==n*4 and s["all"]["n"]==4*sum((3,4,5,5,5)[:n]),"交接和判断分母")
    print("独立请求核验、送达诊断、15 项审计回归通过")
    print("交接",s["n"],"判断",s["all"]["n"],"请求",s["calls"],"词元",s["total"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--through",type=int,choices=range(1,6),default=5)
    p.add_argument("--seal",action="store_true")
    opt=p.parse_args()
    if opt.seal:check(opt.through==5 and not INDEX.exists(),"仅完成后首次存证使用")
    before=snapshot() if opt.through==5 else None
    if opt.through==5 and not opt.seal:check(before==read(INDEX),"留存记录变化")
    verify(opt.through)
    if opt.through==5:
        check(snapshot()==before,"核验前后文件变化")
        if opt.seal:
            with INDEX.open("x",encoding="utf-8") as f:json.dump(before,f,ensure_ascii=False,indent=2)
        check(before==read(INDEX),"清单不符")
        print("留存文件",len(before["sha256"]),"清单 SHA-256",digest(INDEX))
