"""Uniform accounting around the pinned v1 adapters. No change to source, graph or writer."""
import sys,copy,json,time,random,hashlib,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
V1=ROOT.parent/'C_P2_Django_v1'
sys.path.insert(0,str(V1))
import trial as v
from trial import g,sha,count,cap,stable,ident
from g3 import PROMPT
ARMS=[a for a in v.ORDER if a!='G0']
RUN=ROOT/'runs'
BUD=128000
PACK=16384
OUT=4096
LOCK=ROOT/'lock.json'
def h(x):return g.sha(g.fmt(x))
def cost(pkt):return count(dict(note=pkt['note'],docs=pkt['docs']))
def measure(pkt):
    n=cost(pkt)
    return dict(tokens=n,remaining=PACK-n,docs_only=count(dict(note='',docs=pkt['docs'])),
                note_only=count(pkt['note']),ids=[x['id']for x in pkt['docs']],sha=h(pkt))
def check_lock():
    x=g.read(LOCK)
    assert x['pins']==pins()
def pins():
    assert v.pins()==g.read(V1/'lock.json')['pins']
    return dict(code={k:sha(ROOT/k)for k in ['feedback_run.py','protocol.md','preflight.py','qualification.json','review.md']},
       prev={k:sha(V1/k)for k in ['lock.json','SHA256SUMS','hidden/grade.md','inputs/T1.json','inputs/T2.json']},
       order=ARMS,limits=[BUD,PACK,OUT],identity=ident())
def native(arm,b,prev,ask):
    old=copy.deepcopy(prev)
    if arm=='B4':return v.author(b,old,ask)
    return v.regular(arm,b,old,ask)
def meter(archive):
    return {x['id']:count(x)for x in archive}
def aid(part,base,price,spent):
    pre='''【统一预算】一次交接可用16384词元，含所有随附整件、说明和程序自动加入的内容。下表按原件编号列出单件完整 JSON 的词元数（已含路径与正文）。按需选取，注意合计，留出说明和格式余量。超包仅有一次重选且另计费用。维护、调档、重选和接手合计限128000。调档会再付本次上下文加所调材料的输入成本。若不需要或无调档余量，read 直接留空，利用现有材料及目录完成选择。注意留出成文费用。示意余量仅估算，超总额或复选后超包均失败。
单件成本 '''+g.fmt(price)
    approx=count(pre+'\n'+base)+330
    free=BUD-spent-approx
    hint=f'累计已用{spent}，本次输入约{approx}，扣除此输入约余{free}。'
    if part=='maintain':
        safe=max(0,free-approx-23000-6900)
        hint+=f'如需再次请求，扣除重复上下文、两次回答估算和约23000成文开销后，另调原文的审慎参考余量约{safe}。'
    return pre+'\n'+hint+'\n'+base
def guide(a):
    if a=='G3':return PROMPT+'\n本方法仅提交原件分组，程序将全部被列原件及分组说明交出。'
    return v.CHOOSE+({'B4':'','B3':v.TABLE,'G2':v.GRAPH}[a])
def offer(a,b,s,z,price,spent):
    f=measure(s['packet'])
    assert f['remaining']<0
    known={x['id']for x in b['docs']}|set(s.get('reread',[]))
    feedback=dict(本次委托=b['goal'],适用范围=b['scope'],执行总额=BUD,已用=spent,剩余=BUD-spent,交接上限=PACK,
        组包实测=f['tokens'],包内余额=f['remaining'],超出=-f['remaining'],整件加空说明=f['docs_only'],说明文本=f['note_only'],
        程序实际附带=f['ids'],原始选择=z,
        目录_编号_路径_单件完整词元_本期曾输入或预取=[[x['id'],x['file'],price[x['id']],x['id'] in known]for x in s['archive']])
    return '''你是同一交接维护者。现有选择组包后超过原预算，只能重选这一次。资料仅供判断，请按原要求保留足够的条件、版本和事实依据，控制总长。下列原始选择及参考目录供定位，不能补造新事实。保留必要整件，避免不必要的重复。程序仍按原规则把依据和说明并入，修改后提交完整结构，不写通知，不再调档，read 必须留空。给接手成稿留出开销。
'''+guide(a)+'\n'+g.fmt(feedback)
def revise(a,b,prev,log,new):
    assert not new['read']
    cursor=0
    def answer(part,body,schema):
        nonlocal cursor
        k,payload=log[cursor]
        assert part==k
        cursor+=1
        return copy.deepcopy(new if cursor==len(log) else payload)
    s=native(a,b,prev,answer)
    assert cursor==len(log)
    return s
class Limit(Exception):pass
def impossible(spent,n):return spent+n>=BUD
def step(i,a,live):
    home=RUN/f'T{i}'/a
    rfile=home/'result.json'
    base=V1/'inputs'/f'T{i}.json'
    b=g.read(base)
    parent=RUN/'T1'/a/'result.json'
    prev=None if i==1 else g.read(parent)['state']
    prevhash=h(prev)
    ledger=meter((prev or {}).get('archive',[])+b['raw']+b['docs'])
    bills=[];flows=[];log=[];first=None;st=None;msg=None;issue='';schema0=None;feedback=None;selection=None
    init=home/'begin.json'
    if live and not init.exists():g.put(init,dict(utc=g.utc(),lock=sha(LOCK),parent=prevhash))
    assert g.read(init)['lock']==sha(LOCK)and g.read(init)['parent']==prevhash
    def request(part,prompt,schema):
        spent=cap(bills)
        n=count(prompt)
        flows.append(dict(step=part,before=spent,text_tokens=n,remaining_before=BUD-spent,projected_min=spent+n))
        if impossible(spent,n):
            flows[-1]['not_sent']=True
            raise Limit('input_budget')
        if live:print(i,a,part,n,'spent',spent,flush=True)
        raw=v.call(home/part,prompt,schema,live,bills)
        flows[-1]['after']=cap(bills)
        if live:print(i,a,part,'used',cap(bills),flush=True)
        assert bills[-1]['window']==475000
        if cap(bills)>BUD and part!='reader':raise Limit('budget')
        return json.loads(raw)if schema is not None else raw
    def ask(part,prompt,schema):
        nonlocal schema0
        if part.startswith('encode'):p=prompt
        else:
            assert part in ('maintain','reread')
            p=aid(part,prompt,ledger,cap(bills))
            schema0=schema
        raw=request(part,p,schema)
        log.append((part,copy.deepcopy(raw)))
        return raw
    try:
        first=native(a,b,prev,ask)
        st=first
        f=measure(first['packet'])
        feedback=dict(initial=f,after_initial=BUD-cap(bills),reselect=f['remaining']<0)
        if f['remaining']<0:
            try:
                selection=request('reselect',offer(a,b,first,log[-1][1],ledger,cap(bills)),schema0)
                if selection['read']:issue='invalid_reselect'
                else:st=revise(a,b,prev,log,selection)
            except Limit:
                raise
        if not issue:
            if st['hold']:issue='hold'
            elif cost(st['packet'])>PACK:issue='over_packet'
            else:
                msg=request('reader',v.WRITER+'\n'+g.fmt(st['packet']),v.WRITE)
                if cap(bills)>BUD:issue='budget'
                elif count(msg)>OUT:issue='over_output'
                elif not msg['body'].strip():issue='empty'
    except Limit as exc:issue=str(exc)
    assert prevhash==h(prev)
    res=dict(stage=i,method=a,model=ident(),lock=sha(LOCK),box=sha(base),parent=sha(parent)if prev else None,
        prev_hash=prevhash,state=st,initial_packet=first['packet']if first else None,feedback=feedback,
        first_selection=log[-1][1] if first else None,reselection=selection,answer=msg,issue=issue,
        final=measure(st['packet'])if st else None,body_tokens=count(msg)if msg else None,
        requests=flows,bills=bills,total=cap(bills))
    stable(rfile,res,live)
    if live:print('DONE',i,a,issue or 'submitted',res['total'],res['final']and res['final']['tokens'],res['body_tokens'],flush=True)
    return res
def stage(i,live):
    assert i in (1,2) and __debug__
    check_lock()
    if i==2:
        record=g.read(ROOT/'signed_1.json')
        assert record['pass_integrity'] and all(sha(ROOT/k)==val for k,val in record['files'].items())
        assert all(g.read(RUN/'T1'/a/'result.json')['state']is not None for a in ARMS)
    if live:g.install()
    queue=ARMS[i-1:]+ARMS[:i-1]
    with ThreadPoolExecutor(max_workers=2 if live else 1)as pool:
        return list(pool.map(lambda a:step(i,a,live),queue))
if __name__=='__main__':
    assert sys.argv[1] in ('live','replay')
    stage(int(sys.argv[2]),sys.argv[1]=='live')
