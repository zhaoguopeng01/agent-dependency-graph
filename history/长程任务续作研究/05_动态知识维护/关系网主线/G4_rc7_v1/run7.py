from revise7 import *
from concurrent.futures import ThreadPoolExecutor
import secrets
F=H/'live'
BATCH=[(9,13),('wrong2','wrong3'),(14,15)]
GATE=H/'offline.gate.json'
def gate():
    q=rebuilt();out=rating(q)
    assert same(out,read(H/'r1.scores.json')) and all(out['tests'].values())
    assert same(semantic7.lock(),read(H/'semantic/lock.json'))
    assert same(score(read(LOCK)),read(H/'scores.json'))
    return dict(files=sig(['r1.lock.json','r1.scores.json','run7.py','decision7.py','sensitivity/labels.json','edge_review/labels.json','edge_review/rubric.md']+['semantic/'+str(k)+'/record.json' for k in REAL]),model=tr.identity(),batches=BATCH,passed=out['tests'])
def collect(k,live):
    d,n=prior(k)
    g,r=infer(d,archive(k),n)
    req=read(PIN)['jobs'][str(k)]
    msgs={}
    for group in ['S','F','G']:
        z=job(d,r,g,group)
        assert same(req[group],{y:w for y,w in z.items() if y!='prompt'})
        msgs[z['request']]=z['prompt']
    def one(token):
        dest=F/str(k)/token
        if k in (14,15):
            old=run6.collect(k,False)
            assert token==old['arms']['G']
            u=old['unique'][token];return dict(work=u['work'],bill=u['bill'],origin='archive')
        if live and not dest.exists():o.call(dest,msgs[token],OUTPUT,True,0)
        work,bill=o.call(dest,msgs[token],OUTPUT,False,0)
        assert token==bill['request_sha256'] and not set(work['source_ids'])-set(evidence(d['input']))
        assert work['body'].strip()
        return dict(work=work,bill=bill,origin='new')
    tokens=sorted(msgs)
    if live:
        with ThreadPoolExecutor(2) as ex:results=list(ex.map(one,tokens))
    else:results=list(map(one,tokens))
    output=dict(arms={k:p['request'] for k,p in req.items()},unique=dict(zip(tokens,results)),pin=digest(PIN),gate=digest(GATE))
    p=F/str(k)/'results.json'
    if live:put(p,output)
    assert same(output,read(p))
    print('delivery',k,[a['bill']['count'] for a in results],flush=True)
    return output
def batch(j,live=False):
    assert 1<=j<=3
    if j>1:
        folder=F/f'b{j-1}'
        v=read(folder/'gate.json');assert v['advance'] and v['judge']==digest(folder/'judge.json') and v['blind']==digest(folder/'blind.json')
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
    if j==3:
        origin=V6/'live/b3';past=read(origin/'blind.json')
        labels={key:read(origin/'judge.json')[next(p for p,val in past.items() if val==q)] for key,q in read(folder/'blind.json').items()}
        if live:put(folder/'judge.json',labels)
        assert same(read(folder/'judge.json'),labels)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='pin':
        put(GATE,gate());print(digest(GATE))
    else:
        j=int(sys.argv[2]);assert mode in ('live','check','replay') and same(gate(),read(GATE))
        if mode=='live':
            assert j<=2;tr.install()
        if mode=='replay':assert j==3
        batch(j,mode!='check')
