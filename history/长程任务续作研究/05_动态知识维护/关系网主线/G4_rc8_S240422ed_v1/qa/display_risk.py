"""Check what is lost when old statements are not displayed; no model, no status changes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from packing_s import *
import re
def material(t,m,variant):
    z,scope,_=cover(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    d=read(stage(t)/m/'state.json');q=read(stage(t)/m/'handoff.json')
    reg={k:fmt(compressed(r)) for k,r in d['table'].items()}
    front=q['active'].split('自动提取的持续登记',1)[0]
    assert recent(z.history)[0] and all(value in front for value in recent(z.history)[1].values())
    full='\n'.join([front,*(reg[k] for k in variant['ledger']),z.render(variant['selected'])])
    # Quantity probes are a check on actual disappearance, not a decision rule.
    probes=['21.41','21.08','22.56','21.01','21.4','21.3','20.97','21.07','20.53','0.0658','0.148','22.46','21.33']
    return {v:bool(re.search(r'(?<![\d.])'+re.escape(v)+r'(?!\d)',full)) for v in probes}
def stats(x):
    t=x['t'];m=x['m']
    d=read(stage(t)/m/'state.json');q=read(stage(t)/m/'handoff.json')
    z=Desk(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    old=material(t,m,x['actual']);new=material(t,m,x['filtered'])
    assert x['actual']['bytes_hash']==sha(q['active'])
    visibility={}
    for k in x['lost']['ledger']:
        v=d['table'][k]
        loc={k+':'+str(i) for k,ns in v['pins'].items() for i in ns if any(c.isalnum() for c in z.db[k]['body'].splitlines()[i-1])}
        assert loc
        got=loc&set(x['filtered']['text'])
        visibility[k]=dict(detail_lines=len(loc),visible=len(got),coverage=('full' if got==loc else 'some' if got else 'none'))
    return dict(t=t,m=m,positions=visibility,probes_original=old,probes_trimmed=new,disappeared=[v for v in old if old[v] and not new[v]],
       covered_counts=dict(Counter(i['coverage'] for i in visibility.values())))
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect','show')
    data=[stats(x) for x in read(P/'method/packing.json')['results'] if x['t']>=3]
    for g,h in zip(data[::2],data[1::2]):
        assert {**g,'m':'H'}==h
        print(g['t'],g['covered_counts'],g['disappeared'])
    if sys.argv[1]!='show':check(P/'method/display_risk.json',data,sys.argv[1]=='save')
