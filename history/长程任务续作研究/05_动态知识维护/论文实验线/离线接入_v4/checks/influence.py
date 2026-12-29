"""Frozen-G probes. Stage all observations before opening the evaluator mapping."""
from pathlib import Path
from collections import Counter
import sys,tempfile,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import (ROOT,require,digest,readjson,writejson,enforce,timing,elapsed)
from checks.frozen_cases import materials,rubric,freeze,P
def extra(n):
    # Unrelated material is constant across both releases; no scored task files are used.
    kinds=['scenery delivery','choreography session','concert invoice','musical instrument pickup','advertising proof','garden visit','catering hour','volunteer orientation']
    return {f'files/f{j+1:04d}.txt':f'Session {j+1} covers the {kinds[j%len(kinds)]}.\nKeep the voucher under register {j+71}.\nNo refreshments ordered.' for j in range(n)}
def run(d,noise=0,consume='all'):
    from graph.adapter import GraphAdapter
    with tempfile.TemporaryDirectory() as root:
        add=extra(noise)
        v1={**d['v1'],**add};v2={**d['v2'],**add}
        task=d['questions']
        g=GraphAdapter(Path(root).resolve())
        try:
            g.publish(1,v1,task[0])
            for f in sorted(v1 if consume=='all' else d['v1'] if consume=='small' else []):
                g.read(f)
            for p in P:g.write(p,d['work'][p])
            before=g.snapshot()
            require(before['track'] is None and set(P)==set(before['drafts']),'actual drafts')
            require(not before['reviews'] and not any(x['uses'] for x in before['drafts'].values()),'supplied uses or approval')
            g.end_stage()
            idx=g.publish(2,v2,task[1])
            fresh=g.snapshot()
            listed=g.query('list')
            reports={p:g.query('check',path=p) for p in P}
            post=g.snapshot()
            require(not post['reviews'] and post['model_delivery'] is None,'no approval or live model')
            row={'mode':consume,'added':noise,'inputs':digest({'public':[v1,v2],'tasks':task,'work':d['work']}),
                 'index':dict(Counter(z['state'] for z in idx['views'])),'more':listed.get('more'),'drafts':{},
                 'initial_source_count':len(v1),'initial_source_reads':len(v1) if consume=='all' else 4 if consume=='small' else 0,
                 'native_obligations':len(post['obligations']),'review_queue':len(fresh['review_queue']),
                 'generated_approvals':len(post['reviews']),'model_delivery':post['model_delivery'],
                 'tool_bytes':post['meters']['tool_bytes'],'db_bytes':post['meters']['db_bytes']}
            for p in P:
                z=before['drafts'][p];new=fresh['drafts'][p];q=reports[p];ev=[]
                for e in q.get('evidence',[]):
                    f=e['path'];lo=e['lo'];hi=e['hi']
                    require(f in v2 and 1<=lo<=hi,'no hidden source')
                    require(e['version']==post['sources'][f]['version'],'current evidence version')
                    body=''.join(v2[f].splitlines(keepends=True)[lo-1:hi])
                    require(e['text']==body,'verbatim current lines')
                    ev.append({'path':f,'lo':lo,'hi':hi,'mode':e['mode'],'version':e['version'],
                               'excerpt':e['text'],'authorize':e.get('can_authorize')})
                it=next((x for x in listed['items'] if x.get('kind')=='draft' and x['path']==p),{})
                row['drafts'][p]={'anchors':[[a['path'],a['spans']] for a in z.get('anchors',[])],
                     'links':sorted(z['links']),'early':z['state'],'internal':new['state'],'visible':it.get('state'),
                     'dirty':it.get('dirty',[]),'check':q.get('state',q.get('status')),
                     'issues':sorted(q.get('issues',[])),'evidence':ev}
            return row
        finally:g.close()
def summary(rows):
    table={}; allrows=[]
    for case,r in rows.items():
        how,op,need,change,target,description=rubric()[case]
        d=materials()[case]
        changed={j for j,(a,b) in enumerate(zip(d['v1'].get(target,'').splitlines(),d['v2'].get(target,'').splitlines()),1) if a!=b}
        if target:
            changed.update(range(1+len(d['v1'].get(target,'').splitlines()),len(d['v2'][target].splitlines())+1))
        if len(changed)>1:changed.discard(1) # ignore the edition number when a content line also changed
        table[case]={'how':how,'op':op,'expect_review':need,'expect_action':change,
                     'explanation':description,'update':target,'changed_lines':sorted(changed)}
        for i,p in enumerate(P):
            a=r['drafts'][p]
            matches=[e for e in a['evidence'] if e['path']==target and any(e['lo']<=j<=e['hi'] for j in changed)]
            rr={'case':case,'item':i,'need':i in need,'change':i in change,'how':how,'op':op,
                'visible':a['visible'] is not None,'prompted':a['visible']=='changed','internal':a['internal']=='changed',
                'excerpt':bool(matches),'linked':target in a['links'],'named_target':target in a['dirty'],
                'exact_hint':'superseded-draft' in a['issues'],'has_anchor':bool(a['anchors']),
                'any_authorization':any(x['authorize'] for x in a['evidence']),'target_anchor':any(x[0]==target for x in a['anchors'])}
            allrows.append(rr)
            for flag in ('prompted','named_target','excerpt','exact_hint','linked','target_anchor'):
                table[case].setdefault(flag,[])
                if rr[flag]:table[case][flag].append(i)
    def stats(sub):
        out={'n':len(sub),'need':sum(x['need'] for x in sub),'action':sum(x['change'] for x in sub)}
        for field in ('prompted','internal','named_target','excerpt','exact_hint','linked','target_anchor','has_anchor','any_authorization','visible'):
            hits=sum(x['need'] and x[field] for x in sub);spurious=sum(not x['need'] and x[field] for x in sub)
            out[field]={'hit':hits,'on_other':spurious,'miss':out['need']-hits,'quiet_other':len(sub)-out['need']-spurious}
        return out
    return {'pooled':stats(allrows),'by_mode':{k:stats([x for x in allrows if x['op']==k or x['how']==k]) for k in sorted({v[t] for v in rubric().values() for t in [0,1]})},'cases':table}
def execute(spec,rep=1):
    runs=[];times=[]
    for _ in range(rep):
        start=timing()
        data={k:run(d,**spec) for k,d in materials().items()}
        times.append(elapsed(start))
        runs.append(data)
    reports=[summary(r) for r in runs]
    return dict(spec=spec,repeats=rep,summary=reports[0],replicate_summaries=reports[1:],
                all_stats_equal=all(z==reports[0] for z in reports),ms=times,trace=runs)
if __name__=='__main__':
    enforce()
    require(freeze()==readjson(ROOT/'records/i5_preflight.json'),'locked inputs')
    r=execute({},3);writejson(ROOT/'results/02_g_observations.json',r)
    print('stable',r['all_stats_equal'],'elapsed ms',r['ms'])
    print(r['summary']['pooled'])
    for k,z in r['summary']['cases'].items():print(k,*[z[m] for m in ['expect_review','prompted','named_target','excerpt','exact_hint','target_anchor']])
