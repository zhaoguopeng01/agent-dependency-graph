"""Development-only counterexample analysis. No model and no tuning the primary results."""
from continue3 import *
from standards2 import readcsv,save_csv
from lookup3 import *
import csv
T=B3/'diagnosis'
def slim(d,idx,first):
    if not first:return []
    pool=list(dict.fromkeys([first]+idx.thread[idx.hist[first]['thread']][::-1]))
    sent=[]
    for y in pool:
        x=idx.hist[y]
        if packsize(d,sent+[x])<=PACK:sent.append(x)
        if len(sent)==2:break
    return sent
def loose(s):return norm(re.sub(r'(?i)\[(?:discuss(?:ion)?|proposal)\]','',s))
def diagnose():
    output=[];detail=[];diffs=[]
    for name in ('a','b'):
        folder=B3/name
        data={k:z for k,z in g.read(folder/'tasks.json').items()if z['core']!='unknown'}
        label=g.read(folder/'support.json')
        ref={(r['decision'],r['method']):r['prior'].split() for r in readcsv(folder/'routes.csv')}
        plans=g.read(ROOT/f'protocols/03{name}.read.json')['config']['jobs']
        for p in P:
            idx=Archive();other={}
            for x in (load(p)if name=='a'else series(p)):
                k=x['id'];s=x['subject']
                if k in data:
                    m=data[k];score=idx.rank(x);first=(score['Root']or [None])[0]
                    latest=current(idx,x,score)
                    silent=bool(score['Header'])
                    for arm,choice,extra in [('Sparse',first,False),('Latest',latest,False),('Discuss',latest,True)]:
                        sent=[]if silent else slim(x,idx,choice)
                        if extra and not silent:
                            older=other.get(loose(s))
                            if older and older not in sent and packsize(x,sent+[older])<=PACK:sent.append(older)
                        ids=[y['id']for y in sent]
                        if arm=='Sparse':assert ids==ref[k,'Sparse'],(k,ids)
                        assert all(x['ts']>y['ts']for y in sent)
                        if arm!='Sparse'and ids!=ref[k,'Sparse']:
                            diffs.append(dict(window=name,event=k,arm=arm,base=' '.join(ref[k,'Sparse']),actual=' '.join(ids),changed_first=int(choice!=first)))
                        q=label.get(k,[]);z=next((z for z in plans if z['event']==k and z['prior']==ids),None)
                        detail.append(dict(window=name,event=k,project=p,arm=arm,pack=packsize(x,sent),docs=len(sent),original=packsize(x,[]),
                           live=int(bool(m['batch'])),same=int(ids==ref[k,'Sparse']),prior=' '.join(ids),
                           hit=int(any(set(u)<=set(ids)for u in q))if q else '',existing=z['code']if z else ''))
                if not RE.match(s)and re.search(r'(?i)\[(?:discuss(?:ion)?|proposal)\]',s):other[loose(s)]=x
                idx.add(x)
        for a in ('Sparse','Latest','Discuss'):
            rr=[r for r in detail if r['window']==name and r['arm']==a]
            output.append(dict(window=name,arm=a,cases=len(rr),need=len(label),hit=sum(r['hit']or 0 for r in rr),
                missed=' '.join(r['event'] for r in rr if r['hit']==0),docs=sum(r['docs']for r in rr),
                materials=sum(r['pack']for r in rr),extra=sum(r['pack']-r['original']for r in rr),changed=sum(not r['same']for r in rr),
                live=sum(r['live']for r in rr),available=sum(bool(r['existing'])for r in rr)))
    for r in output:print(r)
    save_csv(T/'minimal.csv',output);save_csv(T/'minimal_all.csv',detail);save_csv(T/'changes.csv',diffs)
if __name__=='__main__':diagnose()
