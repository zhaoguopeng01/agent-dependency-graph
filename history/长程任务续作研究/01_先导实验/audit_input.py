"""Second implementation: reconstruct from raw feeds and validate all visible projections.
This verifier has no dependency on the generator, retrieval or local model."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,xml.etree.ElementTree as ET
from collections import Counter
import csv
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_bytes())
def require(b,msg):
    if not b:raise RuntimeError(msg)
def strict_fit(version,size,limit):
    components=version.split('.')
    return len(components) in (2,3,4) and all(part.isascii() and part.isdecimal() for part in components) and size<=limit
def compute(f,p,rows):
    bydate=sorted(rows,key=lambda v:(v['date'],v['id']))
    if f=='match':
        def difference(row):
            return (row['h']-row['v'])*(1 if p['side']=='home' else -1)
        margin=sorted(map(difference,bydate))[-1]
        result=[r for r in bydate if difference(r)==margin][0]
        val=margin; dest=result[p['side']]
    elif f=='release':
        eligible=[v for v in bydate if strict_fit(v['id'],v['size'],p['cap'])]
        result=eligible[-1];val=result['size'];dest=result['file']
    else:
        base=p['name'];result=next(v for v in rows if v['id']==base)
        for row in bydate:
            if base in row['obsoletes']: result=row
        val=result['date'];dest='rfc'+result['id'][3:]+'.txt'
    return {'report':dict(id=result['id'],value=val),'queue':dict(target=dest,slot=p['slot'])}

@lru_cache(None)
def raw(source):
    path=ROOT/'data'/source
    if source.startswith('football'):
        records=[{'id':'M%03d'%n,'date':v['date'],'home':v['team1'],'away':v['team2'],'h':v['score']['ft'][0],
                  'v':v['score']['ft'][1]} for n,v in enumerate(load(path)['data']['matches'],1)]
    elif source.startswith('pypi'):
        records=[]
        for version,files in load(path)['releases'].items():
            options=sorted((x['upload_time_iso_8601'],x['filename'],x['size']) for x in files if x['packagetype']=='sdist'
                     and '2010-01-01'<=x['upload_time'][:10]<'2025-07-01')
            if options:
                date,filename,size=options[0];records.append(dict(id=version,date=date,file=filename,size=size))
    else:
        records=[]
        for r in ET.parse(path).findall('./{*}rfc-entry'):
            try:
                time=datetime.strptime(r.findtext('./{*}date/{*}month')+' '+r.findtext('./{*}date/{*}year'),'%B %Y').strftime('%Y-%m')
            except (ValueError,TypeError):continue
            title=' '.join((r.findtext('./{*}title') or '').split())
            if '1990-01'<=time<='2025-12' and title:
                records.append(dict(id=r.findtext('./{*}doc-id'),title=title,date=time,
                      updates=[i.text for i in r.findall('./{*}updates/{*}doc-id')],
                      obsoletes=[i.text for i in r.findall('./{*}obsoletes/{*}doc-id')]))
    return sorted(records,key=lambda v:(v['date'],v['id']))
def verify():
    g=load(ROOT/'evaluation/gold.json');keys=set(g)
    require(len(keys)==48,'expect 48 checkpoints')
    require({f.name for f in (ROOT/'workspace').iterdir() if f.is_dir()}==keys,'input count mismatch')
    digest=load(ROOT/'evaluation/source_sha256.json')
    for f,v in digest.items():require(hashlib.sha256((ROOT/'data'/f).read_bytes()).hexdigest()==v,f)
    previous={}; seen=set();stats=Counter(); duplicates=[];cluster={};details={}
    for k,row in g.items():
        w=ROOT/'workspace'/k;f=row['kind'];p=row['parameters'];pid=row['project'];src=p['source']
        old=load(w/'archive.json');delta=row['current'];prior=load(w/'previous.json')
        require(len(old)==row['prior_n'] and len(delta)==12,k)
        require(prior==row['original']==compute(f,p,old),k+' old')
        if pid in previous:require(previous[pid]==prior,k+' prior changes')
        previous[pid]=prior
        ordered=raw(src)
        position=ordered.index(delta[0])
        require(ordered[position:position+12]==delta,k+' delta sequence')
        if f!='catalog':require(ordered[:position]==old,k+' missing old')
        else:
            at=next(n for n,v in enumerate(ordered) if v['id']==p['name'])
            require(at<position and old[0]==ordered[at],k+' original')
            require(not any(p['name'] in z['obsoletes'] for z in ordered[at+1:position]),k+' missed supersession')
            require(all(v in ordered[at:position] for v in old),k+' old page leak')
        expect=compute(f,p,old+delta)
        require(expect==row['expected'] and (prior!=expect)==bool(row['stage']),k+' target')
        di={r['id']:r for r in delta}
        require(len(di)==12 and set(di)==set(row['aliases'].values()),k+' aliases')
        for x in delta:
            sid=(src,x['id'])
            if sid in seen:duplicates.append(sid)
            seen.add(sid)
        focus=row['aliases'][row['focus']]
        missing=compute(f,p,old+[r for r in delta if r['id']!=focus])
        only=compute(f,p,old+[di[focus]])
        require(missing==prior and only==expect,k+' counterfactual')
        # All 12 single-file omissions, including non-pivotal records.
        pivots=[x for x in di if compute(f,p,old+[r for r in delta if r['id']!=x])!=expect]
        require(pivots==([focus] if row['stage'] else []),k+' nonunique')
        title=load(w/'directory.json')
        require(set(title)==set(row['aliases']),k+' directory')
        for alias,zid in row['aliases'].items():
            body=(w/(alias+'.txt')).read_text()
            z=di[zid]
            require(body.splitlines()[0]==title[alias] and z['id'] in title[alias],k+' title')
            if f=='match':
                require(body.endswith('%s-%s.\n'%(z['h'],z['v'])) and z['home'] in body and z['away'] in body,k+' score')
            elif f=='release':
                require(str(z['size'])+' bytes' in body and z['file'] in body,k+' archive')
            else:
                require(body.splitlines()[1]=='Updates: %s. Obsoletes: %s.'%(', '.join(z['updates']) or 'none',
                        ', '.join(z['obsoletes']) or 'none'),k+' relations')
        stats[f+'_'+str(row['stage'])]+=1
        cluster.setdefault(pid,[]).append(row['stage'])
        details[k]=dict(recomputed=expect,miss_critical=missing,only_critical=only,unique_necessary=pivots)
    require(not duplicates,str(duplicates))
    require(len(cluster)==24 and all(sorted(v)==[0,1] for v in cluster.values()),'unpaired')
    report=dict(unique_projects=len(cluster),unique_new_records=len(seen),counts=dict(stats),
                checkpoints=len(g),leave_one_out_checks=len(g)*12,duplicate_new_records=duplicates,results=details)
    (ROOT/'evaluation/independent.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print({k:v for k,v in report.items() if k!='results'})
if __name__=='__main__': verify()

