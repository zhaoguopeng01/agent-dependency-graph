"""Isolated extraction only. No tool permissions, grading, maintenance or delivery."""
from local11 import *
from lifecycle9 import tr
from graph10 import split
from extract6 import FORM,PROMPT,prepare
from base6 import prior
from concurrent.futures import ThreadPoolExecutor
DOCS=('9','wrong2','13')
def source(k):
    d,_=prior(int(k) if k.isdigit() else k)
    original=d['input']['上一份工作稿']
    epoch=d['conditions'][0]['key'].split('@')[0]
    parts=split(original,epoch)
    require([(x[0],x[1]) for x in parts]==[(r['key'],r['fragment']) for r in d['conditions']],'split')
    return parts
def request(k,method):
    parts=source(k)
    records=[dict(id=j,text=t,newline=n) for j,(_,t,n) in enumerate(parts,1)]
    if method=='old':
        msg,keys=prepare(int(k) if k.isdigit() else k)
        require(keys==[x[0] for x in parts] and [x['text'] for x in json.loads(msg[len(PROMPT):])]==[x[1] for x in parts],'text drift')
        need=read(ROOT.parent/'G4_rc6_v1/semantic/pin.json')['req'][k]
        require(sha(tr.fmt(tr.bridge.request('G',msg,FORM)))==need,'prompt drift')
        return msg,FORM
    from method11 import assemble
    return assemble(records)
def plan(method):
    req={k:sha(tr.fmt(tr.bridge.request('G',*request(k,method)))) for k in DOCS}
    files=['01_验收约定.md','local11.py','subject11.py']+(['method11.py'] if method!='old' else [])
    return dict(req=req,client=tr.identity(),files={f:pin(ROOT/f) for f in files})
def step(method,k,j):
    return ROOT/'runs'/method/k/str(j)
def one(method,k,j,live=False):
    folder=step(method,k,j)
    msg,form=request(k,method)
    if live:require(not folder.exists(),'existing run')
    out,u=tr.isolated(msg,form,folder,not live)
    require(u['request_sha256']==read(ROOT/(method+'.lock.json'))['req'][k],'signature')
    data=json.loads(out)
    if method=='old':links=data['links']
    else:
        from method11 import decode
        links=decode(data,source(k))
    keys=[x[0] for x in source(k)]
    errors=[];seen=set();edges=[]
    for x in links:
        a=x['from_id'];b=x['to_id']
        if not (1<=a<=len(keys) and 1<=b<=len(keys) and a!=b and (a,b) not in seen and x['basis'].strip()):
            errors.append(x);continue
        seen.add((a,b));edges.append(dict(src=keys[a-1],dst=keys[b-1],kind=x['kind'],basis=x['basis']))
    record=dict(doc=k,round=j,method=method,edges=edges,invalid=errors,usage=u)
    if live:write(folder/'checked.json',record)
    else:require(record==read(folder/'checked.json'),'replay drift')
    return record
def run(method,phase):
    lock=ROOT/(method+'.lock.json')
    if phase=='freeze':
        write(lock,plan(method));print(read(lock)['client']);return
    require(read(lock)==plan(method),'lock drift')
    trials=[(k,j) for j in (1,2,3) for k in DOCS]
    phases={'pilot':trials[:1],'first':trials[1:3],'repeat':trials[3:6],'last':trials[6:]}
    batch=phases[phase]
    for k,j in trials[:trials.index(batch[0])]:
        a=one(method,k,j)
        require(a['edges'] and not a['invalid'],'preflight fault')
    tr.install()
    def work(pair):
        a=one(method,*pair,live=True)
        print(a['doc'],a['round'],len(a['edges']),len(a['invalid']),a['usage']['input'],a['usage']['output'],flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(work,batch))
if __name__=='__main__':run(*sys.argv[1:])
