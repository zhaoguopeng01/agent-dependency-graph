"""Nine existing views. Resident source materials. Exclude copying, disk, tokenizers and models."""
from revise7 import *
def fieldonly(d,filtered):
    v=d['input'];fr=freeze6.frames(v,d['conditions'],d['refs'])
    t=freeze6.directive(v);b,_=fields5.compute(v,act5.decode(d),'scan')
    status=relations6.choose(fr,[],b,t)
    if not filtered:return status['seeds']
    return sorted(f['key'] for f in fr if f['key'] in status['seeds'] and not exemption(f['span'][2],v,b['events']))
def bench():
    pool=[(*prior(k),archive(k)) for k in TRIALS]
    raw=defaultdict(list);static=read(PIN)['positions']
    for i in range(16):
        sets={a:[(d,deepcopy(n),s) for d,n,s in pool] for a in ['G6','G']}
        ops={'S':lambda:[fieldonly(d,False) for d,n,s in pool],'F':lambda:[fieldonly(d,True) for d,n,s in pool],
             'G6':lambda:[relations6.infer(d,n) for d,n,s in sets['G6']],
             'D':lambda:[infer(d,s) for d,n,s in pool],
             'G':lambda:[infer(d,s,n) for d,n,s in sets['G']]}
        out={}
        for a in list(ops)[::1 if i%2 else -1]:
            t=time.process_time_ns();out[a]=ops[a]();ms=(time.process_time_ns()-t)/1e6
            if i:raw[a].append(ms)
        assert out['D']==out['G']
        lookups=[];nbytes=Counter();idx=0
        for k,(x,r),s,f,old in zip(TRIALS,out['G'],out['S'],out['F'],out['G6']):
            assert r==old and s==r['seeds'] and x['selected']==static[str(k)]['selected']
            assert f==sorted(key for key,node in x['plan']['nodes'].items() if node['direct'])
            space='impact7/'+sha(fmt(x['plan']))[:18]
            n=sets['G'][idx][1]
            lookups.append((n,space,list(x['plan']['nodes'])))
            for a in sets:nbytes[a]+=len(fmt(sets[a][idx][1].trace[len(pool[idx][1].trace):]).encode())
            idx+=1
        t=time.process_time_ns()
        reused=[sorted(k for k in keys if n.record((space,'review'+k))['value']) for n,space,keys in lookups]
        diff=(time.process_time_ns()-t)/1e6
        assert reused==[x['selected'] for x,r in out['G']]
        if i:raw['known_epoch'].append(diff)
    return dict(python=sys.version,raw=raw,median={a:round(statistics.median(b),4) for a,b in raw.items()},
           journals=dict(nbytes),semantic_bytes=sum(len(fmt(archive(k)).encode()) for k in REAL[:-1]))
if __name__=='__main__':
    z=bench();put(H/'timing.json',z);print(z['median'],z['journals'],z['semantic_bytes'])
