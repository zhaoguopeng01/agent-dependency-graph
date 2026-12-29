"""Early strong-model screen, checked independently after each project pair.
Same schedule and immutable outputs as primary.py. No batch release for Qwen is inferred.
"""
from primary import *
from primary_release import billcheck
from visibility import rule
from verify_delivery import inspect
from reading import norm
import re
EARLY=ROOT/'sol-first'
EL=EARLY/'screen.lock.json'
def sig():
    return dict(plan=sha(CORE.read_bytes()),script=sha(Path(__file__).read_bytes()),memo=sha((ROOT/'Sol先行核查.md').read_bytes()))
def orderG(n):
    assert 1<=n<=6
    v=verify2();plan=read(CORE)
    assert plan['signature']==plan_digest()
    assert sig()==read(EL)['signature']
    seq=plan['schedule'][str(n)]['G']
    assert seq==[t for t in v['schedule'][str(n)]['G'] if (t[1] in PRIMARY or n==1)]
    return seq
def flags(c,i,text,ref):
    t=text.replace(chr(96),'')
    warnings=[]
    if c[0]=='S':
        for k,val in ref.items():
            hits=[l for l in t.splitlines() if k in l.casefold() and re.search(r'(?<!\d)'+re.escape(val)+r'(?![\d.])',l)]
            if not hits:warnings.append(k+' '+val)
        for title,pat in [('核对','node|wheel|python|运行时|制品|版本'),('验证','smoke|启动|验证|冒烟|运行|import|导入|执行|安装|测试'),('回退','停|回滚|复原|回退|恢复|还原|退回|禁止|保留')]:
            if not re.search(pat,t,re.I):warnings.append(title)
    else:
        owners=sorted({v[0] for v in ref.values()});who='';found={}
        for l in t.splitlines():
            persons=[p for p in owners if p in l]
            if len(persons)==1:who=persons[0]
            elif len(persons)>1:who=''
            for k in re.findall(r'(?<!\d)(\d{5})(?!\d)',l):
                if k not in ref:warnings.append('额外 '+k);continue
                if k in found:warnings.append('重复 '+k)
                found[k]=l
                a=ref[k]
                if a[0]!=who:warnings.append('人员 '+k)
                if a[-1]=='安排':
                    if a[1][5:] not in l or a[2] not in l or norm(a[4]) not in norm(l):warnings.append('地点时间 '+k)
                    if re.search('暂停|撤单|待核|不用出发',l):warnings.append('状态 '+k)
                elif a[-1] not in l:warnings.append('暂停 '+k)
        if set(found)!=set(ref):warnings+=['缺失 '+s for s in sorted(set(ref)-set(found))]
    return warnings
def check(n):
    seq=orderG(n);m='G'
    folder=EARLY/str(n);rows=[];keys=[];timing=[];v={}
    for c,k in seq:
        p=pathfor(m,c,k);z=read(p/'final.json');item=replay(m,c,k);v[c,k]=item
        gate(n,m,c,k,z)
        for j in range(1,z['steps']+1):billcheck(p/f'step{j:03d}',m)
        first=read(p/'step001/try1/start.json')['utc']
        assert first<z['finished'] and (not timing or timing[-1]<=first)
        timing.append(z['finished'])
        i=int(k[-1]);raw=brief(z['work'],c);ref=rule(c,i);f=inspect(c,i,z['work'])
        w=flags(c,i,raw,ref)
        bad=bool(z['status']!='done' or f['fail'] or f['review'] or w)
        token=sha('first-sign-off|'+item['sha256'])[:10]
        rows.append(dict(code=c,i=i,token=token,text=raw,ref=ref,file=f,alert=w,review=bad,reply=z['reply'],status=z['status']))
        keys.append(dict(code=c,key=k,token=token,sha256=item['sha256'],cost=z['cost'],status=z['status'],steps=z['steps']))
    for c in (f'S{n:02d}',f'T{n:02d}'):
        for attr in ('parents','state','common'):assert v[c,'M1'][attr]==v[c,'B1'][attr]
    for sub in ('initial','first','post'):check_stage(m,n,sub,seq)
    put(folder/'anonymous.json',sorted(rows,key=lambda d:d['token']))
    put(folder/'index-private.json',keys)
    print('replayed',n,len(rows),'flagged',sum(t['review'] for t in rows),flush=True)
    overview(n)
def overview(n):
    f=EARLY/str(n);rows=read(f/'anonymous.json')
    print(sha((f/'anonymous.json').read_bytes()),len(rows))
    for r in rows:
        if r['review']:print(r['token'],r['code'],r['i'],r['status'],r['file']['fail'],r['file']['review'],r['alert'])
    for c in sorted({t['code'] for t in rows}):
        r=sorted((t for t in rows if t['code']==c),key=lambda v:(v['i'],v['token']))
        print(c,'sample',r[0]['token'],r[-1]['token'])
def releaseG(n,digest,checks):
    seq=orderG(n);f=EARLY/str(n)
    rows=read(f/'anonymous.json')
    assert sha((f/'anonymous.json').read_bytes())==digest and len(rows)==len(seq)
    assert len(checks['note'])>15
    assert all(r['token'] in checks['overrides'] for r in rows if r['review'])
    counts={r['token']:checks['overrides'].get(r['token'],dict(eligible=True,note='核心字段一致')) for r in rows}
    assert all(v['eligible'] in [True,False,None] and v['note'] for v in counts.values())
    out=dict(signature=sig(),anonymous=digest,subjects=sha((f/'index-private.json').read_bytes()),previous=sha((EARLY/str(n-1)/'checked.json').read_bytes()) if n>1 else None,
             note=checks['note'],fields=counts)
    put(f/'checked.json',out)
    print('separate technical screen',n,dict(Counter(r['eligible'] for r in counts.values())))
def previous_ok(n):
    prev=None
    for j in range(1,n+1):
        seq=orderG(j);f=EARLY/str(j);t=read(f/'checked.json')
        assert t['signature']==sig() and t['previous']==prev and t['anonymous']==sha((f/'anonymous.json').read_bytes())
        assert t['subjects']==sha((f/'index-private.json').read_bytes())
        for z,(c,k) in zip(read(f/'index-private.json'),seq):
            assert (z['code'],z['key'])==(c,k) and sha((pathfor('G',c,k)/'final.json').read_bytes())==z['sha256']
        prev=sha((f/'checked.json').read_bytes())
    return prev
def screen(n):
    assert 2<=n<=6
    seq=orderG(n);previous_ok(n-1);identity('G');print(rates(),flush=True)
    # Coordination with the first batch's original anonymous review thread.
    for j,(c,k) in enumerate(seq):
        p=pathfor('G',c,k)
        if (p/'final.json').exists():continue
        if not (MASK/'1/report.json').exists():
            rem=sum(not (pathfor('Q',u,v)/'final.json').exists() for u,v in read(CORE)['schedule']['1']['Q'])
            if rem<=2:
                print('waiting for first joint review before next Sol full handoff',flush=True);return
        with mutex('G'):
            z=continued('G',c,k)
            checked_gate(n,'G',c,k,z)
        if j==1:check_stage('G',n,'initial',seq)
        if j==5:check_stage('G',n,'first',seq)
    check(n)
def print_item(n,prefix):
    for z in read(EARLY/str(n)/'anonymous.json'):
        if z['token'].startswith(prefix):
            print(z['token'],z['code'],z['i'],fmt(z['ref']),z['text'],z['reply'],z['file']['fail'],z['file']['review'])
if __name__=='__main__':
    operation=sys.argv[1];n=int(sys.argv[2])
    if operation=='seal':
        verify2();put(EL,dict(utc=utc(),signature=sig()));check(n)
    elif operation=='run':screen(n)
    elif operation=='check':check(n)
    elif operation=='show':overview(n)
    elif operation=='release':releaseG(n,sys.argv[3],json.load(sys.stdin))
    elif operation=='docs':
        for v in sys.argv[3:]:print_item(n,v)
    elif operation=='brief':
        for z in read(EARLY/str(n)/'anonymous.json'):print(z['token'],z['code'],z['i'],z['reply'][:145])
    elif operation=='verify':print(previous_ok(n))
