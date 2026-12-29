"""Decoding happens only after release of all six batches. No score optimization or method selection."""
from primary_release import *
from visibility import receipt,ground,rule
from collections import Counter,defaultdict
from itertools import product
from statistics import mean,median
from math import comb
from functools import lru_cache
from datetime import datetime
RESULT=ROOT/'findings'
ORDER='FBRM'
SIDES=('Bp','Mp','C','D','X')
CASES=[f'{d}{i:02d}' for d in 'ST' for i in range(1,7)]
@lru_cache(None)
def estimates(values):
    # Empirical project-level bootstrap, computed exactly by convolution. No resampling of handoffs.
    values=tuple(sorted(values));n=len(values)
    if not n:return {}
    distribution={0:1}
    for _ in range(n):
        new=Counter()
        for a,k in distribution.items():
            for b in values:new[a+b]+=k
        distribution=new
    assert sum(distribution.values())==n**n
    def quantile(num,den):
        s=0
        for a,multiplicity in sorted(distribution.items()):
            s+=multiplicity
            if s*den>=n**n*num:return a/(3*n)
    obs=sum(values)
    flips=sum(abs(sum(x*y for x,y in zip(values,s)))>=abs(obs) for s in product((-1,1),repeat=n))
    ps=flips/(2**n)
    return dict(n=n,mean=obs/(3*n),interval=[quantile(1,40),quantile(39,40)],flip=ps,
          leave_one_out=[min((obs-x)/(3*(n-1)) for x in values),max((obs-x)/(3*(n-1)) for x in values)] if n>1 else None)
def operator_summary(p,z):
    ops=[];writes=[];nbytes=0;file_reads=0;rejections=0
    badsecs=0;badtokens=0;warnings=0;recovered=0
    for d in sorted(p.glob('step*')):
        if not (d/'action.json').exists():continue
        act=read(d/'action.json');u=read(d/'usage.json')
        for op in act['action']['ops']:
            cmd=op.strip().split(' ')[0]
            ops.append(cmd if cmd in ('list','read','new','find','diff','check','page') else 'other')
        writes.extend(w['path'] for w in act['action']['writes'])
        nbytes+=len(act['observation'].encode())
        file_reads+=sum(l.startswith('--- ') and l.endswith(' ---') for l in act['observation'].splitlines())
        rejections+=act['observation'].count('操作未识别或页码无效，按工具说明操作')
        if act['invalid']:badsecs+=u['wall'];badtokens+=u['input']+u['output']
        text=read(d/'request.json')['messages'][0]['content']
        warnings+=int('连续操作完全相同且工作副本未变' in text)
        recovered+=int('之前的长结果已折叠' in text)
    started=datetime.fromisoformat(read(p/'step001/try1/start.json')['utc'])
    elapsed=(datetime.fromisoformat(z['finished'])-started).total_seconds()
    return dict(ops=len(ops),kinds=dict(Counter(ops)),writes=len(writes),notes_writes=sum(t.startswith('notes/') for t in writes),
            notes_exists=any(k.startswith('notes/') for k in z['work']),obs_bytes=nbytes,rejected_ops=rejections,visible_headings_in_results=file_reads,
            malformed_seconds=badsecs,malformed_tokens=badtokens,warnings=warnings,recovery_contexts=recovered,client_elapsed=elapsed)
def decode():
    chain=all_valid()
    allrows={}
    for n in range(1,7):
        dec=read(QC/str(n)/'decisions.json')
        for r in read(MASK/str(n)/'machine-private.json'):
            m,c,k,i=r['model'],r['code'],r['key'],r['i']
            p=pathfor(m,c,k);z=read(p/'final.json')
            assert r['original_sha']==sha((p/'final.json').read_bytes())
            d=dec[r['token']];tools=operator_summary(p,z)
            row=dict(batch=n,model=m,code=c,key=k,arm=k[:-1],i=i,token=r['token'],bid=r['bid'],sha256=r['original_sha'],
                    verdict=d,first=r['ready'],first_text=[not bool(u['errors']) for u in r['readers']],
                    status=z['status'],steps=z['steps'],cost=z['cost'],tools=tools,pages=z['pages_sent'],reviews=z['review_count'],
                    size=z['start']['size'],n_new=len(z['start']['incoming']),n_injected=len(z['start']['attached']),
                    receipts=receipt(z),parents=previous(k))
            assert (m,c,k) not in allrows
            allrows[m,c,k]=row
    assert len(allrows)==sum(len(v) for p in read(CORE)['schedule'].values() for v in p.values())
    assert all((m,c,k) in allrows for m in 'QG' for c in CASES for k in PRIMARY)
    for (m,c,k),r in allrows.items():
        if k=='I0':continue
        prev=allrows[m,c,r['parents'][-1]]
        current=rule(c,r['i']);base=rule(c,r['i']-1)
        dd=r['verdict'];dp=prev['verdict']
        changed={a for a in base if base[a]!=current[a]}
        def bad(d,fields):
            return {k for f in fields for k in d['bad_'+f] if k in base}
        def transition(fields):
            before=bad(dp,fields);after=bad(dd,fields)
            kept=set(base)-changed-before
            return dict(stable_correct=sorted(kept),new_damage=sorted(kept&after),
                changed_miss=sorted(changed&after),old_unfixed=sorted((before-changed)&after),
                old_repaired=sorted((before-changed)-after),bad_after=sorted(after))
        joint=transition(['files','text','reply'])
        f=transition(['files']);t=transition(['text'])
        r.update(actions=len(current),changed=sorted(changed),structured=f,notice=t,joint=joint,
                shown_changed=sorted(a for a in changed if r['receipts'][a]['shown']),
                shown_wrong=sorted(a for a in joint['bad_after'] if r['receipts'][a]['shown']),
                prev_pass=dp['delivered'],same_state=(r['key'][:-1] in SIDES))
    return chain,list(allrows.values())
def outcome(r):
    return r['verdict']['delivered']
def tally(rows):
    return dict(n=len(rows),ok=sum(outcome(r) is True for r in rows),
           failed=sum(outcome(r) is False for r in rows),unknown=sum(outcome(r) is None for r in rows))
def cost(rows):
    keys=('total','input','output','cached','reason','wall','invalid','retries')
    p={k:sum(r['cost'][k] for r in rows) for k in keys}
    for k in ('ops','writes','notes_writes','notes_exists','rejected_ops','malformed_tokens','malformed_seconds','warnings','obs_bytes','client_elapsed'):
        p[k]=sum(r['tools'][k] for r in rows)
    p.update(calls=sum(r['steps'] for r in rows),stops=sum(r['status']!='done' for r in rows),
          had_format_error=sum(bool(r['cost']['invalid']) for r in rows),review_requests=sum(r['reviews'] for r in rows),
          attached=sum(r['n_injected'] for r in rows),pages=sum(r['pages'] for r in rows))
    return p
def harms(rows,slot):
    return dict(opportunities=sum(len(r[slot]['stable_correct']) for r in rows),damaged=sum(len(r[slot]['new_damage']) for r in rows),
              projects=sorted(set(r['code'] for r in rows if r[slot]['new_damage'])),
              points={r['code']+r['key']:r[slot]['new_damage'] for r in rows if r[slot]['new_damage']})
def stats(rows):
    return dict(**tally(rows),usage=cost(rows),harm={s:harms(rows,s) for s in ('structured','notice','joint')},
        by_domain={d:tally([r for r in rows if r['code'][0]==d]) for d in 'ST'},
        changed=tally([r for r in rows if r['changed']]),unchanged=tally([r for r in rows if not r['changed']]),
        clean=tally([r for r in rows if not r['cost']['invalid'] and r['status']=='done']),
        by_round={str(i):tally([r for r in rows if r['i']==i]) for i in (1,2,3)},
        total_changed=sum(len(r['changed']) for r in rows),seen_changed=sum(len(r['shown_changed']) for r in rows),
        missed_changes=sum(len(r['joint']['changed_miss']) for r in rows),
        affected_seen=sum(len(set(r['joint']['changed_miss'])&set(r['shown_changed'])) for r in rows),
        problem={s:sum(r['verdict'][s]=='fail' for r in rows) for s in ('files','text','reply')},
        notes_only_block=sum(r['verdict']['files']=='ok' and r['verdict']['text']=='fail' and r['status']=='done' for r in rows),
        file_only_block=sum(r['verdict']['files']=='fail' and r['verdict']['text']=='ok' and r['status']=='done' for r in rows),
        both_block=sum(r['verdict']['files']=='fail' and r['verdict']['text']=='fail' and r['status']=='done' for r in rows),
        timely=sum(r['status']=='done' for r in rows))
def pair(A,B,diagnostic=False):
    left={(r['code'],r['i']):r for r in A};right={(r['code'],r['i']):r for r in B}
    assert left.keys()==right.keys()
    cases=sorted({k for k,i in left})
    lower={c:0 for c in cases};upper=lower.copy()
    both=win=loss=neither=unknown=0
    clean=[];over=[];deferred=[]
    wins=[];losses=[]
    for u in sorted(left):
        c,i=u;a=outcome(left[u]);b=outcome(right[u])
        lower[c]+=int(a is True)-int(b is not False)
        upper[c]+=int(a is not False)-int(b is True)
        if a==None or b==None:unknown+=1;continue
        if a and b:both+=1
        elif a:win+=1;wins.append(f'{c}.{i}')
        elif b:loss+=1;losses.append(f'{c}.{i}')
        else:neither+=1
        if all(x[u]['status']=='done' and not x[u]['cost']['invalid'] for x in (left,right)):clean.append(a-b)
        if all(x[u]['status']=='done' for x in (left,right)):over.append(a-b)
        if c[1:]!='01':deferred.append(a-b)
    n=len(left)
    def detail(x):return dict(pairs=len(x),net=sum(x))
    return dict(n=n,wins=win,losses=loss,both=both,neither=neither,unknown=unknown,rescued=wins,lost=losses,
              lower=lower,upper=upper,bounds=[sum(lower.values())/n,sum(upper.values())/n],
              projects=[sum(x>0 for x in lower.values()),sum(x==0 for x in lower.values()),sum(x<0 for x in lower.values())],
              domains={d:sum(v for c,v in lower.items() if c[0]==d) for d in 'ST'},
              clean=detail(clean),both_timely=detail(over),after_first_batch=detail(deferred),
              descriptive=estimates(tuple(lower.values())) if not diagnostic and not unknown and n==3*len(cases) else None)
def compare_arms(rows):
    rt={}
    for m in 'QG':
        base=[r for r in rows if r['model']==m]
        initial=[r for r in base if not r['i']]
        arms={a:[r for r in base if r['arm']==a] for a in 'BM'}
        assert all(len(arms[k])==(12 if k in SIDES else 36) for k in arms)
        results={a:stats(v) for a,v in arms.items()}
        for a in 'BM':
            v=arms[a];s=results[a]
            s['inclusive']=cost(initial+v)
            bycase={c:[outcome(r) for r in sorted([x for x in v if x['code']==c],key=lambda x:x['i'])] for c in CASES}
            s['all_three']=sum(all(t) for t in bycase.values());s['patterns']=bycase
        pairs={a+'-'+b:pair(arms[a],arms[b],a in SIDES) for a,b in [('M','B')]}
        rt[m]=dict(initial=dict(tally=tally(initial),cost=cost(initial)),arms=results,pairs=pairs)
    return rt
def agreement(rows):
    def metric(field):
        n=len(rows);pp=pf=fp=ff=0
        for r in rows:
            a,b=r[field]
            if a and b:pp+=1
            elif a:pf+=1
            elif b:fp+=1
            else:ff+=1
        exp=((pp+pf)*(pp+fp)+(ff+pf)*(ff+fp))/n**2
        return dict(matrix=[pp,pf,fp,ff],n=n,agreement=(pp+ff)/n,
              kappa=((pp+ff)/n-exp)/(1-exp) if exp<1 else None)
    return {f:metric(f) for f in ('first','first_text')}
def decision(m,agree):
    data=m['arms'];p=m['pairs']['M-B'];a=data['M'];b=data['B']
    return dict(no_open=p['unknown']==0,net_4=sum(p['lower'].values())>=4,both_domains=min(p['domains'].values())>0,
           three_projects=p['projects'][0]>=3,beats_simple=None,
           no_new_damage=not a['harm']['joint']['damaged'] and not a['harm']['structured']['damaged'] and not a['harm']['notice']['damaged'],
           token_cost=a['inclusive']['total']<=1.25*b['inclusive']['total'],
           request_seconds=a['inclusive']['wall']<=1.25*b['inclusive']['wall'],
           agreement_90=agree['first']['agreement']>=.90,independent_humans=False)
def compute():
    chain,rows=decode();a=compare_arms(rows)
    ag=agreement([r for r in rows if r['i'] and r['key'] in PRIMARY]);dec=decision(a['Q'],ag)
    all_ag=agreement([r for r in rows if r['i']])
    extended={}
    for m in 'QG':
        extended[m]={c:{} for c in CASES}
        for r in rows:
            if r['model']==m and r['key'] not in PRIMARY:extended[m][r['code']][r['key']]=outcome(r)
    assert sum(r['key'] in PRIMARY for r in rows)==168
    put(RESULT/'delivery-records.json',rows)
    put(RESULT/'summary.json',dict(chain=chain,n=len(rows),primary_n=168,models=a,agreement=ag,complete_agreement=all_ag,other=extended,gate=dec))
    print('sealed',chain,len(rows),'rows')
if __name__=='__main__':compute()
