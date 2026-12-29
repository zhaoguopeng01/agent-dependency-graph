"""Inspect downgrade causes in accepted releases. No application of proposed status, no scoring changes."""
from shared_s import *
from state_s import Desk,anchors,parsed
from collections import Counter
from qa.paired_local import accepted_changes
def normalized(a):return {k:sorted(v) for k,v in sorted(a.items()) if v}
def examine(t,m):
    assert m in ('H','G') and (P/f'judge/B{(t+1)//2}/comparison.json').exists()
    z=Desk(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    here=stage(t)/m
    q=read(here/'handoff.json');committed=read(here/'state.json')['table']
    prev=read(stage(t-1)/m/'state.json')['table'] if t>1 else {}
    past=read(stage(t-1)/m/'start.json')['versions'] if t>1 else {}
    current=read(here/'start.json')['versions']
    changes,pages=accepted_changes(t,table(t,m),q)
    accessible=q['extraction']['older']|q['extraction']['current']
    original,edges,bad=parsed(z,changes,accessible)
    assert all([k,reason] in q['review']['suspect'] for k,reason in bad)
    raw={c['key'].strip():c for c in changes['changes']}
    extra={};events=[]
    for name,exc in q['review']['suspect']:
        if name not in original:
            events.append(dict(name=name,kind='rejected_key',why=exc));continue
        old=prev.get(name,{})
        y=raw[name]
        loc,syntax=anchors(y['evidence'],z)
        missing={}
        for sid,numbers in loc.items():
            if sid not in accessible:missing[sid]=numbers
            elif accessible[sid]!=None:
                absent=sorted(set(numbers)-set(accessible[sid]))
                if absent:missing[sid]=absent
        prior=old.get('pins',{})
        matched={k:sorted(set(prior.get(k,[]))&set(v)) for k,v in missing.items() if k in past and past[k]==current[k]}
        linked=bool(missing) and normalized(matched)==normalized(missing) and old.get('state')=='valid'
        rejected=committed[name]['state']=='pending' and y['state']!='pending'
        if exc=='incomplete support':kind='unproven_requirements'
        elif not y['evidence']:kind='no_anchor_offered'
        elif syntax:kind='invalid_address'
        elif not rejected:kind='already_uncertain'
        elif not missing:kind='no_usable_pin'
        elif linked and y['state']=='valid':
            kind='same_key_verified_positions'
            for k,ns in missing.items():extra.setdefault(k,set()).update(ns)
            # Independently check the old locations were accessible upon that old registration.
            origin=next(j for j in range(1,t) if read(P/f'archive/T{j}.json')['through']==old['time'])
            oq=read(stage(origin)/m/'handoff.json')
            previous_seen=oq['extraction']['older']|oq['extraction']['current']
            assert oq['opening']
            for k,needed in missing.items():
                assert k in previous_seen and (previous_seen[k]==None or set(needed)<=set(previous_seen[k]))
                assert read(stage(origin)/m/'start.json')['versions'][k]==current[k]==fp(z.db[k])
        else:kind='additional_evidence_needed'
        missing=normalized(missing)
        events.append(dict(name=name,kind=kind,why=exc,unseen=missing,previously_visible_for_same_key=normalized(matched),
            all_old_valid_positions=linked,previous_status=old.get('state'),proposal=y['state'],stored=committed[name]['state'],
            demoted=rejected,requirements=edges[name],prior_references=old.get('evidence',[]),claims=y['text'],
            references=y['evidence'],volume_if_read=tokens(z.render(missing)) if missing else 0,
            nonempty_missing=sum(bool(z.db[k]['body'].splitlines()[i-1].strip()) for k,v in missing.items() for i in v)))
    def count(d):return tokens(z.render(d)) if d else 0
    high=normalized(extra)
    return dict(t=t,method=m,accepted_pages=pages,proposals=len(changes['changes']),events=events,
        recheckable=high,positions_volume=count(high),whole_doc_volume=count(dict.fromkeys(high)))
def report(n):
    data=[examine(i,m) for i in range(1,2*n+1) for m in ('H','G')]
    views={}
    for m in ('G','H'):
        local=[d for d in data if d['method']==m]
        reasons=Counter(v['kind'] for r in local for v in r['events'])
        views[m]=dict(proposals=sum(r['proposals'] for r in local),events=sum(reasons.values()),causes=dict(reasons),
            demoted=sum(int(v.get('demoted',False)) for r in local for v in r['events']),
            positions_volume=sum(r['positions_volume'] for r in local),whole_doc_volume=sum(r['whole_doc_volume'] for r in local))
    return dict(views=views,epochs=data)
if __name__=='__main__':
    n=int(sys.argv[2]);assert sys.argv[1] in ('show','save','inspect')
    result=report(n)
    if sys.argv[1]!='show':
        assert n==3
        check(P/'method/anchors.json',result,sys.argv[1]=='save')
    print(fmt(result['views']))
    for d in result['epochs']:
        if d['method']=='G':
            print(d['t'],d['positions_volume'],d['whole_doc_volume'],[(e['name'],e['kind']) for e in d['events']])
