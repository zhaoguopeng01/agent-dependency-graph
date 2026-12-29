"""Read frozen three-group material, use same thread once for byte-identical writing requests."""
from relation4 import *
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
ARM='FSG'
LOCK=P/'lock.json'
BATCH={'preview':[1,2,3],'carry':['wrong2','correct2','wrong3','correct3'],'research':[7,8,9],'parent':[10,11,12,13],'authority':[15],'regression':[14,4,5,6]}
ALL=sum(BATCH.values(),[])
def pins():
    files=[P/x for x in ('base4.py','relation4.py','run4.py','protocol.md')]
    return dict(parent=parent(),version='G4-rc4',client=tr.identity(),schedule=BATCH,
        files={p.name:digest(p) for p in files},legacy=digest(OLD/'lock.json'),trial=digest(Path(tr.__file__)),
        claims=[digest(OLD/'grade'/s) for s in ['text.md','science.md','maven.md']])
def root(k):return P/'runs'/str(k)
def saved(k,a):return root(k)/(a+'.json')
def ident(k):return k if isinstance(k,int) else int(k[-1])
def context(k,a):
    cid,t=o.TASKS[ident(k)-1];c=o.inputs()[cid]
    graph=Graph(cid)
    state=c['initial'];refs=[];prev=None
    for j in range(1,t):
        if isinstance(k,str):
            work=prior(k[:-1]);prev=sha(fmt(work))
        else:
            v=stepnum(cid,j)
            p=saved(v,a)
            assert read(root(v)/'gate.json')['files'][a]==digest(p)
            r=read(p)
            assert r['prev']==prev and r['input']==make(c,j,state)
            work=r['work'];prev=digest(p)
        if a=='G':
            pv=make(c,j,state)
            snap=graph.take(pv,j)
            assert snap==direct(pv,j,refs,True)
            graph.attach(work['body'],work['source_ids'],j)
            if not isinstance(k,str):assert fmt(graph.n.trace)==fmt(r['trace'])
        state=work['body'];refs=work['source_ids']
    v=make(c,t,state)
    rec=dict(k=k,case=cid,t=t,group=a,prev=prev,input=v,refs=refs,version=digest(LOCK))
    if a=='F':pkt=None;hx={};cs=[];ev={}
    elif a=='S':pkt,hx,cs,ev=direct(v,t,refs,False)
    elif a=='G':
        pkt,hx,cs,ev=graph.take(v,t)
        assert (pkt,hx,cs,ev)==direct(v,t,refs,True)
        view=graph.current_at(t)
        assert view=={s:sorted(n for n,ids in graph.hints.items() if s in ids) for s in set(sum(graph.hints.values(),[]))}
        rec['current']=view
    pkg=count(dict(本次材料=v,核对附注=pkt))
    assert pkg<=16384
    prompt=final_prompt(v,pkt)
    rec.update(packet=pkt,package=pkg,conditions=cs,trigger=ev,review=hx,request=sha(fmt(B.request('G',prompt,OUTPUT))))
    return rec,graph,prompt
def run_step(k,live):
    if live:assert not (root(k)/'gate.json').exists()
    entries={a:context(k,a) for a in ARM}
    assert all(dict(entries[a][0]['input'],上一份工作稿='')==dict(entries['F'][0]['input'],上一份工作稿='') for a in ARM)
    if isinstance(k,str) or entries['G'][0]['t']==1:assert entries['F'][0]['input']==entries['G'][0]['input']==entries['S'][0]['input']
    shared={};data={}
    for a,(r,net,p) in entries.items():
        token=r['request']
        if a=='F' and isinstance(k,int):
            loc=o.spot(k,'F')/'use';source='parent'
            old=read(loc.parent/'receipt.json')
            assert old['visible']==r['input'] and old['writer']==read(loc.parent/'receipt.json')['writer']
            assert old['bill']['use']['request_sha256']==token
        else:
            loc=root(k)/token;source='new'
        if token not in shared:shared[token]=(loc,source,p)
        else:assert shared[token]==(loc,source,p)
    def fetch(pair):
        token,(loc,source,p)=pair
        if source=='parent':assert loc.exists()
        record=loc/'usage.json'
        if loc.is_dir() and not record.is_file():raise RuntimeError('inspect incomplete receipt '+str(loc))
        if live and not record.exists():
            assert source=='new'
            o.call(loc,p,OUTPUT,True,0)
        work,bill=o.call(loc,p,OUTPUT,False,0)
        assert bill['request_sha256']==token
        return token,(work,bill,source)
    if live:
        with ThreadPoolExecutor(2) as ex:results=dict(ex.map(fetch,list(shared.items())))
    else:results=dict(fetch(z) for z in shared.items())
    assert len(set(b['thread'] for w,b,s in results.values()))==len(results)
    for a,(r,n,p) in entries.items():
        ans,b,source=results[r['request']]
        r.update(work=ans,bill=b,origin=source,unbound=sorted(set(ans['source_ids'])-set(evidence(r['input']))))
        if source=='parent':assert ans==old['writer'] and b==old['bill']['use']
        if a=='G':
            n.attach(ans['body'],ans['source_ids'],r['t'])
            assert n.n.links_at(len(n.n.trace))==dict(n.n.links)
            r['trace']=n.n.trace
            for j in range(1,r['t']+1):
                if j==r['t']:assert n.current_at(j)==r['current']
                elif isinstance(k,int):assert n.current_at(j)==read(saved(stepnum(r['case'],j),'G'))['current']
        data[a]=r
        f=saved(k,a)
        if live and not f.exists():put(f,r)
        assert fmt(r)+'\n'==f.read_text()
    g=dict(k=k,lock=digest(LOCK),files={a:digest(saved(k,a)) for a in ARM})
    if live:put(root(k)/'gate.json',g)
    assert read(root(k)/'gate.json')==g
    print(k,[(a,x['bill']['count'],len(x['conditions']),len(x['review']),x['unbound']) for a,x in data.items()],len(results),flush=True)
    return data
if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op=='freeze':
        assert not LOCK.exists();put(LOCK,pins());print(digest(LOCK));sys.exit()
    assert read(LOCK)==pins()
    if op=='live':tr.install()
    else:assert op=='check'
    for arg in args:
        k=int(arg) if arg.isdigit() else arg
        assert k in ALL
        if op=='live':
            j=ALL.index(k)
            if j>0:run_step(ALL[j-1],False)
        run_step(k,op=='live')
