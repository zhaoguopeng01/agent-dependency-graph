"""Secondary control: enumerate both catalogues without annotations, then open every actual delta.
No decision from this diagnostic is routed back to any method."""
from pathlib import Path
from collections import Counter
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,require,readjson,writejson,ROOT,digest,timing,elapsed
from checks.influence import extra
from checks.frozen_cases import freeze,materials,rubric,P
from graph.adapter import GraphAdapter
def pages(g):
    rows=[];count=[]
    while True:
        a=g.query('list',offset=len(rows))
        count.append(len(a['items']));rows.extend(a['items'])
        if not a['more']:break
        require(a['items'],'paging stalled')
    require(len(set(z['id'] for z in rows))==len(rows),'duplicate across pages')
    rows=[z for z in rows if z['kind'] in ('draft','source')]
    require(len(set(z['path'] for z in rows))==len(rows),'duplicate')
    return {z['path']:z for z in rows},count
def simulate(d):
    with tempfile.TemporaryDirectory() as root:
        g=GraphAdapter(Path(root).resolve())
        try:
            additions=extra(124)
            g.publish(1,{**d['v1'],**additions},d['questions'][0])
            for p in sorted(d['v1']):g.read(p)
            for p in P:g.write(p,d['work'][p])
            old,counts1=pages(g);g.end_stage()
            g.publish(2,{**d['v2'],**additions},d['questions'][1])
            here,counts2=pages(g)
            require(set(here)==set(d['v2'])|set(additions)|set(P),('complete index',counts2, sorted(set(here)^(set(d['v2'])|set(additions)|set(P)))[:12]))
            delta=sorted(p for p,z in here.items() if z['kind']=='source' and old.get(p,{}).get('rev')!=z['rev'])
            obs={}
            for p in delta:
                entry=g.query('open',path=p,rev=here[p]['rev'])
                require(not entry.get('over') and entry.get('next_offset') is None and entry['text']==d['v2'][p],'current source')
                obs[p]=digest(entry['text'])
            require(set(delta)=={p for p,t in d['v2'].items() if d['v1'].get(p)!=t},'every fresh file change')
            return {'page_sizes':[counts1,counts2],'public_open':obs,'work_status':[here[p]['state'] for p in P],
                    'changed':[i for i,p in enumerate(P) if here[p]['state']=='changed'],
                    'true_inputs':digest(d),'tools_bytes':g.snapshot()['meters']['tool_bytes']}
        finally:g.close()
def main():
    enforce()
    require(freeze()==readjson(ROOT/'records/i5_preflight.json'),'locked inputs')
    all_obs={k:simulate(d) for k,d in materials().items()}
    previous=readjson(ROOT/'results/03_g_sensitivity.json')[2]
    differences={k:[o['changed'],previous['summary']['cases'][k]['prompted']] for k,o in all_obs.items()
                 if o['changed']!=previous['summary']['cases'][k]['prompted']}
    pooled=Counter()
    for k,o in all_obs.items():
        need=rubric()[k][2]
        pooled['hit']+=len(set(need)&set(o['changed']))
        pooled['other']+=len(set(o['changed'])-set(need))
        pooled['visible']+=len(o['work_status'])
        pooled['fresh_sources']+=len(o['public_open'])
        pooled['pages']+=sum(map(len,o['page_sizes']))
        pooled['fresh_byte_changes']+=len([p for p,t in materials()[k]['v2'].items() if materials()[k]['v1'].get(p)!=t])
    output=dict(counts=dict(pooled),mismatch_changed=differences,details=all_obs,
        note='Complete catalogue as a second diagnostic. Opening a real file delta by revision is not downstream relevance detection.')
    print(pooled,differences)
    writejson(ROOT/'results/05_g_pages.json',output)
if __name__=='__main__':main()
