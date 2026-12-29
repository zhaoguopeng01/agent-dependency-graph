"""B2: replayable sequential trial, only the approved isolated Sol client."""
import sys,time,json,argparse,secrets,fcntl
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from collect import load,save,need,sha,HERE,REG
from shelf import ReleaseShelf,DATA
from desk import Desk,TOKENS,SECONDS,LIMIT,SCHEMA,POLICY
ROOT=HERE.parents[1]
OLD=ROOT/"04_第三阶段/开发实验_v3"
API=ROOT/"02_模型接口"
sys.path.insert(0,str(OLD))
import bridge
from bridge import read,put,utc
ORDER={"P1-1":"FSLR","P1-2":"SLRF","P2-1":"LRFS","P2-2":"RFSL","P3-1":"LSFR","P3-2":"FRLS"}
LOCK=HERE/'protocol.lock.json'
QC=HERE/'qc'
RUN=HERE/'runs'
MASK=HERE/'blind'
WAIT=600
def digest(f):return sha(f.read_bytes())
def depend(files):
    return {str(f.relative_to(HERE)):digest(f) for f in files}
def frozen():
    quote,=[r[2:] for r in (ROOT/'README.md').read_text().splitlines() if r.startswith("> ")]
    need(sha(quote.encode())=="a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72",quote)
    old=read(HERE.parent/"B_小批基线_v1/protocol.lock.json")["settings"]
    need(old["question"]==quote and bridge.identity("G")==old["client"] and old["model"]==bridge.GM=="gpt-6.2-sol","client")
    source=[HERE/s for s in ["取样约定.md","执行与验收.md","评读说明.md","trial.py","desk.py","shelf.py","collect.py",
        "supplement.py","gitdocs.py","checks/source_check.py","checks/source_receipt.json",
        "checks/receipt_check.py","data/supplement.json","data/selection.json","data/gitdocs.json"]]
    source+=[HERE/"cases"/p/f for p in DATA for f in ("委托.md","key.json","evidence.md")]
    source+=[API/k for k in ("gpt_api.py","isolated_client.py",".audit/transport.json",".audit/runtime.json")]+[OLD/"bridge.py"]
    pins={str(f.relative_to(ROOT)):digest(f) for f in source}
    for k,h in pins.items():
        if k in old["files"]:need(old["files"][k]==h,k)
    return dict(question=quote,client=old["client"],protocol=pins,design=ORDER,transport_seconds=WAIT,
        tokens=TOKENS,seconds=SECONDS,limit=LIMIT,parallel=2)
def pin():
    need(not LOCK.exists() and not RUN.exists(),"不能重复锁定")
    base=frozen()
    put(LOCK,dict(utc=utc(),settings=base))
    print("已锁定",digest(LOCK))
def confirm():
    need(__debug__ and load(LOCK)['settings']==frozen(),"锁定条件发生变化")
def prereq(code):
    keys=list(ORDER)
    i=keys.index(code)
    if not i:return None
    prev=keys[i-1]
    path=QC/(prev+'.accepted.json')
    report=read(path)
    need(report["batch"]==prev and report["qc"]=="cleared",path)
    for f,h in report["files"].items():need(digest(HERE/f)==h,f)
    for k in keys[:i]:
        project,n=k.split('-')
        stamp=read(QC/(k+'.done.json'))
        for m,h in stamp['finals'].items():need(digest(RUN/project/m/n/'final.json')==h,k)
    return digest(path)
def old_handoff(p,t,m):
    if t==1:return None,[]
    f=RUN/p/m/'1/final.json'
    prior=read(f)
    need((prior['project'],prior['stage'],prior['method'],prior['version'],prior['previous'])==
        (p,1,m,DATA[p]['window'][0],[]),"前序错误")
    return prior,[digest(f)]
def plain(f,data,offline):
    if not offline and not f.exists():
        with f.open("xb") as w:w.write(data)
    need(f.read_bytes()==data,str(f))
def perform(shelf,m,offline):
    p,t=shelf.p,shelf.t
    path=RUN/p/m/str(t)
    def emit(file,obj):
        if offline:need(read(file)==obj,file)
        else:put(file,obj)
    prior,previous=old_handoff(p,t,m)
    desk=Desk(shelf,m,prior)
    start=path/'start.json'
    begin=read(start)['started'] if start.exists() else utc()
    info=dict(project=p,stage=t,method=m,version=shelf.current,started=begin,previous=previous)
    emit(start,{**info,"protocol":digest(LOCK),"files":len(shelf.files),"archive":shelf.manifest})
    if not offline:print(p,t,m,'启动',begin,flush=True)
    log=[]
    if m=="R":
        ob=desk.fetch(["topic *"])
        need(not ob["queued"],"主题首屏不可丢页")
        emit(path/'opening.json',ob)
        log.append(ob)
    acc=dict(input=0,output=0,cached=0,reason=0,retries=0,total=0,wall=0)
    handoff=notes=""
    i=0
    while True:
        i+=1
        step=path/f"step{i:03}"
        prompt,folded=desk.prompt(log,acc["total"],acc["wall"])
        if offline:
            req=bridge.request("G",prompt,SCHEMA)
            need(req==read(step/'request.json'),step)
            raw,=step.glob("try*/answer.json")
            text,u=bridge.unwrap("G",read(raw)["raw"])
            bill=read(step/'usage.json')
            need(all(u[k]==bill[k] for k in u) and bill["request_sha256"]==sha(bridge.fmt(req).encode()),step)
        else:text,bill=bridge.infer("G",prompt,SCHEMA,step)
        action=json.loads(text)
        need(set(action)==set(SCHEMA["required"]) and type(action["ops"])==list and
              all(isinstance(s,str) for s in action["ops"]+[action["handoff"],action["notes"]]),step)
        emit(step/"action.json",action)
        emit(step/"visibility.json",dict(characters=len(prompt),folded=folded))
        for k in ("input","output","reason","cached","retries"):acc[k]+=bill[k]
        acc["total"]=acc["input"]+acc["output"]
        acc["wall"]=round(acc["wall"]+bill["wall"],4)
        if not offline:print(p,t,m,i,acc["total"],round(acc["wall"],1),
                              "查档" if action["ops"] else "提交",flush=True)
        if acc['total']>TOKENS or acc["wall"]>SECONDS:
            status="budget";break
        if not action['ops']:
            handoff,notes=action["handoff"],action["notes"]
            status="done" if handoff.strip() else "empty";break
        ob=desk.fetch(action["ops"])
        emit(step/"observation.json",ob)
        log.append(ob)
    endfile=path/"final.json"
    end=read(endfile)["finished"] if endfile.exists() else utc()
    emit(endfile,dict(**info,steps=i,cost=acc,finished=end,notes=notes,handoff=handoff,status=status,
        elapsed=(datetime.fromisoformat(end)-datetime.fromisoformat(begin)).total_seconds()))
    for key,s in (("handoff",handoff),("notes",notes)):plain(path/(key+".md"),(s+"\n").encode(),offline)
    need(len(list(path.glob('step*')))==i,"多余步骤")
    return digest(endfile)

def anonymous(p,t,code,offline):
    index=MASK/'private'/(code+'.json')
    if not offline and not index.exists():put(index,{m:secrets.token_hex(6) for m in POLICY})
    ids=read(index)
    need(len(set(ids.values()))==4 and set(ids)==set(POLICY),index)
    answers={k:read(RUN/p/m/str(t)/"final.json")["handoff"] for m,k in ids.items()}
    pack=dict(project=p,stage=t,version=DATA[p]["window"][t-1],answers=dict(sorted(answers.items())))
    return pack
def batch(code,offline):
    confirm()
    p,n=code.split("-");t=int(n)
    prev=prereq(code)
    begin=time.monotonic()
    shelf=ReleaseShelf(p,t)
    elapsed=round(time.monotonic()-begin,6)
    sc=QC/(code+".start.json")
    if not offline and not sc.exists():
        put(sc,dict(batch=code,utc=utc(),order=ORDER[code],previous=prev,parallel=2,archive=shelf.snapshot(),
            archive_seconds=elapsed,protocol=digest(LOCK)))
    sched=read(sc)
    need(sched['protocol']==digest(LOCK) and sched['archive']==shelf.snapshot() and sched['order']==ORDER[code]
         and sched['previous']==prev and sched['parallel']==2,"排程不一致")
    done=QC/(code+".done.json")
    if not offline:
        need(not done.exists(),"不得重复运行已完成批次")
        # This adjustment is local to the dedicated worker process. No client files are edited.
        base=bridge.gpt_api.core.invoke
        def send(*args,**kwargs):
            need(kwargs.get('timeout')==180,"本地转发接口变化")
            kwargs['timeout']=WAIT
            return base(*args,**kwargs)
        bridge.gpt_api.core.invoke=send
        try:
            with ThreadPoolExecutor(2) as pool:
                tasks=[pool.submit(perform,shelf,m,False) for m in ORDER[code]]
                for task in tasks:task.result()
        finally:bridge.gpt_api.core.invoke=base
    finals={m:perform(shelf,m,True) for m in ORDER[code]}
    pack=anonymous(p,t,code,offline)
    anon=MASK/(code+".json")
    if not offline:put(anon,pack)
    need(read(anon)==pack,anon)
    report=dict(batch=code,finals=finals,anonymous=digest(anon),protocol=digest(LOCK),schedule=digest(sc))
    if not offline:put(done,report)
    need(report==read(done),done)
    print(code,"四组原始请求、送达、计量和匿名还原通过",flush=True)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("op",choices=['pin','run','verify'])
    parser.add_argument("code",choices=list(ORDER),nargs="?")
    a=parser.parse_args()
    if a.op=='pin':pin()
    elif a.op=='verify':batch(a.code,True)
    else:
        with (HERE/".live-b2.lock").open("a") as guard:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            batch(a.code,False)
