"""Postprocessing correction. The frozen runner, instructions and policy stay byte-identical."""
import argparse
import fcntl
import secrets
import run_sol as frozen

ROOT=frozen.HERE
def blind_export(t):
    # The only operational change from frozen.blind is path joining, RUN / m instead of RUN[m].
    batch=ROOT/"blind"
    mapping=batch/"private"/f"{t}.json"
    if not mapping.exists():
        frozen.put(mapping,{s:secrets.token_hex(5) for s in "FSLR"})
    remap=frozen.read(mapping)
    frozen.check(len(set(remap.values()))==4 and set(remap)==set("FSLR"),"匿名编号")
    docs={v:frozen.read(frozen.RUN/m/str(t)/"final.json")["handoff"] for m,v in remap.items()}
    frozen.put(batch/f"{t}.json",dict(stage=t,month=frozen.PERIODS[t-1],answers=dict(sorted(docs.items()))))

def package(t):
    frozen.confirm()
    archive=frozen.Archive(t)
    finals={s:frozen.stage_run(archive,s,True) for s in frozen.ORDER[t-1]}
    blind_export(t)
    frozen.put(ROOT/"qc"/f"step{t}.json",dict(stage=t,manifest=frozen.digest(frozen.LOCK),
               finals=finals,blind=frozen.digest(ROOT/"blind"/f"{t}.json")))
    frozen.execute(t,True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("op",choices=("package","run"))
    p.add_argument("stage",type=int,choices=range(1,6))
    a=p.parse_args()
    with (ROOT/".only_sol").open("a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.op=="package":
            package(a.stage)
        else:
            frozen.check(a.stage>=2,"首批只允许离线校验")
            frozen.check(frozen.digest(ROOT/"batch.py")==frozen.read(ROOT/"qc/packaging.json")["entry_sha256"],
                         "交接导出程序变化")
            frozen.blind=blind_export
            frozen.execute(a.stage,False,2)
