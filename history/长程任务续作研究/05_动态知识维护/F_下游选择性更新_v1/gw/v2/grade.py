"""Compare every report and all same-event official-map transitions with a sealed audit."""
import sys, re, json, hashlib
from pathlib import Path
from mechanism import ROOT, GATES, sealed
def pct(value):
    return re.sub(r'\s+','',str(value))

def grade(gate,arm):
    res=json.loads((ROOT/(gate+'.json')).read_bytes())
    audit=json.loads((ROOT.parent.parent/'audit'/'gw'/'gold.json').read_bytes())
    assert res['source_sha256']==audit['source_sha256']
    records={k:v for k,v in audit['reports'].items() if v['utc']<GATES[gate]}
    a=res[arm];out=a['delivery'];hist=out['history'];traces={x['trigger']:x for x in a['log']}
    ids={r['id']:r for r in res['events']}
    assert len(ids)==len(res['events'])
    checks=[];errors=[];passing=[]
    expected_maps={}
    for doc,ref in records.items():
        before=len(errors)
        row=hist.get(doc,{})
        for f in ('event','utc','map','version','coverage'):
            v,r=row.get(f),ref[f]
            if (pct(v)!=pct(r)) if f=='coverage' else (v!=r):
                errors.append([doc,'history',f,v,r])
        official={x['id']:x for x in ref['maps'] if x['utc']<GATES[gate]}
        expected_maps.update(official)
        for src,one in official.items():
            for f in ('utc','map','version'):
                if ids.get(src,{}).get(f)!=one[f]:
                    errors.append([doc,src,f,ids.get(src,{}).get(f),one[f]])
        last=None
        for t in ref['trace']:
            if t['id']!=doc and t['id'] not in official:continue
            tri=traces.get(t['id'],{'asof':{},'review':{},'checked':[]})
            pos=doc in tri['asof'];neg=doc in tri['review']
            val=tri['asof'].get(doc) or tri['review'].get(doc) or {}
            ver=official.get(t['official'],{}).get('version')
            warn=bool(t['match'] and ref['version']!=None and ver!=None and ref['version']!=ver)
            ok=(pos!=neg) and pos==t['match']
            if not ok:errors.append([doc,t['id'],'decision',pos,neg,t['match']])
            if val.get('official')!=t['official']:errors.append([doc,t['id'],'official',val.get('official'),t['official']])
            if val.get('version_alert')!=warn:errors.append([doc,t['id'],'version_alert',val.get('version_alert'),warn])
            checks.append(dict(doc=doc,event=ref['event'],trigger=t['id'],official=t['official'],
                              utc=tri.get('utc'),expected=t['match'],actual=pos,route_ok=ok,alert=warn,
                              kind='initial' if last is None else ('change' if last!=t['match'] else 'keep'),
                              checked=doc in tri['checked']))
            last=t['match']
        if (doc in out['current'])!=last or (doc in out['review'])==last:errors.append([doc,'final'])
        if before==len(errors):passing.append(doc)
    for k in set(hist)-set(records): errors.append([k,'unexpected report'])
    active_events={t['event'] for t in records.values()}
    for x in res['events']:
        if x['role']=='map' and x['event'] in active_events and x['id'] not in expected_maps:
            errors.append([x['id'],'unexpected map'])
    metrics=dict(reports=len(records),events=len(active_events),pass_reports=len(passing),
                 official=len(expected_maps),total_reviews=a['checked'],index_bytes=a['index_bytes'],
                 current=len(out['current']),review=len(out['review']),
                 alerts=sum(v['version_alert'] for v in out['current'].values()),
                 duplicate_count=sum(bool(t['duplicate_of']) for t in records.values()))
    for kind in ('initial','change','keep'):
        entries=[t for t in checks if t['kind']==kind]
        metrics[kind]=dict(total=len(entries),checked=sum(t['checked'] for t in entries),wrong=sum(not t['route_ok'] for t in entries))
    return dict(metrics=metrics,traces=checks,errors=errors)
if __name__=='__main__':
    gate=sys.argv[1]
    grades={a:grade(gate,a) for a in ('event','reverse')}
    sealed(gate+'_grade.json',(json.dumps(grades,sort_keys=True,indent=1,ensure_ascii=False)+'\n').encode())
    for k,v in grades.items():print(k,v['metrics'],v['errors'])
