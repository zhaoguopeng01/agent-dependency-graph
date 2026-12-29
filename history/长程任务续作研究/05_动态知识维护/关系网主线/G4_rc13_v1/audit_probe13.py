from collections import Counter
from local13 import *
from probe13 import one,plan,DOCS,TARGETS,source
from network13 import Network13
from network11 import candidate_receipt
import subject11 as old
from audit_dual12 import _blind
import score11 as s
def live_check():
    lock=read(HERE13/'probe.lock.json')
    require(lock==plan(),'probe changed')
    prev={read(f)['thread'] for folder in (P11/'runs',P12) for f in folder.rglob('usage.json')}
    seen=set();cost=Counter()
    cases=[]
    for j in (1,2,3):
        base={};hints=set();active=set();extra={};run=Counter()
        n=Network13();n.g.advance('01',[],{},{})
        for k in DOCS:
            r=one(k,j);u=r['usage']
            raw=read(HERE13/f'runs/{k}/{j}/try1/answer.json')['raw'];a=raw['audit']
            require(raw['model']==lock['client']['name'] and a['effort']==lock['client']['effort'] and
                a['binary_sha256']==lock['client']['client'] and a['authentication']=='chatgpt','identity')
            require(a['per_call_ephemeral'] and a['isolated_dynamic_tools'] and not a['inherited_sources']
                and not a['tools_requested'] and not a['developer_instructions'] and not a['base_instructions'],'isolation')
            require(not r['invalid'] and u['thread'] not in prev|seen and u['retries']==0,'invalid data or duplicate')
            seen.add(u['thread']);run.update({f:u[f] for f in ('input','output','reason','cached')})
            base[k]=old.one('old',k,j)['edges']
            parts=source(k)
            v=n.extract(k,'01',parts,[candidate_receipt(parts,base[k],'old')])
            active.update((k,e['src'],e['dst']) for e in v['edges'] if e['tier'] in ('priority','review'))
            extra[k]=list(base[k])
            prior={(e['src'],e['dst']) for e in base[k]}
            stamp=n.checkpoint()['sha']
            for i in TARGETS[k]:
                target=parts[i-1][0]
                q=n.history_read(k,target,'use',limit=16384)
                edges=[e for e in r['edges'] if e['dst']==target]
                a=n.history_hints(q,edges)
                require(all(e['can_authorize'] is False and e['new']==((k,e['src'],e['dst']) not in active)
                            for e in a),'improper promotion')
                hints.update((k,e['src'],e['dst']) for e in a)
                extra[k].extend(e for e in edges if (e['src'],e['dst']) not in prior)
            require(stamp==n.checkpoint()['sha'],'mutated graph')
        cost.update(run)
        left,old_alert,_,_=s._predict(base)
        _,counterfactual,_,_=s._predict(extra)
        cases.append(dict(base=active,hints=hints,before=old_alert,what_if=counterfactual,
                          legacy=left['reviewable'],cost=dict(run)))
    require(len(seen)==len(list(HERE13.rglob('answer.json')))==9,'sessions')
    return cases,dict(cost,total=cost['input']+cost['output'])
def all_new(cases):
    return set.union(*(r['hints']-r['base'] for r in cases))
def mask(cases):
    gold,_,_,checked,_,_,_=s._reference()
    ext=_blind(checked)
    pairs=all_new(cases)-checked.keys()-ext.keys()
    do={}
    for k in DOCS:
        parts=source(k);idx={p[0]:i for i,p in enumerate(parts,1)}
        unseen={p for p in pairs if p[0]==k}
        if not unseen:continue
        # Unlabelled directions mixed with rated directions. Same input for both readers.
        known=sorted([p for p in checked if p[0]==k and checked[p] in ('明确','不成立')],key=fp)[:4]
        do[k]=dict(text={str(i):t for i,(_,t,_) in enumerate(parts,1)},
          pairs={fp(p)[:12]:[idx[p[1]],idx[p[2]]] for p in sorted(unseen|set(known),key=fp)})
    return do
def report():
    cases,cost=live_check();m=mask(cases)
    require(m==read(HERE13/'blind13.json'),'blind case drift')
    gold,_,_,checked,impacts,actual,_=s._reference()
    ext=_blind(checked)
    secondary=checked|ext
    a,b=[read(HERE13/f'judge13_{who}.json') for who in 'AB']
    marks={i for doc in m.values() for i in doc['pairs']}
    require(set(a)==set(b)==marks and len(marks)==23,'blind votes')
    fresh={};controls=Counter()
    for k,doc in m.items():
        for maskid,(i,j) in doc['pairs'].items():
            pair=k,source(k)[i-1][0],source(k)[j-1][0]
            require(fp(pair)[:12]==maskid and all(d[maskid][0] in s.DEF and d[maskid][1] for d in (a,b)),'vote')
            if pair in checked:
                for label,d in [('A',a),('B',b)]:
                    controls[label+'_n']+=1
                    controls[label+'_match']+=int(checked[pair]==d[maskid][0])
                continue
            require(pair not in secondary,'duplicate blind label')
            fresh[pair]=a[maskid][0] if a[maskid][0]==b[maskid][0] else '分歧'
    new=all_new(cases)
    require(new-secondary.keys()==fresh.keys(),'missing label')
    label=secondary|fresh
    old_wrong={tuple(x) for x in read(P12/'reverse_result.json')['stable_targets']['legacy_wrong']}
    missing={tuple(x) for x in read(P12/'reverse_result.json')['stable_targets']['first_absent']}
    def split(sel):return dict(sorted(Counter(label[p] for p in sel).items()))
    def summary(sets,ref):
        return dict(n=[len(v) for v in sets],hit=[len(v&ref) for v in sets],
            stable_hit=len(set.intersection(*sets)&ref),missing_all=s.serial(ref-set.union(*sets)))
    before=[r['base'] for r in cases];added=[r['hints']-r['base'] for r in cases]
    after=[r['base']|r['hints'] for r in cases]
    stable=set.intersection(*added)
    wrong={p for p in new if label[p]=='不成立'}
    signals=[r['before'] for r in cases];sim=[r['what_if'] for r in cases]
    require(all(r['legacy']==r['base'] for r in cases),'different historical projection')
    demand=[]
    for r in cases:
        triggers={('wrong2' if k=='wrong3' else k,b) for k,a,b in r['before']}
        demand.append(dict(old_alert_destinations=len(triggers),probed=sum(
           (k,source(k)[i-1][0]) in triggers for k in DOCS for i in TARGETS[k]),
           missing_destinations=s.serial({p for p in missing if (p[0],p[2]) in triggers})))
    return dict(trigger_diagnostic=demand,calls=9,cost=cost,by_round=[r['cost'] for r in cases],reused=23117,targets=TARGETS,
            before=summary(before,gold),union=summary(after,gold),reference=len(gold),
            event_ref=len(actual),events_before=summary(signals,actual),events_simulated=summary(sim,actual),
            added_events=[len(z-y) for y,z in zip(signals,sim)],checks=split(new),
            primary=split(new&checked.keys()),prior_extra=split(new&ext.keys()),
            blind_extra=split(fresh),controls=dict(controls),all_new=len(new),each=[split(x) for x in added],
            stable=split(stable),stable_missing_recovered=s.serial(stable&missing),stable_false=s.serial(wrong&stable),
            still_wrong=s.serial(old_wrong&set.intersection(*after)),untouched_errors=[len(v&old_wrong) for v in after],
            additional=[dict(pair=list(p),label=label[p],rounds=[j for j,r in enumerate(added,1) if p in r],
              reference=p in gold,origin='legacy' if p in checked else 'earlier' if p in ext else 'new') for p in sorted(new)])
if __name__=='__main__':
    d=report()
    print({k:v for k,v in d.items() if k not in ('additional','by_round')})
