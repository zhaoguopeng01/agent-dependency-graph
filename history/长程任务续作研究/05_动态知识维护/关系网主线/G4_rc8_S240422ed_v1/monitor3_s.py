"""Offline receipt and chronology audit. Never invokes the model. No reference labels go to the solver."""
from paged_s import *
from collections import Counter
from state_s import rebuild_graph,Desk,compressed,anchors
from retrieval_s import body
from qa.span_check import strict
def collect(t,arm):
    b=stage(t)/arm
    r=table(t,arm);o=read(b/'handoff.json');u=read(b/'start.json')
    docs,new,day=sources(t)
    db={d['id']:d for d in docs}
    h=history(t,arm);s=Desk(t,docs,new,day,h,read(P/'archive/brief.json')['task'])
    gap=span(t,h)
    pending=[q['id'] for j in gap for q in read(P/f'archive/T{j}.json')['arrival']]
    assert u['gap']==pending==o['gap'] and not set(pending)&set(new)
    assert u['prior_state']==fp({} if t==1 else read(stage(t-1)/arm/'state.json'))
    assert u['prior']==('' if t==1 else pin(stage(t-1)/arm/'result.json'))
    assert o['desk']==s.visible and u['desk']==o['desk'] and u['previous']==o['previous']==fp(h)
    assert o['initial_tokens']==tokens(o['active'])<=OPEN
    used=0;contact=[];refs=Counter();paper=Counter();peak=0
    if o['active']:
        assert s.render(o['shown']) in o['active']
        assert o['active'] in o['opening'] and all(s.db[k]['title'] in o['active'] for k in new)
        for k,ns in o['shown'].items():
            assert k in db
            where='new' if k in new else 'prior'
            refs[where]+=1;paper[where]+=tokens(s.s.render(k,ns))
    for i,v in enumerate(r['model']):
        f=stage(t)/'calls'/v['key']
        q=read(f/'request.json')
        assert len(q['messages'])==1 and q['model']==tr.identity()['name'] and q['reasoning_effort']=='medium'
        assert q['messages'][0]['role']=='user'
        msg=q['messages'][0]['content']
        if v['role']=='write' and not contact:assert msg==o['opening']
        if v['role']=='write':contact.append(v['key'])
        if v['role']=='extract':
            assert arm!='R' and not contact
            backing=o['extraction']
            assert set(backing['older'])<=s.old and set(backing['current'])<=s.now|set(pending)
            assert s.render(backing['older']) in msg and s.render(backing['current']) in msg
        assert v['window']==WINDOW and read(f/'usage.json')['request_sha256']==tr.bridge.sha(tr.bridge.fmt(q))==v['request_sha256']
        used+=v['input']+v['output'];peak=max(peak,v['input']+v['output'])
        assert not (used>TOTAL or v['structured']>ONE) or (r['status'] in ('over_output','over_total') and i==len(r['model'])-1)
    assert used==r['spend']
    if arm!='R':
        k=[v for v in r['model'] if v['role']=='extract']
        assert len(o['pages'])<=len(k)
        if not o['incomplete']:assert len(k)==len(o['pages']) and o['pages'][-1]['more']==False
        for a,d in zip(k,o['pages']):
            right=read(next((stage(t)/'calls'/a['key']).glob('try*/answer.json')))
            piece=json.loads(right['raw']['choices'][0]['message']['content'])
            assert fp(piece)==d['response'] and len(piece['changes'])==d['count']
        if o['incomplete'] and contact:assert '登记分页未完成' in o['active']
    assert bool(contact)==bool(o['opening'])
    actual=history(t+1,arm)[tag(t)]
    assert (r['status']=='submitted')==bool(actual.get('record.md','').strip())
    assert len(r['receipts'])==1 and r['receipts'][0]['files']==r['delivered']
    prev=recent(h)[1]
    assert sorted(k for k in set(prev)|set(actual) if prev.get(k)!=actual.get(k))==r['receipts'][0]['changes']
    prevstate=read(b/'pre_state.json');st=read(b/'state.json')
    if arm=='R':assert not st
    else:
        assert st['table']==prevstate['table']
        for key,row in st['table'].items():
            pins,verified_spacing=strict(t,arm,key,row,s)
            assert row['pins']==pins and all(k in db for k in pins)
            if verified_spacing: assert row['state']=='pending'
            assert pins or row['state']=='pending'
        if arm=='H':assert not {'trace','rules'}&st.keys()
        else:
            frozen=Desk(t,docs,[],day,h,s.words)
            graph=rebuild_graph(frozen,st)
            assert [e['time'] for e in graph.trace]==sorted(e['time'] for e in graph.trace)
            assert all(e['time']<=s.epoch for e in graph.trace)
            assert len(graph.trace)==len(st['trace'])
            assert graph.links_at(len(graph.trace))=={k:v for k,v in graph.links.items() if v}
            for k,row in st['table'].items():
                cur=graph.card(('claim',k))
                assert cur[1]==row['state'] and cur==graph.card(('claim',k),len(graph.trace))
            for i in range(1,t):
                earlier=read(stage(i)/arm/'state.json')
                end=len(earlier['trace'])
                assert earlier['trace']==st['trace'][:end]
                for k,row in earlier['table'].items():
                    c=graph.card(('claim',k),end)
                    assert c[1]==row['state'] and c[0]['text']==row['text'] and c[3]==sorted(row['pins'])
    parts=read(b/'steps.json')['log']
    return dict(stage=t,method=arm,initial=o['initial_tokens'],issuance=refs,issuance_tokens=paper,status=r['status'],peak=peak,
        changes=len(o['review'].get('changed',{})),unanchored_or_held=len(o['review'].get('suspect',[])),
        overhead=read(b/'time.json'),lookups=sum(len(v['ops']) for v in parts),deliver_bytes=sum(len(v.encode()) for v in actual.values()),
        full_cost=r['spend'],answer_turns=len(contact),unique_visible=sha(o['opening']),parent=u['prior'])
def audit(t,save=False):
    checked(t);deliver(t,False)
    q={a:collect(t,a) for a in ARMS}
    keys={};seen={}
    for j in range(1,t+1):
        for arm in ARMS:
            for b in table(j,arm)['model']:
                k=b['key'];th=b['thread']
                assert seen.setdefault(th,k)==k
                if j==t:assert keys.setdefault(k,b)==b
    f=stage(t)/'calls'
    assert set(keys)=={p.name for p in f.iterdir() if p.is_dir()}
    out=dict(ok=True,stage=t,lock=pin(lockname(t)),arms=q,unique_calls=len(keys),paid=sum(v['input']+v['output'] for v in keys.values()),
        isolated_threads=len(seen),sealed={k:v for k,v in resources(stage(t)).items() if k!='quality_pass.json'},audit=pin(Path(__file__)),supplement=pin(P/'qa/span_check.py'))
    check(stage(t)/'quality_pass.json',out,save)
    print('QC OK',t,out['unique_calls'],out['paid'],[(m,v['lookups'],v['unanchored_or_held']) for m,v in q.items()])
if __name__=='__main__':
    assert __debug__ and sys.argv[1] in ('save','inspect')
    audit(int(sys.argv[2]),sys.argv[1]=='save')

