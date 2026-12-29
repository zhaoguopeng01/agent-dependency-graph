"""Reviewer-side chain of exact physical lines and historical numerical cues. Not a scorer."""
from shared_s import *
from collections import Counter
from retrieval_s import Desk
import re
# No labels from this module are available in run-time code.
TRACK={
 1:{'36245':[3,5],'36259':[4,6,7,8,9,10]},
 2:{'36273':[*range(13,21),23],'36285':[7,9,11,13,15,18,22,23,26]},
 3:{'36273':[16,23],'36285':[7,9,11,13,18,22,23,26],'36296':[7],'36297':[5,12],'36298':[12,13,14,20],'36303':[17,20]},
 4:{'36298':[13,14],'36310':[15],'36317':[5,8,9,10,12,14],'36319':[5,7],'36325':[3,5],'36328':[12,13,14,15],'36329':[5]},
 5:{'36298':[13,14],'36319':[5],'36328':[12,13,14,15],'36331':[3,5],'36351':[13,14,17,18],'36367':[5,9]},
 6:{'36298':[13,14],'36328':[12,13,14,15],'36367':[5,9],'36402':[9,13,14,15,16],'36421':[7,12,13,14,15,16,25]}}
POINTS={4:['19.69','20.53','21.07','20.97','21.41','21.01','21.4','22.56'],5:['19.69','20.53','21.07','20.97','0.148','21.3'],6:['19.69','20.53','21.07','20.97','0.148','20.61','21.36','21.26','20.71']}
def public(files):
    return '\n'.join(s for name,s in files.items() if name in ('record.md','data.md'))
def streams(t,m):
    st=stage(t)/m;p=read(st/'handoff.json');r=table(t,m)
    past=history(t,m);prior=recent(past);work=history(t+1,m)[tag(t)]
    z=Desk(t,*sources(t),past,read(P/'archive/brief.json')['task'])
    messages={'extract':[],'write':[]}
    for c in r['model']:
        f=stage(t)/'calls'/c['key']
        messages[c['role']].append(read(f/'request.json')['messages'][0]['content'])
    if p['opening']:assert messages['write'][0]==p['opening']
    # Exact material after the handoff is counted only in real writer inputs.
    queries=messages['write'][1:]
    steps=read(st/'steps.json')['log']
    tooltext=[v['page'] for v in steps if v['page']]
    hits={}
    for sid,ns in TRACK[t].items():
        d=z.db[sid];body=d['body'].splitlines()
        ctx={'utc':d['utc'],'current':sid in z.now,'lookup':sid in p['shown'],'complete_raw':p['shown'].get(sid,False) is None}
        rows={}
        for i in ns:
            s=body[i-1]
            if not s.strip():continue
            raw=f'{i}|{s}'
            assert len(s.strip())>8,(sid,i,s)
            model=any(raw in q for q in messages['extract'])
            sent=raw in p['active']
            initial=sid in p['shown'] and (p['shown'][sid] is None or i in p['shown'][sid])
            assert sent==initial,(t,m,sid,i)
            during=next((j+2 for j,q in enumerate(queries) if raw in q and any(raw in s for s in tooltext)),None)
            rows[str(i)]={'extraction':model,'initial':sent,'tool_first_visible_turn':during}
        hits[sid]=dict(**ctx,lines=rows)
    forms={ 'prior_public':public(prior[1]),'prior_private':prior[1].get('notes.md',''),
        'earlier_public':'\n'.join(public(f) for j,f in past.items() if j!=prior[0]),
        'initial':p['active'],'after_lookup':'\n'.join(queries),
        'current_public':public(work),'current_private':work.get('notes.md','')}
    if '自动提取的持续登记' in p['active']:
        forms['register_excerpt']=p['active'].split('自动提取的持续登记',1)[1].split('\n原件（节选',1)[0]
    else:forms['register_excerpt']=''
    forms['raw_portion']=z.render(p['shown'])
    matches={v:[k for k,s in forms.items() if re.search(r'(?<![\d.])'+re.escape(v)+r'(?!\d)',s)] for v in POINTS.get(t,[])}
    return dict(t=t,method=m,prior=prior[0],files_present=list(prior[1]),status=r['status'],exact=hits,cues=matches,
        operations=[v['ops'] for v in steps],prior_fully_received=bool(prior[1]) and all(x in p['active'] for x in prior[1].values()),
        previous_cost_tokens=tokens(forms['prior_public']))
def summary(d):
    text=[]
    for sid,x in d['exact'].items():
        rows=list(x['lines'].values())
        if not rows:continue
        hi=sum(int(a['initial']) for a in rows)
        late=sum(int(bool(a['tool_first_visible_turn'])) for a in rows if not a['initial'])
        text.append(sid+'='+str(hi)+'+'+str(late)+'/'+str(len(rows)))
    print(d['t'],d['method'],' '.join(text))
if __name__=='__main__':
    assert sys.argv[1] in ('show','save','inspect')
    n=int(sys.argv[2]);assert n in (1,2,3)
    for t in range(1,2*n+1):
        assert (P/f'judge/B{(t+1)//2}/comparison.json').exists()
        series=[streams(t,m) for m in ARMS]
        if sys.argv[1]!='show':check(P/'method'/f'access{t}.json',series,sys.argv[1]=='save')
        for row in series:summary(row)
