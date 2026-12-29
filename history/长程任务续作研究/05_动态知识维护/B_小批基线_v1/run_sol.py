"""Locked B-runner. Only the existing isolated Sol client is used for live calls."""
from pathlib import Path
import sys, json, time, hashlib, argparse, secrets, fcntl
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from desk import HERE, Archive, Desk, PERIODS, REQUEST, TOKENS, SECONDS, SCHEMA, ORDER
PROJECT=HERE.parents[1]
BRIDGE=PROJECT/"04_第三阶段/开发实验_v3"
API=PROJECT/"02_模型接口"
sys.path.insert(0,str(BRIDGE))
import bridge
from bridge import put, read, utc, sha
LOCK=HERE/"protocol.lock.json"
RUN=HERE/"runs"
PREP=HERE.parent/"B_样例准备"

def check(test, label):
    if not test: raise ValueError(label)

def digest(path):
    return sha(path.read_bytes())

def pinned():
    sources=[HERE/s for s in ("run_sol.py","desk.py","执行约定.md","rubric/key.json",
        "rubric/验收规则.md","qualification/confirmed.json")]
    sources += [PREP/"window.py",PREP/"样例01_Array.fromAsync.md",PREP/"把关说明.md",
                PROJECT/"03_第二阶段/meta/catalog.json",BRIDGE/"bridge.py"]
    sources += [API/f for f in ["isolated_client.py","gpt_api.py",".audit/runtime.json",".audit/transport.json"]]
    question,=[l[2:] for l in (PROJECT/"README.md").read_text().splitlines() if l.startswith("> ")]
    check(sha(question)=="a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72","研究问题")
    return dict(files={str(f.relative_to(PROJECT)):digest(f) for f in sources},question=question,
                model=bridge.GM,effort="medium",design=list(ORDER),periods=list(PERIODS),
                tokens=TOKENS,request_seconds=SECONDS,client=bridge.identity("G"))

def lock():
    check(not LOCK.exists() and not RUN.exists(),"不得重复建立实验锁")
    check(read(HERE/"rubric/key.json")["request"]==REQUEST,"委托不一致")
    check(read(HERE/"qualification/confirmed.json")["result"]=={"value":47},"初次连通实测")
    put(LOCK,dict(utc=utc(),settings=pinned()))
    print("实验锁",digest(LOCK))

def confirm():
    check(__debug__ and read(LOCK)["settings"]==pinned(),"实验锁或运行条件变化")
    check(bridge.GM=="gpt-6.2-sol" and set("".join(ORDER))==set("FSLR"),"模型或方法变化")

def make_prior(method,t):
    files=[RUN/method/str(i)/"final.json" for i in range(1,t)]
    prior=[];hashes=[]
    for i,p in enumerate(files):
        row=read(p)
        check(row["method"]==method and row["stage"]==i+1 and row["month"]==PERIODS[i]
              and row["previous"]==hashes,"前序标记错配")
        prior.append(dict(month=PERIODS[i],handoff=row["handoff"],notes=row["notes"]))
        hashes.append(digest(p))
    return prior,hashes

def stage_run(archive,method,offline):
    t=archive.stage
    root=RUN/method/str(t)
    prior,history=make_prior(method,t)
    desk=Desk(archive,method,prior)
    init=root/"start.json"
    started=read(init)["started"] if init.exists() else utc()
    m=dict(method=method,stage=t,month=archive.month,started=started,previous=history)
    def record(path,data):
        if offline:check(read(path)==data,"离线重放不一致 "+str(path))
        else:put(path,data)
    record(init,{**m,"manifest_sha256":digest(LOCK),"files":len(archive.meta),
                 "new_files":len(archive.keys("NEW"))})
    log=[]
    if method=="R":
        opening=desk.fetch(["topic *"])
        check(not opening["queued"],"自动重读篇幅改变")
        record(root/"opening.json",opening)
        log.append(opening)
    step=0
    cost={k:0 for k in ("input","output","reason","cached","retries","wall","total")}
    if not offline:print("开始复核" if (root/"final.json").exists() else "开始",t,method,utc(),flush=True)
    handoff=notes=""
    while True:
        step+=1
        folder=root/f"step{step:03d}"
        prompt,folded=desk.prompt(log,cost["total"],cost["wall"])
        if offline:
            expected=bridge.request("G",prompt,SCHEMA)
            check(read(folder/"request.json")==expected,str(folder)+" 请求不符")
            actual=[path for path in folder.glob("try*/answer.json")]
            check(len(actual)==1,str(folder)+" 答卷数不符")
            text,usage=bridge.unwrap("G",read(actual[0])["raw"])
            bill=read(folder/"usage.json")
            check(all(usage[k]==bill[k] for k in usage) and
                  sha(bridge.fmt(expected))==bill["request_sha256"],"用量不符")
        else:
            text,bill=bridge.infer("G",prompt,SCHEMA,folder)
        action=json.loads(text)
        check(set(action)=={"ops","handoff","notes"} and isinstance(action["ops"],list)
              and all(isinstance(s,str) for s in action["ops"]+[action["handoff"],action["notes"]]),
              str(folder)+" 结构错误")
        record(folder/"action.json",action)
        record(folder/"visibility.json",dict(folded=folded,characters=len(prompt),log_entries=len(log)))
        for key in ("input","output","reason","cached","retries"):
            cost[key]+=bill[key]
        cost["total"]=cost["input"]+cost["output"]
        cost["wall"]=round(cost["wall"]+bill["wall"],4)
        if not offline:print(t,method,step,cost["total"],"query" if action["ops"] else "submit",flush=True)
        if cost["total"]>TOKENS or cost["wall"]>SECONDS:
            status="budget";break
        if not action["ops"]:
            handoff,notes=action["handoff"],action["notes"]
            status="done" if handoff.strip() else "empty"
            break
        obs=desk.fetch(action["ops"])
        record(folder/"observation.json",obs)
        log.append(obs)
    out=root/"final.json"
    finished=read(out)["finished"] if out.exists() else utc()
    elapsed=(datetime.fromisoformat(finished)-datetime.fromisoformat(started)).total_seconds()
    result={**m,"steps":step,"status":status,"handoff":handoff,"notes":notes,"cost":cost,
            "finished":finished,"elapsed":elapsed}
    record(out,result)
    check(len(list(root.glob("step*")))==step,"额外运行")
    if offline:
        for label in ("handoff","notes"):
            check((root/(label+".md")).read_bytes()==(result[label]+"\n").encode(),"文本不一致")
    else:
        for label in ("handoff","notes"):
            page=root/(label+".md")
            if not page.exists():
                with page.open("xb") as outmd:outmd.write((result[label]+"\n").encode())
            check(page.read_bytes()==(result[label]+"\n").encode(),"已有交付变化")
    return digest(out)

def blind(t):
    batch=HERE/"blind"
    mapping=batch/"private"/f"{t}.json"
    if not mapping.exists():
        put(mapping,{s:secrets.token_hex(5) for s in "FSLR"})
    remap=read(mapping)
    check(len(set(remap.values()))==4 and set(remap)==set("FSLR"),"匿名编号")
    docs={v:read(RUN[m]/str(t)/"final.json")["handoff"] for m,v in remap.items()}
    put(batch/f"{t}.json",dict(stage=t,month=PERIODS[t-1],answers=dict(sorted(docs.items()))))

def execute(t,offline,parallel=2):
    confirm()
    if t>1 and not offline:
        prior=read(HERE/"qc"/f"release{t-1}.json")
        check(prior["stage"]==t-1 and prior["status"]=="verified","请先核查上期")
        for f,h in prior["files"].items():
            check(digest(HERE/f)==h,"已核验原件变化 "+f)
        old=read(HERE/"qc"/f"step{t-1}.json")
        for method,h in old["finals"].items():
            check(digest(RUN/method/str(t-1)/"final.json")==h,"前次交接文件变更")
    begin=time.monotonic()
    archive=Archive(t)
    session=HERE/"qc"/f"schedule{t}.json"
    if not offline and not session.exists():
        put(session,dict(stage=t,order=ORDER[t-1],parallel=parallel,
                         archive_build_seconds=round(time.monotonic()-begin,4),utc=utc()))
    if not offline:
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            jobs=[pool.submit(stage_run,archive,s,False) for s in ORDER[t-1]]
            for job in jobs:job.result()
    finals={s:stage_run(archive,s,True) for s in ORDER[t-1]}
    if not offline:blind(t)
    public=read(HERE/"blind"/f"{t}.json")["answers"]
    aliases=read(HERE/"blind/private"/f"{t}.json")
    check({aliases[s]:read(RUN/s/str(t)/"final.json")["handoff"] for s in finals}==public,"匿名交接不一致")
    record=dict(stage=t,manifest=digest(LOCK),finals=finals,blind=digest(HERE/"blind"/f"{t}.json"))
    target=HERE/"qc"/f"step{t}.json"
    if offline:check(read(target)==record,"原件摘要错误")
    else:put(target,record)
    print("逐请求重放通过",t,flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=["lock","run","verify"])
    parser.add_argument("stage",type=int,nargs="?",choices=range(1,6))
    parser.add_argument("--serial",action="store_true")
    args=parser.parse_args()
    if not __debug__:raise RuntimeError("禁止关闭断言")
    if args.operation=="lock":lock()
    elif args.operation=="verify":execute(args.stage,True)
    else:
        if not args.stage:raise ValueError("指定批次")
        with (HERE/".only_sol").open("a") as guard:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            execute(args.stage,False,1 if args.serial else 2)
