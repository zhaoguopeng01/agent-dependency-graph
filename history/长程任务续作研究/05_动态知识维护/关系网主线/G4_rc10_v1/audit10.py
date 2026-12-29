"""Only scores the read views. No delivery, no tool invocation or network."""
from segments10 import *
from route10 import Router
from lifecycle9 import desk,historical,accepted,read
from state_s import anchors
from review9 import queue
from pathlib import Path
import json,hashlib

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare():
    states={}
    for t in (2,6):
        g,_=historical(t);_,z,_=desk(t)
        p=Router().plan(z,g)
        require(p==read(PRE/f'sol/T{t}/plan.json'),'history differs')
        states[t]=Segments(z,g,p,3)
    return states

def freeze(states):
    return dict(code={f:digest(ROOT/f) for f in ('base10.py','route10.py','segments10.py','01_局部验收约定.md')},
        slices={str(t):[dict(sources=v['sources'],keys=v['keys'],text_sha256=sha(v['text'])) for v in s.views]
                     for t,s in states.items()})

def covered(pins,index):
    return all(i in index and (index[i] is None or set(ns)<=set(index[i])) for i,ns in pins.items())

def compare(s,t):
    require(s.parts==3,'unexpected count')
    z=s.z; known=set();stats=Counter(); detail=[]
    def match(v,pins,keys):
        return covered(pins,v['sources']) and keys<=set(v['keys'])
    # Keep the original sequence of pages fixed, including the original list of submitted keys.
    for j,v in enumerate(s.views,1):
        missing=Counter()
        folder=PRE/f'sol/T{t}/calls/{j:02}-extract'
        old=read(folder/'request.json')['messages'][0]['content']
        suffix='\n已经提交过的事项键 '+fmt(sorted(known))
        require(old==s.plan['tasks'][0]+suffix,'old input')
        stats.update(old=tokens(old),prepared=tokens(v['text']+suffix),actual_old_input=read(folder/'usage.json')['input'])
        packet=json.loads(read(folder/'try1/answer.json')['raw']['choices'][0]['message']['content'])
        additional=set();oldkeys=set();out=set()
        for c in packet['changes']:
            k=c['key'].strip()
            pins,err=anchors(c['evidence'],z)
            require(not err and pins,'bad old citation')
            keys=({k}|{x for group in c['requires'] for x in group})&s.rows.keys()
            source=covered(pins,s.sources)
            at=covered(pins,v['sources']);joint=match(v,pins,keys)
            anywhere=any(covered(pins,w['sources']) for w in s.views)
            together=any(match(w,pins,keys) for w in s.views)
            stats.update(items=1,in_plan=source,aligned=at,anywhere=anywhere,
                         aligned_with_rows=joint,any_with_rows=together)
            additional.update(pins.keys()-v['sources'].keys())
            oldkeys.update(keys-set(v['keys']))
            out.update(i for i in pins if not covered({i:pins[i]},s.sources))
            detail.append(dict(page=j,key=k,ids=sorted(pins),keys=sorted(keys),
                               in_plan=source,aligned=at,anywhere=anywhere,
                               aligned_with_rows=joint,any_with_rows=together))
            known.add(k)
        extra=s.expand(s.stamp,additional&s.sources.keys(),oldkeys)
        require(not extra['pending'],'over limit')
        if extra['text']:stats['supplement']+=tokens('补查 '+s.stamp[:16]+' '+fmt([sorted(additional),sorted(oldkeys)])+'\n'+extra['text'])
        stats['out_of_plan_docs']+=len(out)
        stats['index_upper']+=tokens(s.directory)
        stats['all_sources_in_one']+=int(not additional)
    stats['after']=stats['prepared']+stats['supplement']
    for name in ['prepared','after']:
        stats['save_'+name]=round(100*(1-stats[name]/stats['old']),2)
    return dict(summary=dict(stats),detail=detail)

def validate():
    states=prepare()
    require(freeze(states)==read(ROOT/'frozen_views.json'),'changed before scoring')
    comparison={str(t):compare(s,t) for t,s in states.items()}
    result=[]
    for t in range(1,7):
        g,_=historical(t);_,z,_=desk(t);r=Router()
        p=r.plan(z,g)
        require(p==screened_plan(z,g)==r.plan(z,g),'routing mismatch')
        raw,_=accepted(t)
        job=queue(z,g,raw,p['sources'])
        require(all(x['read'] for x in job['units']),'unsatisfied lookup')
        result.append(dict(t=t,prior=len(g.table),selected=len(p['keys']),sources=len(p['sources']),
                           items=len(raw['changes']),missing=len(job['units']),read_tokens=job['tokens'],
                           input_sha=sha(p['tasks'][0])))
    return dict(periods=result,views=comparison)

if __name__=='__main__':
    report=validate()
    print(report['periods'] and [(r['items'],r['missing'],r['read_tokens']) for r in report['periods']])
    for t,result in report['views'].items():print(t,result['summary'])
    with (ROOT/'maintenance.json').open('w') as f:json.dump(report,f,ensure_ascii=False,indent=2)
