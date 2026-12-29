"""Read archived receipts, screen each draft once, only then attach assessments."""
from collections import Counter
from pathlib import Path
from local12 import P11, fp, pin, require, read, write
from reverse12 import screen
import score11 as s

HERE=Path(__file__).resolve().parent
FROZEN='c64b84e8831cfbb2c13aadb3234fb5f92580b32f98361eea9e18ab3784c7bde3'
SPEC='37527f26194ef88f6269f84ee51794083dbc0c0bbac76fa4526dddb84c683ac2'
MODES=('mixed','graph_only')
LANES=('risk','extra','both')


def _collect():
    require(pin(HERE/'reverse12.py')==FROZEN,'unfrozen reverse method')
    from hashlib import sha256
    pre=(HERE/'逆查说明.md').read_bytes().split('\n## 结果'.encode())[0]
    require(sha256(pre).hexdigest()==SPEC,'screening protocol changed')
    expected={path:sha for sha,path in (line.split('  ',1) for line in (P11/'SHA256SUMS').read_text().splitlines())}
    def frozen(name):
        require(pin(P11/name)==expected[name],'archived input changed')
        return read(P11/name)
    records=[]
    old=frozen('old.lock.json')
    sessions=set()
    for j in (1,2,3):
        screens={m:[] for m in MODES}
        active=set();inside=set();parts_by_doc={};pred={}
        total=0
        for doc,frames in s._frames().items():
            # No transport, no other methods, no shape from reference labels.
            rec=frozen(f'runs/old/{doc}/{j}/checked.json')
            u=rec['usage']
            require(rec['doc']==doc and rec['round']==j and rec['method']=='old' and
                    rec['edges'] and not rec['invalid'] and u['stop']=='stop' and u['events']==1
                    and u['thread'] not in sessions and u['request_sha256']==old['req'][doc],'receipt')
            sessions.add(u['thread'])
            total+=u['input']+u['output']
            pred[doc]=rec['edges']
            rows=[(r['key'],r['span'][2],r['block']) for r in frames]
            parts=[(a,b,i==0 or c!=rows[i-1][2]) for i,(a,b,c) in enumerate(rows)]
            parts_by_doc[doc]=parts
            graph=s.ClauseEvidenceIndex().update(doc,parts,s.bound_receipt(rows,pred[doc]),extractor='score11')
            for r in graph['edges']:
                p=doc,r['src'],r['dst']
                inside.add(p)
                if r['tier']!='context':active.add(p)
            for m in MODES:
                result=screen(parts,graph['edges'],graph_only=m=='graph_only')
                require(len(result)==5 and len({(r['src'],r['dst']) for r in result})==len(result),'matched slots')
                for r in result:
                    p=doc,r['src'],r['dst']
                    require(r['can_authorize'] is False and ((r['lane']=='risk' and p in active)
                         or (m=='mixed' and r['lane']=='extra' and p not in inside)),'new authority or lane drift')
                    screens[m].append(dict(doc=doc,**r))
        records.append(dict(active=active,inside=inside,pred=pred,screens=screens,
                            cost=total,parts_sha=fp(parts_by_doc)))
    require(len(sessions)==9 and len({r['parts_sha'] for r in records})==1,'input mismatch')
    return records


def _events(pairs):
    # Two archived instants share the exact same draft. No speculative event generation.
    return set(pairs)|{('wrong3',a,b) for d,a,b in pairs if d=='wrong2'}


def _judgments():
    extra={}
    for stem in ('judgment','extra'):
        a,b=[read(P11/(stem+'_'+who+'.json')) for who in ('A','B')]
        require(a.keys()==b.keys(),'incomplete secondary assessment')
        for k in a:extra[k]=a[k][0] if a[k][0]==b[k][0] else '分歧'
    return extra


def report():
    records=_collect()
    gold,amb,far,checked,impacts,actual,_=s._reference()
    secondary=_judgments()
    wrong={p for p,v in checked.items() if v=='不成立'}
    active=[r['active'] for r in records]
    common=set.intersection(*active)
    stable_wrong=common&wrong
    stable_missing=gold-set.union(*active)
    output=dict(frozen=FROZEN,protocol=SPEC,parts_sha=records[0]['parts_sha'],
        original_tokens_reused=sum(r['cost'] for r in records),new_model_calls=0,
        references=dict(first=len(gold),legacy=len(checked),events=len(impacts),impacted=len(actual)),
        stable_targets=dict(common=len(common),legacy_wrong=s.serial(stable_wrong),
                            first_absent=s.serial(stable_missing)),
        rounds=[],summary={})
    sets={m:{lane:[] for lane in LANES} for m in MODES}
    alerts=[]
    for j,r in enumerate(records,1):
        old,flagged,_,_=s._predict(r['pred'])
        require(old['reviewable']==r['active'] and old['all']==r['inside'],'baseline differs')
        alerts.append(flagged)
        bad=r['active']&wrong
        lost=gold-r['active']
        background=r['inside']-r['active']
        def metrics(pairs):
            ev=_events(pairs)
            legacy_unknown=pairs-checked.keys()
            return dict(n=len(pairs),first=len(pairs&gold),ambiguous=len(pairs&amb),
                reversed_reference_only=len({p for p in pairs-gold if s.reverse(p) in gold}),
                legacy=s._counts(pairs,checked,s.DEF),
                legacy_unknown_other_panel=dict(sorted(Counter(secondary.get(fp(p)[:9],'未判')
                                for p in legacy_unknown).items())),
                stable_wrong=len(pairs&stable_wrong),stable_missing=len(pairs&stable_missing),
                event_overlap=s._counts(ev,impacts,s.EVENTS),
                old_alert_overlap=len(ev&flagged),impacted_old_alert_overlap=len(ev&actual&flagged),
                impacted_unalerted=s.serial((ev&actual)-flagged))
        row=dict(round=j,source_tokens=r['cost'],
                 baseline=dict(active=len(r['active']),background=len(background),
                   first=len(r['active']&gold),wrong=s.serial(bad),missing=s.serial(lost),
                   missing_in_background=s.serial(lost&background),legacy=s._counts(r['active'],checked,s.DEF),
                   alerts=s._counts(flagged,impacts,s.EVENTS),missed_impacts=s.serial(actual-flagged)))
        for m in MODES:
            picks=r['screens'][m]
            selected={lane:{(x['doc'],x['src'],x['dst']) for x in picks if x['lane']==lane}
                      for lane in ('risk','extra')}
            selected['both']=selected['risk']|selected['extra']
            allp=selected['both']
            require(len(allp)==15,'duplicate or unequal budget')
            for lane,values in selected.items():sets[m][lane].append(values)
            row[m]=dict(picks=picks,metrics={lane:metrics(v) for lane,v in selected.items()},
                        not_prompted=dict(legacy_wrong=s.serial(bad-allp),first_missing=s.serial(lost-allp),
                          stable_wrong=s.serial(stable_wrong-allp),stable_missing=s.serial(stable_missing-allp),
                          impacted_without_prompt=len(actual-_events(allp))))
        output['rounds'].append(row)
    output['legacy_stability']=dict(active=s._stability(active,gold),events=s._stability(alerts,actual))
    for m in MODES:
        output['summary'][m]={}
        for lane,runs in sets[m].items():
            ever=set.union(*runs);always=set.intersection(*runs)
            output['summary'][m][lane]=dict(stability=s._stability(runs,stable_missing|stable_wrong),
                union_legacy=s._counts(ever,checked,s.DEF),
                intersection_legacy=s._counts(always,checked,s.DEF),
                stable_wrong_any=s.serial(ever&stable_wrong),stable_wrong_all=s.serial(always&stable_wrong),
                stable_wrong_never=s.serial(stable_wrong-ever),stable_missing_any=s.serial(ever&stable_missing),
                stable_missing_all=s.serial(always&stable_missing),stable_missing_never=s.serial(stable_missing-ever),
                events_any=len(_events(ever)&actual),events_all=len(_events(always)&actual),
                events_never=len(actual-_events(ever)),both_kinds_seen=bool(ever&stable_wrong and ever&stable_missing))
    return output


if __name__=='__main__':
    path=HERE/'reverse_result.json'
    result=report()
    if path.exists():require(result==read(path),'result changed')
    else:write(path,result)
    for m in MODES:
        print(m, result['summary'][m]['both'])
