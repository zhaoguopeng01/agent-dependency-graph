"""Gold and independently recomputed values never enter adapt_rules."""
from collections import Counter
import json
from copy import deepcopy
from adapt_rules import Conditions,SumStudy,P1,A
from full import Full
from replay import batch_records, check_scope
from compare import full, relation
from core import digest

def read(f):return json.loads(f.read_bytes())

def structural(pilot):
    data=read(P1/'cases.json')
    gold=read(P1/'gold.json')
    stats=Counter()
    log=[]
    for case in data:
        if (case['pair'].endswith('a'))!=pilot:continue
        uid=case['id']
        model=Conditions(uid)
        truth=Full()
        prev={}
        stats['cases']+=1
        for t,row in enumerate(case['steps'],1):
            visible={k:deepcopy(v) for k,v in row.items() if k in ('ask','stage','aud','put','drop','joint','covered')}
            got,tr,delta=model.advance(deepcopy(visible))
            expected,_=truth.step(visible)
            assert expected==got,(uid,t,expected,got)
            stats['steps']+=1
            kind='hidden' if row.get('boundary') else 'known_gap' if not row.get('covered',True) else 'complete'
            for k,a in got.items():
                oracle=gold[uid][t-1][k]
                assert (a['value'],a['action'],a['issues'])==(oracle['value'],oracle['action'],sorted(oracle.get('issues',[])))
                assert set(oracle['evidence'])<=set(a['sources']+a['rules']+a['supports'])
                record=model.net.at((k,'decision'),t)
                assert record['sources']==sorted(set(a['sources']+a['rules']+a['supports']))
                assert (model.net.get((k,'decision')) is None)==(a['action']=='HOLD')
                stats[kind]+=1
                stats[kind+'_'+a['action']]+=1
                before=prev.get(k)
                if before and (before['value'],before['action'])==(a['value'],a['action']) and any(
                    before[u]!=a[u] for u in ('rules','supports','sources')):
                    stats['same_value_and_action_new_sources']+=1
                    assert k in {d['key'][0] for d in delta}
                if kind=='known_gap': assert 'incomplete' in a['issues']
                prev[k]=a
            log.append(dict(case=uid,t=t,kind=kind,input=digest(visible),result=got,
                           trigger=tr['reasons'],patch=delta))
    assert stats['cases']==(12 if pilot else 36)
    if not pilot:
        assert stats['hidden']==stats['known_gap']==2
        blind=[r for r in log if r['kind']=='hidden']
        assert len({x['input'] for x in blind})==1 and blind[0]['result']==blind[1]['result']
        assert 'banned' in next(r for r in log if r['kind']=='known_gap')['result']['x']['issues']
    print('P1a',dict(stats))
    return dict(stats=dict(stats),rows=log)

def cumulative():
    m=SumStudy()
    raw=check_scope()
    chain=None
    history=[]
    changed=[]
    for t in range(1,7):
        obs,refs,chain=batch_records(t,chain,raw)
        history.append(obs)
        m.advance(t,obs)
        ref=full(history)
        saved=read(A/'回放'/f'批次{t}.json')
        assert saved['signature']==chain and saved['new']==refs
        for name,pair in ref.items():
            key=tuple(name.split('.'))
            new=m.net.get(key)
            r=m.net.record(key)
            assert (new['B'],new['M'])==pair and new['direction']==relation(pair)
            assert r['scope']==saved['state'][name]['trace']
            assert len(r['sources'])==saved['state'][name]['source_count']
            if t>1 and m.net.at(key,t-1)['value']['direction']!=new['direction']:
                changed.append([name,t])
    assert changed==[['S.wall',4],['S.wall',6]]
    stats=dict(checked=6*len(ref),changed=changed,trace=m.net.trace)
    print('cumulative',stats['checked'],changed)
    return stats
