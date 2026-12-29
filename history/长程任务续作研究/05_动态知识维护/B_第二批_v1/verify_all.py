"""Read-only revalidation of a completed prefix. No calls to trial.py run or a model."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ORDER=("P1-1","P1-2","P2-1","P2-2","P3-1","P3-2")
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
def load(path):
    return json.loads((ROOT/path).read_bytes())
def run(*args):
    task=subprocess.run([sys.executable,"-B",*args],cwd=ROOT,text=True,capture_output=True)
    require(task.returncode==0,(args,task.stdout[-1800:],task.stderr[-1800:]))
    return task.stdout+task.stderr
def inventory(code):
    p,t=code.split("-")
    paths=[f"qc/{code}.{k}.json" for k in ["start","done","technical","resolved","accepted"]]
    paths+=[f"checks/{k}/{code}.json" for k in ["receipts","exposure"]]
    if t=="2":paths.append(f"checks/markers/{code}.json")
    paths+=[f"results/{code}/{x}" for x in ("summary.json","handoffs.csv","judgments.csv",
            "requests.csv","exposure.csv","逐期交接与核查.md")]
    if t=="2":paths.extend([f"results/{code}/changes.csv",f"checks/old_advice/{p}.json",f"results/{code}/逐项依据.md",
                            f"results/{code}/costs.csv",f"results/{code}/成本分解.md",f"checks/repetition/{p}.json",
                            f"results/{code}/search.json"])
    for f in load(f"qc/{code}.accepted.json")["files"]:paths.append(f)
    for m in "FSLR":paths.extend(f for f in (ROOT/"runs"/p/m/t).rglob("*") if f.is_file())
    paths.extend(f for f in (ROOT/"results"/code).iterdir() if f.is_file())
    return {str(k):sha(k) for k in paths}
def validate(code):
    p,t=code.split("-")
    before=inventory(code)
    run("trial.py","verify",code)
    run("checks/receipt_check.py",p,t)
    run("checks/exposure.py",p,t)
    if t=="2":
        run("checks/markers.py",p)
        run("checks/check_old_advice.py",p)
        if p=="P2":
            run("checks/gray_audit.py")
            run("checks/depth_audit.py")
            run("checks/gray_access.py")
        if p=="P3":
            run("checks/followup.py")
            run("checks/reference_age.py")
    run("verdict.py","release",code)
    run("metrics.py",code)
    run("checks/stats_check.py",code)
    run("tables.py",code)
    if t=="2":
        run("ledger.py",code)
        run("checks/repetition.py",p)
        run("costs.py",code)
        run("checks/workflow.py",p)
        if p=="P3":
            run("checks/synthesis.py")
    require(before==inventory(code),f"revalidation mutated {code}")
    receipt=load(f"checks/receipts/{code}.json")
    x=load(f"checks/exposure/{code}.json")
    require(x["batch"]==code and len(x["rows"])==4,code)
    for row in x["rows"]:
        m=row["method"];d=receipt["methods"][m]
        require(row["requests"]==d["calls"] and row["input_tokens"]==d["cost"]["input"]
                and row["output_tokens"]==d["cost"]["output"] and row["retries"]==d["cost"]["retries"],(code,m))
    sums=load(f"results/{code}/summary.json")["batches"][code]
    require(sums["total"]==receipt["totals"]["total"] and sums["calls"]==len(x["requests"]),code)
    print(f"{code}  交接 {sums['passed']}/{sums['n']}  判断 {sums['all']['grounded']}/{sums['all']['n']}  {sums['calls']} 次请求  {sums['total']} 词元",flush=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--through",choices=ORDER,default="P3-2")
    args=parser.parse_args()
    jobs=ORDER[:ORDER.index(args.through)+1]
    for code in jobs:
        require((ROOT/f"qc/{code}.accepted.json").is_file(),f"{code} 尚未签收")
    require(sha("protocol.lock.json")=="348f166fcd81163ab8a2b6575dc1fbf0bf7936c74cd8ee21da1cf0371d3b41f8","protocol")
    if len(jobs)>2:
        require(sha("qc/P1扩展核查.md")=="ca2b21f4c9643d041c1d920e5d79b42e1daec0d1eafd1a7c1e9567b89e764f92","P1 扩展核查")
    for path in ["checks/archive_volume.json","checks/source_receipt.json","checks/git_trees.json.gz"]:
        require((ROOT/path).is_file(),path)
    for file in ("checks/source_check.py","checks/git_proof.py","checks/check_probes.py",
                 "checks/archive_volume.py","preflight.py"):
        run(file)
        print(file,"通过",flush=True)
    for test in ("checks/test_receipt.py","checks/test_exposure.py","checks/test_stats_check.py"):
        result=run(test)
        require("OK" in result and "Ran " in result,test)
        print(test,next(x for x in result.splitlines() if "Ran " in x),flush=True)
    for code in jobs:validate(code)
    if (ROOT/"证据清单.json").is_file():run("checks/archive_inventory.py")
    print("截至",args.through,"锁定条件、原始请求、交接继承、双评和裁定、汇总及配对复算一致。")
if __name__=="__main__":main()
