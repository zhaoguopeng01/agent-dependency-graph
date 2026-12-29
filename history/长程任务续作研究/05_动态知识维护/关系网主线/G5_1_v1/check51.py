"""Counterfactual duplicate intake on the two previously frozen release histories."""
from g51 import *
from cases5 import PKG,inputs,recipe,prepare
from replay5 import replay
from reference5 import expected
from collections import Counter
import json

def save(name,value):
    with (HERE51/name).open('x') as f:json.dump(value,f,indent=1,ensure_ascii=False);f.write('\n')

def bind(code,jobs):
    # The shared interpreter and interpreter package requirements are pinned for this study.
    contract=code+'/original-v1:cpython-3.11.8-macos-arm64'
    return contract,{k:signature(fn,contract) for k,fn in jobs.items()}

def ingest(n,src):
    for k,v in sorted(src.items()):
        n.file(k,fmt(v))

def forks(code):
    full=replay(code,'full')
    paths=[('requires','install')]+([('fragments','body')] if code=='P3' else [])
    for t in range(1,len(full)-1):
        for k,out in paths:
            old=full[t-1]['values'];now=full[t]['values']
            if old[k]==now[k]:continue
            jobs,_=recipe(code,old,False)
            keys=sorted(set(old)-set(jobs))
            def sources(d):return {p:d[p] for p in keys}
            rule,registry=bind(code,jobs)
            for kind in ('interrupted','misrecorded','correct'):
                n=G51();ingest(n,sources(old))
                n.evaluate(k,jobs[k],rule,registry,content_only=True)
                ingest(n,sources(now));offer=None
                if kind!='interrupted':
                    candidate=old[k] if kind=='misrecorded' else now[k]
                    offer=n.evaluate(k,jobs[k],rule,registry,candidate=candidate,content_only=True)
                saved=n.checkpoint()
                for at in (t,t+1):
                    live=G51.restore(saved)
                    current=full[at]['values']
                    ingest(live,sources(current))
                    try:live.checked_value(k,registry);unready=False
                    except ValueError:unready=True
                    proof=live.evaluate(k,jobs[k],rule,registry,content_only=True)
                    live.evaluate(out,jobs[out],rule,registry,content_only=True)
                    output=live.checked_value(out,registry)
                    # Same recheck available to a log-based method; no G5 object or score needed.
                    data=sources(current)
                    data[k]=jobs[k](data.__getitem__)
                    journal=jobs[out](data.__getitem__)
                    yield dict(code=code,t=t,at=at,kind=kind,middle=k,end=out,
                         accepted=offer and offer['accepted'],blocked_before_refresh=unready,
                         mode=proof['mode'],output=fp(output),strong=fp(journal))

def report(codes=PKG):
    details=[];stats={}
    legacy=json.loads((PARENT/'faults.json').read_bytes())['details']
    for code in codes:
        attempts=list(forks(code))
        gold=expected(code)
        for a in attempts:
            marker=a['kind']+('/now' if a['t']==a['at'] else '/next')
            target=fp(gold[a['at']][a['end']])
            a['match']=a['output']==target
            a['journal_match']=a['strong']==target
            baseline=[o for o in legacy if o['project']==code and o['period']==a['t'] and
                  o['at']==a['at'] and o['middle']==a['middle'] and o['failure']==a['kind']]
            assert len(baseline)==int(a['kind']!='correct')
            a['prior_wrong']=bool(baseline and baseline[0]['graph_ok'] and baseline[0]['would_err'])
            cnt=stats.setdefault(marker,Counter())
            cnt.update(n=1,prior_wrong=int(a['prior_wrong']),wrong=int(not a['match']),
                       strong_wrong=int(not a['journal_match']),stopped=int(a['blocked_before_refresh']),
                       rejected=int(a['accepted'] is False),accepted=int(a['accepted'] is True))
            cnt[a['mode']]+=1
            details.append(a)
    return dict(stats=stats,rows=details)
if __name__=='__main__':
    ans=report()
    for k,v in ans['stats'].items():print(k,dict(v))
    save('intake.json',ans)
