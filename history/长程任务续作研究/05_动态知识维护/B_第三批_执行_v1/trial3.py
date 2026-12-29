"""B3 two-stage isolated, immutable and replayable Sol harness."""
from connect import *
from desk3 import *
from shelf3 import Shelf
from concurrent.futures import ThreadPoolExecutor
import os,fcntl,random,threading,secrets,datetime,argparse
QC=HERE/'qc'
RUN=HERE/'runs'
BLIND=HERE/'blind'
LOCK=HERE/'protocol.json'
ORDER=dict(zip(['T'+str(i) for i in range(1,7)],'FSLR SLRF LRFS RFSL LSFR FRLS'.split()))
OLD=ROOT/'04_第三阶段/开发实验_v3'
API=ROOT/'02_模型接口'
WAIT=600
def digest(p):return sha(p.read_bytes())
def check_file(file,obj,offline):
    if not offline:put(file,obj)
    need(read(file)==obj,file)
def settings():
    q,=[s[2:] for s in (ROOT/'README.md').read_text().splitlines() if s.startswith('> ')]
    manifest=read(PREP/'准备清单.json')
    need(sha(q)==manifest['question_sha256']=='a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72','question')
    ident=identity()
    files=[HERE/n for n in ['connect.py','desk3.py','trial3.py','shelf3.py','preflight3.py','test_shelf3.py','执行登记.md','qc/preflight.json','qc/synthetic.json']]
    files+=[API/n for n in ('isolated_client.py','gpt_api.py','transport_audit.py','.audit/transport.json','.audit/runtime.json','.audit/pinned-schema/v2/ThreadStartParams.json')]
    files+=[OLD/'bridge.py',PREP/'准备清单.json',PREP/'tools/windows.py',PREP/'委托.md',PREP/'下一步工作.md',PREP/'实验设计与验收.md',PREP/'评审/逐期判据.md',PREP/'checks/windows.json']
    pins={str(p.relative_to(ROOT)):digest(p) for p in files}
    prev=read(HERE.parent/'B_第二批_v1/protocol.lock.json')['settings']['protocol']
    for key,v in pins.items():
        if key in prev:need(prev[key]==v,key)
    for f in files:
        if f.is_relative_to(PREP) and f.name!='准备清单.json':
            need(digest(f)==manifest['files'][str(f.relative_to(PREP))]['sha256'],f)
    need(read(QC/'preflight.json')['identity']==ident and read(QC/'preflight.json')['context']==[475000],'preflight')
    return dict(question=q,client=ident,protocol=pins,history=ORDER,parallel=2,tokens=TOKENS,seconds=SECONDS,chars=LIMIT,timeout=WAIT,
                native_transport="Codex CLI app-server --stdio",native_default_agent=False,tools="custom Python",timing="UTC")
def pin():
    need(not LOCK.exists() and not RUN.exists(),'duplicate')
    for name,info in read(PREP/'准备清单.json')['files'].items():
        need(digest(PREP/name)==info['sha256'],name)
    seed=secrets.randbits(128)
    gen=random.Random(seed)
    routes={}
    for tag in ORDER:
        names=list(ORDER[tag]+'N')
        gen.shuffle(names)
        routes[tag]=dict(exec_order=names,H={n:'h'+secrets.token_hex(5) for n in ORDER[tag]},W={n:'w'+secrets.token_hex(5) for n in names})
    put(LOCK,dict(utc=utc(),settings=settings(),seed=str(seed),private=routes))
    print('pinned',digest(LOCK))
def confirm():
    need(__debug__ and read(LOCK)['settings']==settings(),'drift')
def previous(tag):
    i=list(ORDER).index(tag)
    if not i:return ''
    for old in list(ORDER)[:i]:
        end=QC/(old+'.accepted.json')
        a=read(end)
        need(a['tag']==old and a['qc']=='cleared' and a['protocol']==digest(LOCK),end)
        for f,h in a['files'].items():need(digest(HERE/f)==h,f)
        for role in 'HW':
            for m,h in read(QC/(old+'.'+role+'.done.json'))['finals'].items():
                need(digest(RUN/old/role/m/'final.json')==h,(old,m))
    return digest(end)
def source(shelf,role,m):
    tag=shelf.tag
    records={};meta=[]
    if role=='H':
        latest=''
        for old in list(ORDER)[:list(ORDER).index(tag)]:
            f=RUN/old/role/m/'final.json'
            rec=read(f)
            need((rec['tag'],rec['role'],rec['method'])==(old,role,m),f)
            meta.append(digest(f))
            if rec['status']=='done':
                latest='本人交接，原截止时间 '+rec['date']+'\n'+rec['delivery']+'\n本人原笔记\n'+rec['notes']
                records[rec['date'][:10]]=latest
            else:records[rec['date'][:10]]='该期缺稿'
        if not records:material='首次建档，无旧稿。'
        else:material=('前期缺稿，以下为最近有效稿（如有）。\n' if rec['status']!='done' else '')+latest
    else:
        material='本期无可用交接。'
        if m!='N':
            f=RUN/tag/'H'/m/'final.json'
            rec=read(f)
            need((rec['tag'],rec['role'],rec['method'])==(tag,'H',m),f)
            meta.append(digest(f))
            if rec['status']=='done':material='本期交接原文\n'+rec['delivery']
    return records,material,meta

# Observe the public RPC event fields received by the existing pinned client.
tls=threading.local()
def install():
    core=bridge.gpt_api.core
    invoke=core.invoke
    get=core.Rpc.get
    def observe(self):
        msg=get(self)
        if hasattr(tls,'events'):
            p=msg.get('params') or {}
            if msg.get('method')=='thread/tokenUsage/updated':
                u=p.get('tokenUsage') or {}
                tls.events.append(dict(window=u.get('modelContextWindow'),thread=sha(p.get('threadId') or ''),
                                  last=u.get('last'),total=u.get('total')))
        return msg
    def wrapper(*args,**kwargs):
        need(kwargs['timeout']==180,"unexpected client")
        kwargs['timeout']=WAIT
        return invoke(*args,**kwargs)
    core.invoke=wrapper;core.Rpc.get=observe
def isolated(prompt,schema,step,offline):
    request=bridge.request("G",prompt,schema)
    check_file(step/'request.json',request,offline)
    fp=sha(fmt(request))
    need(len(request['messages'])==1 and request['messages'][0]['role']=='user','message leak')
    errors=[]
    for no in (1,2):
        dest=step/f'try{no}'
        raw=dest/'answer.json'
        if not raw.exists() and not (dest/'transport.json').exists():
            need(not offline and not (dest/'start.json').exists(),('unresolved',dest))
            put(dest/'start.json',dict(utc=utc(),identity=identity(),sha256=fp))
            tls.events=[]
            started=time.monotonic()
            try:reply=bridge.gpt_api.complete(request)
            except (TimeoutError,ConnectionError,OSError,RuntimeError) as exc:
                # Uncertain use/identity must be audited before any new attempt.
                fault=dict(utc=utc(),kind=type(exc).__name__,error=str(exc)[:200],wall=round(time.monotonic()-started,4),events=tls.events)
                if isinstance(exc,bridge.BoundaryError) or tls.events:
                    put(dest/'unresolved.json',fault)
                    raise
                put(dest/'transport.json',fault)
                if no==1:time.sleep(6)
            else:
                put(raw,dict(utc=utc(),wall=round(time.monotonic()-started,4),public_usage=tls.events,raw=reply))
        record=read(dest/'start.json')
        need(record['sha256']==fp and record['identity']==read(QC/'preflight.json')['identity'],dest)
        if (dest/'transport.json').exists():
            errors.append(read(dest/'transport.json'))
            continue
        z=read(raw)
        text,bill=bridge.unwrap('G',z['raw'])
        events=z['public_usage']
        need(events and events[-1]['window']==475000 and events[-1]['thread']!=sha(''),'model context drift')
        event=events[-1]
        need(event['last']['inputTokens']==bill['input'] and event['last']['outputTokens']==bill['output'],raw)
        need(all(event['last'][k]==event['total'][k] for k in ('inputTokens','outputTokens')),('multiple model calls?',raw))
        need(z['raw']['audit']['agent_items'].count('userMessage')==1,'missing user')
        bill.update(wall=round(z['wall']+sum(e['wall'] for e in errors),4),retries=len(errors),request_sha256=fp,
                    chars=len(prompt),window=event['window'],thread=event['thread'],events=len(events))
        check_file(step/'usage.json',bill,offline)
        need(len(list(step.glob('try*')))==no,step)
        return text,bill
    raise RuntimeError('both attempts failed, review transport')
def perform(shelf,role,m,offline):
    tag=shelf.tag
    path=RUN/tag/role/m
    def save(p,d):check_file(p,d,offline)
    history,material,meta=source(shelf,role,m)
    desk=Desk(shelf,role,m,history,material)
    start=path/'start.json'
    begin=read(start)['started'] if start.exists() else utc()
    base=dict(tag=tag,date=shelf.through,role=role,method=m,previous=meta,started=begin)
    save(start,dict(**base,protocol=digest(LOCK),opening=sha(desk.start),source_hash=sha(material),source_len=len(material)))
    if not offline:print(tag,role,m,"start",begin,flush=True)
    log=[]
    if role=='H' and m=='R':
        ob=desk.fetch(['topic'])
        need(not ob['queued'],'auto topic pages')
        save(path/'opening.json',ob);log.append(ob)
    acc=dict(input=0,output=0,reason=0,cached=0,total=0,retries=0,wall=0)
    delivery=notes=''
    i=0
    while True:
        if acc['total']>=TOKENS or acc['wall']>=SECONDS:status='budget';break
        i+=1
        step=path/f'step{i:03}'
        prompt,folded=desk.prompt(log,acc['total'],acc['wall'])
        save(step/'visibility.json',dict(folded=folded,chars=len(prompt),opening=len(desk.start),thread_input=sha(prompt)))
        text,bill=isolated(prompt,SCHEMA[role],step,offline)
        action=json.loads(text)
        need(set(action)==set(SCHEMA[role]['required']) and isinstance(action['ops'],list)
            and all(isinstance(s,str) for s in action['ops']+[v for k,v in action.items() if k!='ops']),step)
        save(step/'action.json',action)
        for k in ('input','output','cached','reason','retries'):acc[k]+=bill[k]
        acc['total']=acc['input']+acc['output']
        acc['wall']=round(acc['wall']+bill['wall'],4)
        if not offline:print(tag,role,m,i,acc['total'],round(acc['wall'],1),'read' if action['ops'] else 'submit',flush=True)
        if acc['total']>TOKENS or acc['wall']>SECONDS:status='budget';break
        if not action['ops']:
            delivery=action['handoff' if role=='H' else 'order']
            notes=action.get('notes','')
            status='done' if delivery.strip() else 'empty'
            break
        ob=desk.fetch(action['ops'])
        save(step/'observation.json',ob);log.append(ob)
    end=path/'final.json'
    finished=read(end)['finished'] if end.exists() else utc()
    save(end,dict(**base,status=status,finished=finished,steps=i,cost=acc,delivery=delivery,notes=notes))
    need(len(list(path.glob('step*')))==i,'extra steps')
    return digest(end)
def batch(tag,role,offline,shelf,elapsed,prev):
    stage=tag+'.'+role
    sc=QC/(stage+'.start.json')
    done=QC/(stage+'.done.json')
    mapping=read(LOCK)['private'][tag]
    order=list(ORDER[tag]) if role=='H' else mapping['exec_order']
    if not offline and not sc.exists():
        put(sc,dict(utc=utc(),order=order,prev=prev,shelf=shelf.snapshot(),load=elapsed,protocol=digest(LOCK)))
    sch=read(sc)
    need(sch['protocol']==digest(LOCK) and sch['order']==order and sch['prev']==prev and sch['shelf']==shelf.snapshot(),sc)
    if not offline:
        need(not done.exists(),'already completed')
        with ThreadPoolExecutor(2) as pool:
            jobs=[pool.submit(perform,shelf,role,m,False) for m in order]
            for job in jobs:job.result()
    finals={m:perform(shelf,role,m,True) for m in order}
    anon={}
    for m in order:
        f=RUN/tag/role/m/'final.json'
        item=read(f)
        label=mapping[role][m]
        d=dict(id=label,date=shelf.through,delivery=item['delivery'] if item['status']=='done' else '')
        p=BLIND/tag/role/(label+'.json')
        check_file(p,d,offline)
        anon[label]=digest(p)
    need(len(anon)==len(order),'mask')
    check_file(done,dict(tag=tag,role=role,finals=finals,anonymous=anon,protocol=digest(LOCK),schedule=digest(sc)),offline)
    print(stage,'replay, usage and anonymous export OK',flush=True)
    return digest(done)
def run(tag,offline):
    confirm()
    prev=previous(tag)
    if not offline:install()
    t=time.monotonic()
    shelf=Shelf(tag)
    elapsed=round(time.monotonic()-t,5)
    try:
        for role in 'HW':
            done=(QC/(tag+'.'+role+'.done.json')).exists()
            prev=batch(tag,role,offline or done,shelf,elapsed if role=='H' else 0,prev)
    finally:shelf.close()
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('op',choices=['pin','run','verify'])
    ap.add_argument('tag',nargs='?',choices=list(ORDER))
    a=ap.parse_args()
    if a.op=='pin':pin()
    elif a.op=='verify':run(a.tag,True)
    else:
        with (HERE/'.live.lock').open('a') as guard:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(a.tag,False)
