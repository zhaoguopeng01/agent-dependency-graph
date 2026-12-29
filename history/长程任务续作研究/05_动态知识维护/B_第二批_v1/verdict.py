"""Masked dual review. Do not propagate review feedback to subsequent deliveries."""
import argparse,copy,json,subprocess,sys
from datetime import datetime
from cite import rubric
from trial import HERE,QC,ORDER,RUN,MASK,LOCK,digest,depend,confirm,put,utc,load,need,prereq
RATING=HERE/'ratings'
RECEIPTS=HERE/'checks/receipts'
def parse(code):
    p,t=code.split('-')
    return p,int(t)
def unique(path):
    def build(seq):
        d=dict(seq)
        need(len(d)==len(seq),f"评分重复键 {path}")
        return d
    return json.loads(path.read_bytes(),object_pairs_hook=build)
def valid_item(row,kind):
    need(set(row)=={"semantic","trace","change","why","where"} and
         all(type(v)==str and v.strip() for v in row.values()),str(row))
    need(row["semantic"] in ("ok","missing","wrong","unclear") and row["trace"] in
        ("supported","partial","missing","unsupported","unclear","na"), row)
    need(row['change'] in ([kind] if kind in ("initial","keep") else ("current","independent","stale","unshown")),row)
def reader(code,name):
    p,t=parse(code)
    ids=load(MASK/(code+'.json'))['answers']
    data=unique(RATING/name/(code+'.json'))
    key=rubric(p,t)
    need(set(ids)==set(data),("匿名编号不符",name))
    for i,d in data.items():
        need(set(d)=={"items","critical","extra"} and set(d["items"])==set(key),(i,"缺少判断"))
        need(type(d['critical'])==list and all(type(x)==str and x.strip() for x in d["critical"]),i)
        for k,row in d["items"].items():valid_item(row,key[k]['change'])
        need(type(d["extra"])==list,i)
        for row in d["extra"]:
            need(set(row)=={"where","claim","basis","why"} and row['basis'] in
                  ("direct","inferred","weak","contradicted") and all(type(s)==str and s.strip() for s in row.values()),row)
    return data
def compare(code):
    a,b=[reader(code,k) for k in ("A","B")]
    diffs={}
    for i,d in a.items():
        for k,u in d["items"].items():
            v=b[i]['items'][k]
            if any(u[j]!=v[j] or u[j]=="unclear" for j in ('semantic','trace','change')):
                diffs[i+"."+k]=[u,v]
        if d["critical"] or b[i]['critical'] or any(x['basis']=="contradicted" for src in (d,b[i]) for x in src["extra"]):
            diffs[i+".critical"]=[dict(critical=src["critical"],extra=[v for v in src["extra"] if
                v["basis"]=="contradicted"]) for src in (d,b[i])]
    return a,b,diffs
def resolve(code):
    a,b,diff=compare(code)
    p,t=parse(code);key=rubric(p,t)
    adj=unique(RATING/"裁定"/(code+".json"))
    need(adj['batch']==code and adj["check"].strip() and adj['qc']=="cleared" and adj['extras'].strip(),"请保留审查决定")
    cases=adj["decisions"]
    need(set(diff)<=set(cases),("未裁定",set(diff)-set(cases)))
    records={i:dict(items=copy.deepcopy(v['items']),critical=v['critical'],
            extraA=v["extra"],extraB=b[i]["extra"]) for i,v in a.items()}
    for name,x in cases.items():
        i,k=name.split('.')
        need(x['why'].strip(),"需裁查依据")
        if k=="critical":
            need(type(x["critical"])==list and all(isinstance(s,str) and s.strip() for s in x['critical']),x)
            records[i]['critical']=x['critical']
        else:
            row={**a[i]['items'][k],**x}
            valid_item(row,key[k]["change"])
            records[i]["items"][k]=row
    return records,diff
def grade(doc,done):
    content=done and not doc['critical'] and all(r['semantic']=='ok' for r in doc['items'].values())
    grounded=content and all(r["trace"]=="supported" for r in doc['items'].values())
    definite=not done or bool(doc['critical']) or any(r['semantic'] in ('missing','wrong') or
        r['trace'] in ('partial','missing','unsupported','na') for r in doc['items'].values())
    return dict(content=bool(content),passed=bool(grounded),status='pass' if grounded else 'fail' if definite else 'unresolved')
def technical(code):
    confirm()
    p,t=parse(code)
    path=QC/(code+'.done.json')
    a=load(path)
    d=load(QC/(code+'.start.json'))
    prev=prereq(code)
    need(d["previous"]==prev and a['protocol']==d['protocol']==digest(LOCK)
         and a['schedule']==digest(QC/(code+'.start.json')) and a["anonymous"]==digest(MASK/(code+'.json')),code)
    batch=load(RECEIPTS/(code+'.json'))
    need(batch['version']==d['archive']['version'] and batch['stage']==t and batch['project']==p,"独立回执的时点不符")
    ident=load(MASK/'private'/(code+'.json'))
    answers=load(MASK/(code+'.json'))['answers']
    intervals=[];calls=[]
    date=datetime.fromisoformat
    for m,r in batch["methods"].items():
        loc=RUN/p/m/str(t)/"final.json";out=load(loc)
        need(digest(loc)==a["finals"][m]==r['final_sha256'] and r['cost']==out['cost'] and
             r['calls']==out['steps'] and answers[ident[m]]==out["handoff"],m)
        need(date(d['utc'])<=date(out['started']),m)
        intervals.extend([(out["started"],1),(out["finished"],-1)])
        for step in r["steps"]:calls.extend([(step['started'],1),(step['finished'],-1)])
    def concurrent(rows):
        n=peak=0
        for stamp,delta in sorted(rows):
            n+=delta;peak=max(peak,n)
            need(0<=n<=d['parallel'],(code,stamp,n))
        need(n==0,code)
        return peak
    key={'batch':code,'anonymous':a['anonymous'],'manifest':a['protocol'],'receipt':digest(RECEIPTS/(code+'.json')),
        'active_seconds':round((date(max(intervals)[0])-date(d['utc'])).total_seconds(),6),
        'job_peak':concurrent(intervals),'request_peak':concurrent(calls)}
    put(QC/(code+'.technical.json'),key)
    return batch
def release(code):
    x=technical(code)
    p,t=parse(code)
    decisions,disagreements=resolve(code)
    readers=[reader(code,k) for k in ('A','B')]
    aliases=load(MASK/'private'/(code+'.json'))
    paths=[LOCK,QC/(code+'.start.json'),QC/(code+'.done.json'),QC/(code+'.technical.json'),MASK/(code+'.json'),
          MASK/"private"/(code+'.json'),RECEIPTS/(code+'.json'),
          *[RATING/k/(code+'.json') for k in ('A','B','裁定')],HERE/"verdict.py"]
    i=list(ORDER).index(code)
    if i:paths.append(QC/(list(ORDER)[i-1]+'.accepted.json'))
    summary={}
    for m,ident in aliases.items():
        paths.append(RUN/p/m/str(t)/'final.json')
        done=x["methods"][m]["status"]=="done"
        doc=decisions[ident]
        results=grade(doc,done)
        summary[m]=dict(id=ident,**results,grounded=sum(r["semantic"]=="ok" and r["trace"]=="supported"
            for r in doc["items"].values()),semantic=sum(r["semantic"]=="ok" for r in doc["items"].values()),
            critical=doc["critical"],readers=[grade(v[ident],done)["status"] for v in readers])
    f=QC/(code+'.resolved.json')
    put(f,dict(batch=code,summary=summary,decisions=decisions,disagreements=disagreements))
    paths.append(f)
    dest=QC/(code+'.accepted.json')
    stamp=load(dest)['utc'] if dest.exists() else utc()
    put(dest,dict(batch=code,qc="cleared",utc=stamp,files=depend(paths)))
    print(code,"分歧",len(disagreements),"签收",digest(dest))
    for m,s in summary.items():print(m,s['status'],s['semantic'],s['grounded'],s['readers'])
if __name__=="__main__":
    pars=argparse.ArgumentParser()
    pars.add_argument("op",choices=['diff','tech','release','checkA','checkB'])
    pars.add_argument("code",choices=list(ORDER))
    a=pars.parse_args()
    if a.op=='tech':
        row=technical(a.code);print(a.code,row["totals"],row["all_done"])
    if a.op=="release":release(a.code)
    if a.op=="diff":print(json.dumps(compare(a.code)[2],ensure_ascii=False,indent=1))
    if a.op.startswith('check'):print(a.op,len(reader(a.code,a.op[-1])))
