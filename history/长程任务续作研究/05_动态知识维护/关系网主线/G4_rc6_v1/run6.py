from score6 import *
from concurrent.futures import ThreadPoolExecutor
import secrets
F=ROOT/'live'
BATCH=[(9,13),('wrong2','wrong3'),(14,15)]
GATE=ROOT/'offline.gate.json'
def gate():
    x=build();q=scoring(x)
    assert same(q,read(ROOT/'scores.json')) and all(q['gates'].values())
    assert read(V4/'lock.json')['client']==tr.identity()
    def go():
        for sub in [V5/'verify5.py']:
            subprocess.run([sys.executable,'-B',str(sub)],cwd=sub.parent,stdout=subprocess.DEVNULL,check=True)
    go()
    return dict(files=signature(['prediction.lock.json','score6.py','scores.json','run6.py','edge_ref/edges.json','hidden/labels.json']),
            declared=tr.identity(),gates=q['gates'],batch=BATCH,passed=True)
def collect(k,live):
    req=read(LOCK)['jobs'][str(k)]
    old_result=read(act5.path(k))
    old_arm=old_result['arms']['G'];old_id=old_arm['request']
    d,n=prior(k)
    assert d['input']==old_result['input']
    arms={}
    for a in ['P','G']:
        pkt=request(d,infer(d,n if a=='G' else None),a,context5.project(k)['r1'] if k in REAL else [])
        assert same(req[a],{x:y for x,y in pkt.items() if x!='prompt'})
        arms[a]=pkt
    def one(token):
        msg=next(u['prompt'] for u in arms.values() if u['request']==token)
        origin='new';dest=F/str(k)/token
        if token in old_result['unique']:
            u=old_result['unique'][token]
            origin='rc5' if u['origin']=='new' else 'rc4.r2'
            dest=act5.FOLDER/str(k)/token if origin=='rc5' else V4/f'roles/{k}/use'
        elif live and not dest.exists():o.call(dest,msg,OUTPUT,True,0)
        work,bill=o.call(dest,msg,OUTPUT,False,0)
        if origin!='new':assert bill==u['bill'] and work==u['work']
        assert token==bill['request_sha256'] and not set(work['source_ids'])-set(evidence(d['input']))
        assert work['body'].strip()
        return dict(work=work,bill=bill,origin=origin)
    ids=sorted(set(x['request'] for x in arms.values()))
    if live:
        with ThreadPoolExecutor(2) as ex:results=list(ex.map(one,ids))
    else:results=list(map(one,ids))
    ans=dict(zip(ids,results))
    if old_id not in ans:
        u=old_result['unique'][old_id]
        ans[old_id]=dict(work=u['work'],bill=u['bill'],origin='rc5')
    output=dict(arms=dict(G5=old_id,**{a:req[a]['request'] for a in ['P','G']}),unique=ans,
                input=digest(LOCK),prev=digest(act5.path(k)),gate=digest(GATE))
    p=F/str(k)/'results.json'
    if live:put(p,output)
    assert same(output,read(p))
    print(k,[(a,ans[h]['origin'],ans[h]['bill']['count']) for a,h in output['arms'].items()],flush=True)
    return output
def batch(j,live=False):
    assert 1<=j<=3
    if j>1:
        folder=F/f'b{j-1}'
        v=read(folder/'gate.json');assert v['advance'] and v['judge']==digest(folder/'judge.json')
    qs={};refs={};folder=F/f'b{j}';key=folder/'mask.json'
    for k in BATCH[j-1]:
        sol=collect(k,live);raw,_=prior(k)
        for token,answer in sol['unique'].items():
            qs[token]=dict(任务=read(run4.saved(k,'G'))['case'],当期所见=raw['input'],交付=answer['work'])
            refs[token]=[k,[a for a,p in sol['arms'].items() if p==token]]
    if live and not key.exists():put(key,{secrets.token_hex(6):h for h in qs})
    cipher=read(key)
    assert sorted(qs)==sorted(cipher.values())
    for name,d in [('blind',qs),('arm',refs)]:
        obj={alias:d[cipher[alias]] for alias in sorted(cipher)}
        target=folder/(name+'.json')
        if live:put(target,obj)
        assert same(read(target),obj)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='pin':
        put(GATE,gate());print(digest(GATE))
    else:
        assert mode in ('live','check') and same(gate(),read(GATE))
        if mode=='live':tr.install()
        batch(int(sys.argv[2]),mode=='live')
