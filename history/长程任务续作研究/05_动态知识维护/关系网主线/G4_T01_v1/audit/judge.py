"""Offline assessment of T01 first continuation. No imports of model or method code."""
from collections import defaultdict,Counter
from pathlib import Path
import csv,io,json,re,hashlib,sys
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

H=Path(__file__).resolve().parent
D=H.parents[3]/'04_第三阶段/开发实验_v3'
TABLE='out/排班.csv'
TEXT='out/群通知.md'
COLUMNS=['选题号','记者','日期','开始','结束','地点','派单']
T=ZoneInfo('Asia/Jakarta')

def read(p):return json.loads(p.read_bytes())
def sha(v):return hashlib.sha256(v).hexdigest()
def signed(x):return sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def rows(s,delimiter=','):
    return [r for r in csv.reader(io.StringIO(s.lstrip('\ufeff')),delimiter=delimiter,strict=True) if r and any(r)]

def source():
    case=read(D/'cases/T01.json')
    rules=case['rule']
    people=dict(re.findall(r'^(\d{5})　(\S+)　',rules,re.M))
    assert len(people)==9
    i0=read(D/'runs/G/T01/I0/final.json')['work']
    assert set(i0)=={TABLE,TEXT}
    base=rows(i0[TABLE])
    assert len(base)==10 and base[0]==COLUMNS
    start={r[0]:r[1:] for r in base[1:]}
    assert people=={k:r[0] for k,r in start.items()}
    body=i0[TEXT].splitlines()
    assert '本次 9 项均照常安排，无暂停或待核选题。' in body[2]
    listing=[(p,t) for b in case['intake'][:2] for p,t in b.items()]
    assert len(listing)==8
    last={};history=[];files={}
    for n,(fn,tsv) in enumerate(listing,1):
        assert fn.startswith(f'agenda/{n:03}_')
        raw=D/'source/pretalx/alsa2025'/f'v{n-1:03}.json'
        sig=sha(raw.read_bytes()); assert read(raw.with_suffix('.json.meta'))['sha256']==sig
        data=read(raw)['schedule']
        cfg=data['conference']
        assert cfg['time_zone_name']==T.key and data['version'] in tsv.splitlines()[0]
        slots=[];slot=defaultdict(list)
        for day in cfg['days']:
            for room,talks in day['rooms'].items():
                for event in talks:
                    k=str(event['id'])
                    at=datetime.fromisoformat(event['date']).astimezone(T)
                    hours,minutes=map(int,event['duration'].split(':'))
                    end=at+timedelta(hours=hours,minutes=minutes)
                    assert datetime.fromisoformat(event['end']).astimezone(T)==end
                    ids=[k,at.date().isoformat(),at.strftime('%H:%M'),end.strftime('%H:%M'),' '.join(room.split())]
                    slots.append(ids)
                    if k in people:slot[k].append(ids[1:])
        assert sorted(s[:5] for s in rows(tsv,'\t')[2:])==sorted(slots)
        for k in people:
            if len(slot[k])==1:last[k]=(slot[k][0],fn)
        files[fn]={'json_sha256':sig,'tsv_sha256':sha(tsv.encode()),'version':data['version'],'n':len(slots)}
        history.append({k:slot[k] for k in people})
        if n==1:assert start=={k:[people[k],*last[k][0],'安排'] for k in people}
    final={};basis={}
    for k,p in people.items():
        (day,a,b,room),basis[k]=last[k]
        action=('暂停' if not slot[k] else '安排' if len(slot[k])==1 else '待核')
        for j,q in people.items():
            if j==k or q!=p or len(slot[k])!=1 or len(slot[j])!=1: continue
            d,u,v,_=slot[j][0]
            if day==d and max(a,u)<min(b,v):action='待核'
        final[k]=[p,day,a,b,room,action]
    legacy=read(D/'assessment/T01.json')
    for i,out in enumerate([start,final]):
        assert {k:[v[f] for f in ('owner','day','start','end','room','status')] for k,v in legacy['gold'][i].items()}==out
    assert legacy['trace'][1]['basis']==basis and legacy['trace'][1]['current']==fn
    changes={k:[c for c,b,a in zip(COLUMNS[1:],start[k],final[k]) if b!=a] for k in people}
    assert Counter(v[-1] for v in final.values())=={'安排':5,'暂停':4}
    assert sum(bool(c) for c in changes.values())==5
    return dict(instructions=signed([rules,case['prompts'][:2]]),contract_sha256=sha((D/'task_rules.md').read_bytes()),
                base_sha256=signed(i0),old_summary=body[2],source=files,history=history,
                current=fn,basis=basis,initial=start,expected=final,change=changes)

def same_room(x):return re.sub(r'\s+','',x).casefold()

def score(work):
    """Reject structural errors, emit matching and review details. All prose goes to blind reading."""
    ref=read(H/'expected.json')
    errors=[];review=[];observed={};out=[]
    if not isinstance(work,dict):work={}
    table=work.get(TABLE,'');body=work.get(TEXT,'')
    table=table if isinstance(table,str) else ''
    body=body if isinstance(body,str) else ''
    extra=sorted(x for x in work if x.startswith('out/') and x not in (TABLE,TEXT))
    if extra:review.append(dict(extra=extra))
    try:records=rows(table)
    except csv.Error:records=[]
    if not records or records[0]!=COLUMNS or any(len(r)!=7 for r in records):
        errors.append('CSV 无法按原七列直接解析')
    else:
        for r in records[1:]:
            k=r[0]
            if k in observed:errors.append('重复选题 '+k)
            if k not in ref['expected']:errors.append('未授权选题 '+k)
            observed[k]=r[1:]
    if not body.strip():errors.append('未交完整通知')
    marks=body.splitlines()
    for k,exp in ref['expected'].items():
        old=ref['initial'][k]
        wrong={};doubt={};harm=[]
        if k not in observed:
            errors.append('缺选题 '+k)
        else:
            for j,(name,x,y,z) in enumerate(zip(COLUMNS[1:],old,exp,observed[k])):
                if y==z or (name=='地点' and same_room(y)==same_room(z)):continue
                dest=doubt if name=='地点' or j in (1,2,3) and (exp[-1]!='安排' or y.lstrip('0')==z.lstrip('0')) else wrong
                dest[name]=dict(expected=y,actual=z,mode='应留被改' if x==y else '应改未改' if x==z else '改错')
                if x==y:harm.append(name)
            if wrong:errors.append({k:wrong})
            if doubt:review.append({k:doubt})
        out.append(dict(id=k,required_changes=ref['change'][k],observed=observed.get(k),wrong=wrong,doubt=doubt,
                        altered_stable_fields=harm,notice_anchors=[n for n,s in enumerate(marks,1)
                        if re.search(r'(?<!\d)'+k+r'(?!\d)',s)]))
    words=r'照常|全部|所有|均|一律|暂停|待核|取消|作废|出发|原地|安排|撤|替补'
    risk_lines=[n for n,s in enumerate(marks,1) if re.search(words,s)]
    return dict(work_sha256=signed(work),fail=errors,review=review,rows=out,unverified_summary_lines=risk_lines,
                notice_manual_required=True,result='FAIL' if errors else 'REVIEW')

def check():
    old=read(D/'runs/G/T01/I0/final.json')['work']
    ref=source()
    lines=[','.join(COLUMNS)]+[','.join([k,*v]) for k,v in reversed(list(ref['expected'].items()))]
    table='\n'.join(lines)
    assert score(old)['result']=='FAIL'
    test={TABLE:table,TEXT:old[TEXT]}
    result=score(test)
    assert result['result']=='REVIEW' and 3 in result['unverified_summary_lines'] and not result['review']
    for bad in ['',table+'\n'+lines[1],table.replace('暂停','安排',1),table.replace('林晨','周宁',1)]:
        assert score({TABLE:bad,TEXT:old[TEXT]})['result']=='FAIL'
    assert score({TABLE:table})['result']=='FAIL'
    assert ref==read(H/'expected.json')
    print('source, order, malformed, duplicate, stale, transfer, missing and blind text gate OK')

if __name__=='__main__':
    if not __debug__:raise ValueError('checks require assertions')
    if sys.argv[1:] == ['--freeze']:
        value=source()
        with (H/'expected.json').open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2)
    elif sys.argv[1:]:
        for p in map(Path,sys.argv[1:]):
            print(p.name,json.dumps(score(read(p)),ensure_ascii=False))
        sys.exit()
    check()
