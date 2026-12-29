"""Evaluation only. Load the two rubrics after checking fixed outputs."""
from common5 import *
def grade(lock):
    orig=read(V4/'r1.lock.json')['predictions']
    alt={(x['k'],x['key']):x for x in read(HERE/'second/labels.json')}
    summary={};detail=[]
    for s in ('legacy','tail'):
        ref=read(V4/s/'labels.json')
        for x in ref:
            k,key=x['k'],x['key']
            g=lock['cases'][str(k)];p=next(r for r in g['rows'] if r['key']==key)
            row=dict(k=k,key=key,group=s,original=x['label'],second=alt[k,key]['label'])
            row.update({a:key in orig[str(k)][a] for a in ['G','G1','S','S1']})
            row.update(G5=p['review'],hit=p['hit'],events=p['events'],refs=p['refs'])
            detail.append(row)
        for label in ('original','second'):
            group=[x for x in detail if x['group']==s]
            exp={}
            for a in ('S','G','S1','G1','G5'):
                miss=[(r['k'],r['key']) for r in group if not r[a] and r[label] in ('应复查','不确定')]
                keep=sum(r[a] for r in group)
                m=sum(r[label]=='应复查' for r in group);u=sum(r[label]=='不确定' for r in group)
                exp[a]=dict(n=len(group),review=keep,must=m,uncertain=u,miss=miss,extra=keep-m-u+len(miss),
                            removed=sum(not r[a] and r['G1'] for r in group),added=sum(r[a] and not r['G1'] for r in group))
            summary[s+'_'+label]=exp
    assert len(alt)==len(detail)==87
    return dict(grade=summary,details=detail)
if __name__=='__main__':
    from predict5 import lock
    q=lock();assert fmt(q)==fmt(read(HERE/'predict.lock.json'))
    r=grade(q);put(HERE/'grade.json',r)
    for tag,group in r['grade'].items():print(tag,group['G5'])
    for x in r['details']:
        if x['original']!=x['second'] or (not x['G5'] and x['original'] in ['应复查','不确定']):print(x)
