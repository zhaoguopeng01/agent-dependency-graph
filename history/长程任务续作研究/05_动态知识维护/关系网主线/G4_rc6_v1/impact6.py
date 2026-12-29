"""Unprivileged candidate overlay on the same frozen graph. Replay only, never grant action."""
from extract6 import *
from score6 import mark
from relations6 import infer
import directed5
from collections import Counter
def see(k,rule,candidates):
    d,n=prior(k)
    r=infer(d,n);assert r==rule
    seed=set(rule['seeds']);valid=set(rule['why'])
    n.begin('proposed-text-links',len(n.trace)+1)
    for ix,e in enumerate(candidates):
        assert {e['src'],e['dst']}<=valid
        p=('candidate6.r1',str(ix))
        n.link(('condition',e['src']),p)
        n.put(p,e,['DRAFT'],status='pending',scope='仅供反查')
        n.link(p,('candidate-use6.r1',e['dst']))
    n.commit()
    out={}
    for mode in ['all','action']:
        eligible=[e for e in candidates if mode=='all' or e['kind']=='操作前提']
        facts={'key'+x:('on' if x in seed else 'off',['DRAFT','TASK']) for x in valid}
        fml={x:[['key'+x]] for x in sorted(valid)}
        for i,e in enumerate(eligible):
            ref='link'+str(i)
            facts[ref]=('on',['DRAFT']);fml[e['dst']].append(['key'+e['src'],ref])
        graph=directed5.Branches(n,'r1_'+mode,facts,fml)
        chosen={x for x in valid if directed5.needs(graph.value(x))}
        assert chosen==seed|{e['dst'] for e in eligible if e['src'] in seed}
        out[mode]=sorted(chosen)
    assert n.links_at(len(n.trace))==dict(n.links)
    return out
def evaluate():
    assert read(R1/'pin.json')==plan()
    d=read(ROOT/'scores.json');pos=read(LOCK6)['positions']
    sums=defaultdict(Counter);details={};bills=[];references={}
    for k in SCOPE:
        w=one(k,False);bills.append(w['bill']);references[str(k)]=w['edges']
        txt=pos[str(k)]['analysis'];idx={x:i for i,x in enumerate(w['keys'])}
        ref=[x for x in d['relations'] if x['k']==k]
        sure={(x['src'],x['dst']) for x in ref if x['certain']}
        uncertain={(x['src'],x['dst']) for x in ref if not x['certain']}
        def distant(x):return {e for e in x if abs(idx[e[0]]-idx[e[1]])>1}
        sem={(x['src'],x['dst']) for x in w['edges']}
        reg={(x['src'],x['dst']) for x in txt['edges']}
        adj=set(zip(w['keys'],w['keys'][1:]))
        result={}
        for arm,pairs in [('reg',reg),('adj',adj),('sol',sem),('union',sem|reg),('both',sem&reg)]:
            x=dict(n=len(pairs),known=len(sure),matched=len(pairs&sure),ambiguous=len(pairs&uncertain),unlisted=len(pairs-sure-uncertain),
                distant=len(distant(sure)),far_hit=len(distant(pairs&sure)))
            sums[arm].update(x);result[arm]=x
        details[str(k)]=result
    labels=d['items']['position']
    for k in REAL:
        candidates=references[str(k if k!='wrong3' else 'wrong2')]
        sim=see(k,pos[str(k)]['analysis'],candidates)
        for row in labels:
            if row['k']==k:row.update({m:row['key'] in z for m,z in sim.items()})
    return dict(edge=dict(sums),detail=details,positions=mark(labels,['seed','G6','action','all']),rows=labels,
        calls=len(bills),invalid=sum(len(read(R1/str(k)/'record.json')['invalid']) for k in SCOPE),
        cost={x:round(sum(y[x] for y in bills),4) for x in ['input','output','count','wall','retries']})
LOCK6=ROOT/'prediction.lock.json'
if __name__=='__main__':
    result=evaluate();put(R1/'impact.json',result)
    print(fmt(result['edge']),fmt(result['positions']),result['cost'])
