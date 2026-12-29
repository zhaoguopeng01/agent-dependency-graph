from context5 import *
from checkpositions import evaluate
def position_result():
    data=evaluate()
    assert fmt(data)==fmt(read(HERE/'position_result.json'))
    r=read(HERE/'r1.lock.json');assert fmt(r)==fmt(build())
    cases=r['cases']
    out={}
    detail=[]
    for row in data['rows']:
        k=str(row['k'])
        z=cases[k]
        assert row['G']==(row['key'] in z['core'])
        detail.append(dict(**row,neighbors=row['key'] in z['neighbors'],r1=row['key'] in z['r1']))
    for a in ('C','G','neighbors','r1'):
        chosen=[x for x in detail if x[a]]
        out[a]=dict(review=len(chosen),needed=sum(x['label']=='应复查' for x in chosen),
          unsure=sum(x['label']=='不确定' for x in chosen),extra=sum(x['label'] in ('稳定可沿用','脱离本期') for x in chosen),
          miss=[[x['k'],x['key']] for x in detail if not x[a] and x['label'] in ('应复查','不确定')])
    totals={a:sum(len(cases[str(k)][a]) for k in K) for a in ['core','r1','neighbors']}
    totals['n']=sum(cases[str(k)]['n'] for k in K)
    totals['peak']=max(cases[str(k)]['budget'] for k in K)
    totals['dropped']=sum(len(cases[str(k)]['removed']) for k in K)
    return dict(graded=out,scope_seven=totals,rows=detail)
if __name__=='__main__':
    p=position_result();put(HERE/'r1.check.json',p)
    print(p['graded'],p['scope_seven'])
    print([x for x in read(HERE/'r1.lock.json')['cases']['13']['edges'] if x[1] in ('3@60','3@869','3@0','3@669')][:10])
