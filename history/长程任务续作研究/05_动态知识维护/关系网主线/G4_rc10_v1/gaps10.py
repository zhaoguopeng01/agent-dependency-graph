from integrated10 import *
from lifecycle9 import accepted
from rescue10 import gaps

def measure():
    out=[]
    for t in range(1,7):
        g,d=historical(t);_,z,_=desk(t)
        n=Network10(Guard10.restore(g.snapshot()),d)
        s=n.prepare(z)
        require(s.plan['sources']==screened_plan(z,g)['sources'] and s.plan['keys']==screened_plan(z,g)['keys'],'selection drift')
        raw,_=accepted(t)
        j=gaps(n,s,[raw['changes']])
        require(not j['missed'] and not j['can_authorize'] and j['read']==len(j['exact']),'missing')
        for rec in j['unbound'].values():
            require(rec['read'] and z.render(dict.fromkeys(rec['possible'])) in j['hint'],'reference mismatch')
        if j['unbound']:require(not gaps(n,s,[raw['changes']],0)['hint'],'budget bypass')
        j['n']=len(raw['changes'])
        j['t']=t
        j['hash']=sha(j.pop('material')+j.pop('hint'))
        out.append(j)
    return out
if __name__=='__main__':
    data=measure()
    print([(r['n'],len(r['held']),r['read'],r['point_tokens'],r['hint_tokens'],r['unbound']) for r in data])
    (ROOT/'gaps_result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
