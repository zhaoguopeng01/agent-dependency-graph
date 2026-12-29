"""Offline robustness checks on old graph text. Perturbations are in-memory
graph fixtures, never a new brief, evaluation task, or fresh model result."""
from graph10 import *
from base6 import prior
import json
from test_edges10 import RC6,read

def probe(realign=True):
    results={};sets=defaultdict(set)
    for k in (9,13,'wrong2'):
        name=str(k);x,_=prior(k);body=x['input']['上一份工作稿']
        epoch=x['conditions'][0]['key'].split('@')[0]
        rec=read(RC6/'semantic'/name/'record.json')
        f=split(body,epoch)
        require([(a,b) for a,b,_ in f]==[(r['key'],r['fragment']) for r in x['conditions']],'bad offsets')
        receipt=bound_receipt([tuple(r[:3]) for r in alignment(f)],rec['edges'])
        n=Network10();n.realign=realign
        n.g.advance('01',[],{},{})
        observed=n.observe_raw(name,'01',body,epoch=epoch,semantic=receipt,extractor='rc6.r1')
        same=n.observe_raw(name,'01',body,epoch=epoch)
        assert same['cache_hit'] and same['edges']==observed['edges']
        basis={(a,b) for e in observed['edges'] if e['tier']!='context' for a,b in [(e['src'],e['dst'])]}
        keys=[key for key,txt,new in f]
        def norm(x):return {(name,i,j) for i,j in x}
        sets['original']|=norm(basis)
        history=[]
        for turn in range(1,4):
            at='0'+str(turn+1)
            n.g.advance(at,[],{},{})
            shifted='\n'*turn+body
            ans=n.observe_raw(name,at,shifted,epoch=at)
            move={new[0]:old for new,old in zip(split(shifted,at),keys)}
            assert all(not e['can_authorize'] for e in ans['history'])
            now={(move[e['src']],move[e['dst']]) for e in ans['edges'] if e['tier']!='context'}
            hints={(move[e['src']],move[e['dst']]) for e in ans['history']}
            history.append(dict(aligned=ans['aligned'],edits=turn,local=len(now),pointers=len(hints),overlap=len(now&hints),expired=len(ans['expired'])))
            sets['after'+str(turn)]|=norm(hints|now)
            sets['local']|=norm(now)
        # One change at a time, unchanged file ID. Reject old receipt and
        # prevent the carried set from linking a touched endpoint, including
        # a change that only adds a negation or duplicates a sentence.
        counts=Counter()
        for i,(key,txt,new) in enumerate(f):
            for action in ('alter','duplicate'):
                m=Network10();m.g.advance('01',[],{},{})
                m.observe(name,'01',f,receipt,'rc6.r1')
                trial=list(f)
                if action=='alter':trial[i]=(key,'此前口径已撤销。'+txt,new)
                else:trial.insert(i+1,('extra',txt,new))
                try:m.observe(name,'01',trial,receipt,'rc6.r1')
                except ValueError:counts['rejected']+=1
                else:raise AssertionError('stale receipt')
                changed=m.observe(name,'01',trial)
                assert not any(key in p['previous'] for p in changed['history'])
                counts[action]+=1
        results[name]=dict(raw=len(f),matched=True,history=history,controls=dict(counts))
    # Earlier human/agent assessments opened only after all replays.
    scores=read(RC6/'scores.json')['relations']
    judged=read(RC6/'pair_check/result.json')['pairs']
    def triple(r):return ('wrong2' if str(r['k'])=='wrong3' else str(r['k']),r['src'],r['dst'])
    gold={triple(r) for r in scores if r['certain']}
    marks={triple(r):r['judged'] for r in judged}
    return dict(details=results,candidates={k:dict(n=len(v),found=len(v&gold),labels=dict(Counter(marks.get(p,'未判') for p in v))) for k,v in sets.items()})

if __name__=='__main__':
    data={'unaligned':probe(False),'aligned':probe()}
    print(data['aligned']['candidates'])
    (ROOT/'stability_result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
