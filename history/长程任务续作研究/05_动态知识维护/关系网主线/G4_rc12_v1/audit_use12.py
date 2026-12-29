"""Score frozen local tasks after generation. No network or delivery calls."""
from collections import Counter
from local12 import *
from usage_trial12 import one,plan,spec
from single12 import check,config,single

def tally(u):
    a={k:sum(x[k] for x in u) for k in ('input','output','reason','cached')}
    return dict(a,total=a['input']+a['output'],calls=len(u),seconds=round(sum(x['wall'] for x in u),4))
def tests():
    cases=read(HERE/'cases12.json')
    x={fp([r['key'],r['use']])[:12]:r for r in cases}
    require(len(x)==15 and len(set(v['key'] for v in cases))==5,'fixture')
    return x
def grade(y,labels):
    actual=labels[y['id']]; pins=actual['must']
    cited={}
    for r in y['evidence']:cited.setdefault(r['doc'],set()).update(r['lines'])
    missing={i:sorted(set(lines)-cited.get(i,set())) for i,lines in pins.items() if set(lines)-cited.get(i,set())}
    return dict(id=y['id'],k=actual['key'],expected=actual['verdict'],given=y['verdict'],
      exact=actual['verdict']==y['verdict'],unsafe=y['verdict']=='yes' and actual['verdict']!='yes',
      withheld=y['verdict']!='yes' and actual['verdict']=='yes',invalid=y['invalid'],missing=missing)
def scores(rows,costs):
    return dict(cost=tally(costs),rows=rows,n=len(rows),exact=sum(x['exact'] for x in rows),
      unsafe=sum(x['unsafe'] for x in rows),withheld=sum(x['withheld'] for x in rows),
      complete=sum(not(x['invalid'] or x['missing']) for x in rows),given=dict(Counter(x['given'] for x in rows)))
def report():
    require(plan()==read(HERE/'usage.lock.json') and config()==read(HERE/'single.lock.json'),'method drift')
    refs=tests();data={};views={}
    for mode in ('full','compact'):
        bills=[];rows=[]
        for j in (1,2,3):
            r=one(mode,j);bills.append(r['usage'])
            (msg,form),v,x,z=spec(mode,j)
            require(not any('must' in w or 'reason' in w or 'verdict' in w or 'key' in w for w in x),'blind')
            if mode=='full':views[j]=(form,x,list(v))
            else:require(views[j]==(form,x,list(v)),'unpaired')
            rows.extend(grade(y,refs) for y in r['output'])
        require({r['id'] for r in rows}==set(refs) and len(rows)==15,'unpaired')
        data[mode]=scores(rows,bills)
    for mode in ('pins','expand'):
        bills=[];rows=[]
        for j in (1,2,3):
            r=check(mode,j);bills.append(r['usage'])
            (msg,form),v,x,z=single(mode,j)
            if mode=='pins':views[j]=(form,x,v)
            else:require(views[j][:2]==(form,x) and v=={'36285':[3,15,16,17,26]} and
                    views[j][2]=={'36285':[3,15,16,17]},'singleton comparison')
            rows.append(grade(r['output'],refs))
        data[mode]=scores(rows,bills)
    return data
if __name__=='__main__':
    r=report()
    write(HERE/'use_result.json',r)
    for m,x in r.items():print(m,{k:v for k,v in x.items() if k!='rows'})
