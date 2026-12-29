"""Public input only. Build conventional lexical+dense retrieval scores (one query per checkpoint)."""
from pathlib import Path
import json, math, re, time, hashlib, random
from collections import Counter
from probe import local
import numpy as np

DIR=Path(__file__).resolve().parent
EMBED='qwen3-embedding:8b'
GEN='qwen3.8:27b-mlx-bf16'
DIGESTS={GEN:'65e5e1c72d2df9348221ea015e404af5bc777dd60596859c4466f0432eebc60a',
         EMBED:'64b933495768fbd3b87c20583d379728a07471e0c66733a9df87cd1901b3c44b'}
def stable(*a):
    return int(hashlib.sha256(json.dumps(a,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16],16)
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(p)
def read(p):return json.loads(p.read_bytes())
def model_ok(name):
    available={d['name']:d['digest'] for d in local('tags')['models']}
    if available.get(name)!=DIGESTS[name]:raise ValueError('Unexpected local model or missing weights: '+name)

def load_case(key):
    w=DIR/'workspace'/key
    policy=(w/'policy.txt').read_text().strip()
    previous=read(w/'previous.json')
    titles=read(w/'directory.json')
    texts={k:(w/(k+'.txt')).read_text().strip() for k in titles}
    return policy,previous,titles,texts
def terms(text):
    return re.findall(r"[a-z0-9]+(?:[.][0-9]+)*",text.casefold())
def lexical(query,docs):
    tf={k:Counter(terms(d)) for k,d in docs.items()}
    df=Counter(t for counts in tf.values() for t in counts)
    avg=sum(sum(z.values()) for z in tf.values())/len(docs)
    out={}
    for k,v in tf.items():
        length=sum(v.values())
        out[k]=sum(math.log(1+(len(docs)-df[t]+.5)/(df[t]+.5))*v[t]*2.2/
                   (v[t]+1.2*(.25+.75*length/avg)) for t in sorted(set(terms(query))) if t in v)
    return out
def embed(key):
    policy,prev,titles,doc=load_case(key)
    query=policy+' Current entries: '+json.dumps(prev,ensure_ascii=False)
    q='Instruct: Retrieve the new records most likely to change or confirm the current decision for this work item.\nQuery: '+query
    payload={'model':EMBED,'input':[q]+list(doc.values()),'truncate':False,'keep_alive':'2m'}
    t=time.monotonic()
    result=local('embed',payload,timeout=180)
    x=np.array(result['embeddings'],dtype=float)
    assert len(x)==13 and np.isfinite(x).all()
    x=x/np.linalg.norm(x,axis=1,keepdims=True)
    sim=x[1:]@x[0]
    assert np.isfinite(sim).all()
    return dict(model=EMBED,digest=DIGESTS[EMBED],dim=x.shape[1],query=query,bm25=lexical(query,doc),
                dense=dict(zip(doc.keys(),sim.tolist())),time_s=time.monotonic()-t,tokens=result.get('prompt_eval_count'))
def ranked(key,rep):
    a=read(DIR/'scores'/(key+'.json'))
    def order(scores):
        return sorted(scores,key=lambda k:(-scores[k],stable('tie',rep,key,k)))
    bm=order(a['bm25'])
    dense=order(a['dense'])
    # Reciprocal rank fusion, using midranks for ties.
    def rr(scores,k):
        n_above=sum(v>scores[k] for v in scores.values())
        n_same=sum(v==scores[k] for v in scores.values())
        return 1/(60+1+n_above+(n_same-1)*.5)
    rrf=order({k:sum(rr(a[s],k) for s in ('bm25','dense')) for k in bm})
    return bm,dense,rrf
if __name__=='__main__':
    model_ok(EMBED)
    for i,w in enumerate(sorted((DIR/'workspace').iterdir()),1):
        if not w.is_dir():continue
        p=DIR/'scores'/(w.name+'.json')
        if not p.exists():
            r=embed(w.name);write(p,r)
            if i%5==0 or i==1:print(i,r['dim'],r['tokens'],round(r['time_s'],2),flush=True)
    print('completed',i,flush=True)

