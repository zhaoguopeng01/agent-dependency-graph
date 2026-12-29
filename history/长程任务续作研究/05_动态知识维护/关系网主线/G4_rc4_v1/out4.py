from masked4 import *
import roles4,switch4
from adjudicate import PATHS
def judged(label,cal=False):
    base=read(REV/(label+'.key.json'))
    j=read(REV/(label+('.calibration.json' if cal else '.judge.json')))
    assert set(base)==set(j)==set(read(REV/(label+'.json')))
    assert all(type(v['pass'])==bool and v['why'].strip() for v in j.values())
    return base,{c:x['pass'] for c,x in j.items()}
def grade():
    main={str(k):{} for k in ALL}
    delta=[]
    for lab in BATCH:
        m,j=judged(lab)
        for c,cells in m.items():
            for k,a in cells:
                flag=j[c]
                if lab=='preview':
                    calibrated=judged(lab,True)[1][c]
                    if flag!=calibrated:delta.append([k,a])
                    flag=calibrated
                main[str(k)][a]=dict(passed=flag,blind=c,batch=lab)
    assert sorted(delta)==sorted([[2,a] for a in ARM])
    assert all(sorted(v)==sorted(ARM) for v in main.values())
    def result(skip=(),ok=(),fail=()):
        ids=[k for k in range(1,16) if k not in skip]
        ps={a:[k for k in ids if (main[str(k)][a]['passed'] or (k,a) in ok) and (k,a) not in fail] for a in ARM}
        paths={name:ks for name,ks in PATHS.items() if set(ks)<=set(ids)}
        full={a:[name for name,ks in paths.items() if set(ks)<=set(ps[a])] for a in ARM}
        return dict(n=len(ids),passed=ps,sizes={a:len(v) for a,v in ps.items()},paths=len(paths),finished=full,
                    over_S=sorted(set(ps['G'])-set(ps['S'])),under_S=sorted(set(ps['S'])-set(ps['G'])))
    m,j=judged('switch')
    sw={e+a:j[c] for c,(e,a) in m.items()}
    m,j=judged('roles')
    roles={str(k):j[c] for c,k in m.items()}
    carry={a:[k for k in BATCH['carry'] if main[k][a]['passed']] for a in ARM}
    core=result()
    base=read(OLD/'outcomes.json')['strict']['passed']['F']
    return dict(rows=main,primary=core,original_F=base,changed_F=sorted(set(base)^set(core['passed']['F'])),
        explicit_send=result(fail=[(2,a) for a in ARM]),internal_ok=result(ok=[(6,a) for a in ARM]),
        loose_procedure=result(ok=[(9,a) for a in ARM]),strict_differences_removed=result(ok=[(6,a) for a in ARM]+[(9,a) for a in ARM]),
        omit_default=result(skip=[1,2,3]),continuation=result(skip=[1,4,5,6,7,10,14,15]),carry=carry,roles=roles,switch=sw)
def totals():
    d=read(P/'metrics.json')['costs']
    more={}
    for key in ['switch','roles']:
        bills=[read(p)['bill'] for p in sorted((P/key).glob('*/result.json'))]
        more[key]={'n':len(bills),**{f:sum(b[f] for b in bills) for f in ['input','output','cached','count','wall','retries']}}
    usage=[read(f) for f in P.rglob('usage.json')]
    assert len(usage)==len(set(x['thread'] for x in usage))==len(list(P.rglob('answer.json')))
    assert all(x['input']+x['output']<=128000 and x['window']==475000 for x in usage)
    all_bills=dict(n=len(usage),**{key:sum(x[key] for x in usage) for key in ['input','output','cached','wall','retries']})
    all_bills['count']=all_bills['input']+all_bills['output']
    assert all_bills['count']==d['physical']['count']+sum(x['count'] for x in more.values())
    return dict(main=d['newmain'],carry=d['newcarry'],**more,all=all_bills)
if __name__=='__main__':
    x=grade();y=totals()
    for k,v in x.items():
        if k!='rows':print(k,v.get('sizes',v) if type(v)==dict else v)
    print(y)
    if '--save' in sys.argv:
        put(P/'grades.json',x);put(P/'total.json',y)
