"""Joint sensitivity: same task, two windows, count possible instructions only once per observed trigger."""
from continue3 import *
from survey import save_csv,candset
from guard1 import readcsv
import csv
D=B3/'distribution'
def summarize():
    X=whole();combined=[]
    A=readcsv(OUT/'batch1'/'rounds.csv');B=readcsv(B3/'b'/'rounds.csv')
    for series_name,rows in [('A',A),('B',B)]:
        for r in rows:
            k=r['decision'];a=r['start'];core=r['core']
            if core not in ('current','previous','earlier'):continue
            need=core!='current';q=r.get('closest')or r.get('required')or ''
            assert need==bool(q)
            x=X[k]
            providers=bool(candset(X[a]['body']))
            family='providers' if providers else 'release' if r['kind']=='release'else r['kind']
            def delta(t):
                return (DT.fromisoformat(x['ts'])-DT.fromisoformat(t)).total_seconds()/3600
            combined.append(dict(period=series_name,project=x['project'],kind=r['kind'],family=family,decision=k,start=a,scope=r['scope'],
                category=core,missing=int(need),origin=q,utc=x['ts'],inbox=x['j'],opener_hours=round(delta(X[a]['ts']),5),
                recent_hours=round(delta(X[q]['ts']),5)if q else '',distance=x['j']-X[q]['j']if q else '',
                prior_is_same_thread=int(X[q]['thread']==X[a]['thread'])if q else '',header_link=int(X[q]['thread']==x['thread'])if q else ''))
    assert len(combined)==len({z['decision']for z in combined})==164
    z=[];save_csv(D/'triggers.csv',combined)
    for span in ['A','B','all']:
        members=[s for s in combined if span=='all'or s['period']==span]
        for cell in ['all',*P,'release','change','award','with_candidates','without_candidates','release_other']:
            subset=[s for s in members if cell=='all'or cell in (s['project'],s['kind'])or(cell=='with_candidates'and s['family']=='providers')or(cell=='without_candidates'and s['family']!='providers')or(cell=='release_other' and s['family']=='release')]
            gap=[s for s in subset if s['missing']]
            z.append(dict(period=span,group=cell,n=len(subset),current=len(subset)-len(gap),extra=len(gap),ratio=round(len(gap)/len(subset),5),
                previous=sum(s['category']=='previous'for s in gap),earlier=sum(s['category']=='earlier'for s in gap),
                last_inbox=sum(s['distance']==1 for s in gap),within24=sum(s['recent_hours']<=24 for s in gap),within72=sum(s['recent_hours']<=72 for s in gap),
                from_current_header=sum(s['header_link']for s in gap),in_opening_thread=sum(s['prior_is_same_thread'] for s in gap)))
    save_csv(D/'frequency.csv',z)
    m=[]
    pre=list(csv.DictReader((ROOT/'audit/maven3/before.tsv').open(),delimiter='\t'))
    for r in pre:
        d=r['decision'];first=next((s for s in combined if s['decision']==d),None)
        assert first or d=='M144388'
        m.append(dict(period=r['period'],event=d,target=r['target'],status=r['notice'],handover=first['category']if first else 'unknown',notice=r['level'],
            narrower=r['narrow'],broader=r['expanded'],changed=int(bool(first)and first['category']=='current'and r['level']!='当件')))
    save_csv(D/'duties.csv',m)
    print('same duties',Counter((r['handover'],r['notice'])for r in m),'changed',sum(r['changed']for r in m))
if __name__=='__main__':summarize()
