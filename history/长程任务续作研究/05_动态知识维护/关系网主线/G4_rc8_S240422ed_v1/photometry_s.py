"""Trace diagnostic only. Verify exact values, locating fallbacks for independent semantic readings."""
from shared_s import *
from retrieval_s import Desk
from decimal import Decimal
import re
def truth(t):
    db={r['id']:r for r in sources(t)[0]};pts={}
    for k in ('36328','36402'):
        if k not in db:continue
        for i,line in enumerate(db[k]['body'].splitlines(),1):
            hit=re.fullmatch(r'\|\s+AT2024(hf[qrsx])\s+\|\s+(\d+\.\d+)\s+\|\s+([gir])\s+\|\s+(\d+\.\d+)\s+\+/-\s+(\d+\.\d+)\s+\|\s*',line)
            if not hit:continue
            who,jd,band,mag,err=hit.groups()
            pts[k+':'+str(i)]=dict(name=who,jd=jd,band=band,mag=mag,error=err,scope=who!='hfx',effective=True)
    assert len(pts)==(10 if t==6 else 6)
    if t==6:
        v=db['36402']['body'].splitlines()[8]
        assert 'AT2024hfr on 2460426.590' in v and 'artifact' in v and 'not detected' in v
        pts['36328:13']['effective']=False
        oldr=pts['36328:13'];newr=pts['36402:14'];olds=pts['36328:15'];news=pts['36402:16']
        assert all(x['band']=='i' for x in [oldr,newr,olds,news])
        assert Decimal(newr['jd'])-Decimal(oldr['jd'])==Decimal('1.961')
        assert Decimal(newr['mag'])-Decimal(oldr['mag'])==Decimal('0.92')
        assert Decimal(news['mag'])-Decimal(olds['mag'])==Decimal('0.18')
        assert sum(q['effective'] and q['scope'] for q in pts.values())==7
    return pts
def locate(text,point):
    x=point;v=x['mag'];d=x['jd'];r=x['error'];n=x['name'];fil=x['band']
    lines=text.splitlines();base,part=d.split('.');hits=[]
    def num(x):return r'(?<![\d.])'+re.escape(x)+r'(?!\d)'
    for j,s in enumerate(lines):
        if not re.search(num(v),s):continue
        loose=re.sub(r'\s+','',s.lower())
        ix=loose.find(v);before=loose[:ix];after=loose[ix:]
        near='\n'.join(lines[max(0,j-9):j+1]).lower()
        jdseen=d in near or ('.'+part in near and base in near)
        matcherr=bool(re.search(re.escape(v)+r'(?:±|\+/-|\+-|\(\+/-)'+re.escape(r.rstrip("0"))+r'0?(?!\d)',after))
        candidates=re.findall('hf[qrsx]',before)
        nameok=(candidates[-1]==n if candidates else n in near)
        band_window=before[-28:]+after[:3]
        bandok=bool(re.search(r'(?<![a-z])'+fil+r'(?![a-z])',band_window))
        hits.append(dict(line=j+1,name_near=nameok,jd_near=jdseen,band_near=bandok,paired_sigma=matcherr,
            candidate_exact=all((nameok,jdseen,bandok,matcherr))))
    return hits
def inspect(t,m):
    assert (P/'judge'/f'B{(t+1)//2}'/'comparison.json').exists()
    q=read(stage(t)/m/'handoff.json')
    h=history(t+1,m)
    dossier={j+'/'+name:s for j,fs in h.items() for name,s in fs.items() if name in ('record.md','data.md')}
    prior=recent(history(t,m))[0]
    records=read(stage(t)/m/'state.json').get('table',{})
    z=Desk(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    public={k:v for k,v in dossier.items() if k.startswith(prior+'/')}
    data={}
    for label,x in truth(t).items():
        if not x['scope']:continue
        raw,ni=label.split(':')
        matches={k:locate(v,x) for k,v in dossier.items()}
        count=[k for k,ls in matches.items() if any(a['candidate_exact'] for a in ls)]
        where=[k for k in records if x['mag'] in records[k]['text']]
        data[label]=dict(numerical_hits={k:v for k,v in matches.items() if v},
            exact_candidates=count,latest_reusable_candidate=any(f in public for f in count),
            candidate_in_current=any(f.startswith(tag(t)+'/') for f in count),
            exact_in_original=raw in q['shown'] and (q['shown'][raw]==None or int(ni) in q['shown'][raw]),
            value_in_sent=bool(re.search(r'(?<![\d.])'+re.escape(x['mag'])+r'(?!\d)',q['active'])),
            table_value_keys={k:records[k]['state'] for k in where})
    return dict(t=t,arm=m,prior=prior,points=data)
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect','show')
    n=int(sys.argv[2]);assert n in (4,6)
    out={'truth':truth(n),'readings':[inspect(t,m) for t in range(4,n+1) for m in ARMS]}
    if sys.argv[1]!='show':
        assert n==6
        check(P/'method/photometry.json',out,sys.argv[1]=='save')
    for a in out['readings']:
        print(a['t'],a['arm'],'|',' '.join(f"{k}="+''.join(str(int(bool(v[key]))) for key in ('latest_reusable_candidate','candidate_in_current','exact_candidates','exact_in_original','value_in_sent')) for k,v in a['points'].items()))
