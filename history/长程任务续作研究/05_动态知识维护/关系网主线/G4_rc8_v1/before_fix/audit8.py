"""Post hoc evidence audit: never imported by ingestion, dependency logic or delivery."""
from checks8 import *
from codec8 import tokens
def prior_access():
    root=check_e.E
    gaps=[r for r in check_e.table(root/'audit/second/coverage.csv') if r['missing_current']!='-']
    docs={d['id']:d for d in obj(root/'data/asof.json')}
    rows=[];byarm={}
    for arm in ('S','B','L','F','G'):
        counters=Counter()
        for gap in gaps:
            p,o,n=gap['project'],gap['event'],int(gap['period'])
            prior=obj(root/f'results/{n}/{p}/{arm}/start.json')['prior']
            refs=dict(k.split('=') for k in gap['old_refs'].split('|'))
            missing={k:refs[k] for k in gap['missing_current'].split('|')}
            before=prior.get(o)
            if n==1:assert not before
            else:
                prev=obj(root/f'results/{n-1}/{p}/{arm}/result.json')
                assert prev['state'].get(o)==before
                if before:
                    then=before['period']
                    answer=obj(root/f'results/{then}/{p}/{arm}/result.json')['answer']['rows']
                    assert before['row'] in answer and then<n
            if not before:location='cold' if n==1 else 'no_prior'
            elif all(before['row'][f]==s for f,s in missing.items()):
                location='previous' if before['period']==n-1 else 'older_state'
            else:location='different_ref'
            bodies=set(missing.values())
            for s in bodies:assert docs[s]['utc']<DATES[n-1] and (p,o) in topics(docs[s]['title'])
            counters[location]+=1
            rows.append(dict(arm=arm,event=o,shift=n,need=missing,access=location,
                             previous_shift=before['period'] if before else None,raw_tokens=sum(tokens(docs[s]['body']) for s in bodies)))
        byarm[arm]=dict(counters)
    assert len(gaps)==18 and sum(c['access']=='cold' for c in rows)==15
    return dict(counts=byarm,by_event=rows)
def py_archive():
    dates=['2025-07-22','2025-08-12','2025-08-14','2025-09-18','2025-10-07']
    sources=[];folder=ROOT/'env_review/cpython'
    for i,day in enumerate(dates,1):
        p=folder/('T%d.json'%i);posts=obj(p)
        assert posts[0]['created'][:10]==day
        late=[x['url'] for x in posts if x['updated'][:10]>day]
        sources.append(dict(stage=i,day=day,after_cut=late,posts=len(posts),sha=digest(p),
                         body_tokens=sum(tokens(x['body']) for x in posts)))
    assert [x['stage'] for x in sources if x['after_cut']]==[1,4]
    assert sum(s['body_tokens'] for s in sources)==5787
    return sources
def inherited():
    old=ROOT.parent/'G4_rc7_v1'
    prior=obj(old/'r1.scores.json')
    assert len(obj(old/'r1.lock.json')['tests'])==56
    p=prior['position']
    assert p['legacy']['n']+p['tail']['n']==87
    for name in ['legacy','tail']:assert not (p[name]['G6']['miss'] or p[name]['G6']['missing_unknown'])
    assert p['primary']['n']==p['second']['n']==134
    assert len(obj(old/'audit.json')['r1']['rows'])==127
    return {k:p[k] for k in ('legacy','tail')}
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    a=prior_access();print(a['counts'])
    save('posthoc.json',dict(old_coverage=a,backup=py_archive(),checks=inherited()),'--record' in sys.argv)
