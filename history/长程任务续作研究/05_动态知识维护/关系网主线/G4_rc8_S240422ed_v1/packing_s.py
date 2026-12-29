"""Exploratory offline presentation ablation. No edits to real data, runner, support or labels."""
from paged_s import *
from state_s import parsed,rebuild_graph
from qa.paired_local import accepted_changes
from same_history_s import section,pulled
from access_s import TRACK
from collections import Counter
from photometry_s import truth,locate
def test(t,m):
    assert (P/f'judge/B{(t+1)//2}/decision.json').exists()
    raw,new,day=sources(t);hist=history(t,m);task=read(P/'archive/brief.json')['task']
    z,scope,gap=cover(t,raw,new,day,hist,task)
    folder=stage(t)/m;h=read(folder/'handoff.json')
    if not h['active']:
        assert t==2 and table(t,m)['status']=='over_output'
        return dict(t=t,m=m,initial=False)
    assert not h.get('incomplete') and h['desk']==z.visible
    state=read(folder/'pre_state.json')
    if m=='H':net=None
    else:net=rebuild_graph(Desk(t,raw,[],day,hist,task),read(folder/'state.json'))
    x=h['extraction']
    edits,n=accepted_changes(t,table(t,m),h)
    fresh,requires,_=parsed(z,edits,x['older']|x['current'])
    keep={k for k,v in state['table'].items() if v['state']!='valid'}|set(h['review']['changed'])|set(h['review']['checked'])
    keep|={v for groups in requires.values() for group in groups for v in group}
    capture=[];original=scope.opening
    def collect(bulletin,order,anchors):
        capture.append((list(bulletin),list(order),deepcopy(anchors)))
        return original(bulletin,order,anchors)
    scope.opening=collect
    actual,sel=evidence_packet(scope,state,h['review'],net)
    assert actual==h['active'] and sel==h['shown']
    scope.opening=original
    (bulletin,order,anchors),=capture
    def selected(v):
        if v.startswith(('* [','  [')):
            k=json.loads(v[2:])[0]
            assert k in state['table']
            if k not in keep:
                assert v.startswith('  [') and state['table'][k]['state']=='valid'
                return False
        return True
    filtered=[v for v in bulletin if selected(v)]
    challenger,b=original(filtered,order,anchors)
    direct,dr=scope.direct()
    assert tokens(challenger)<=OPEN and tokens(direct)<=OPEN
    def report(x,chosen):
        lines=set();punct=[];nonempty=set()
        for k,indices in chosen.items():
            body=z.db[k]['body'].splitlines()
            view=range(1,len(body)+1) if indices is None else indices
            if not any(any(c.isalnum() for c in body[i-1]) for i in view):punct.append(k)
            for i in view:
                s=body[i-1]
                if s.strip():nonempty.add(k+':'+str(i))
                if any(c.isalnum() for c in s):lines.add(k+':'+str(i))
        tracked={k+':'+str(i) for k,ns in TRACK[t].items() for i in ns if z.db[k]['body'].splitlines()[i-1].strip()}
        shown={k for k,v in state['table'].items() if fmt(compressed(v)) in section(x)}
        return dict(bytes_hash=sha(x),size=tokens(x),count_lines=len(nonempty),count_text=len(lines),count_tracked=len(tracked&nonempty),
            punctuation=sorted(punct),ledger_count=len(shown),ledger=sorted(shown),tracked=sorted(tracked&nonempty),
            lines=sorted(nonempty),text=sorted(lines),selected=chosen,
            critical_old_from_ledger=sorted(k for k,v in truth(6).items() if k.startswith('36328:') and v['scope'] and
                any(a['candidate_exact'] for a in locate(section(x),v))) if t==6 else [],
            critical_old_from_source=[i for i in (12,13,14,15) if pulled(chosen,'36328',i)] if t==6 else [])
    o,l,r=report(actual,sel),report(challenger,b),report(direct,dr)
    lost={k:sorted(set(o[k])-set(l[k])) for k in ('lines','text','tracked','ledger')}
    gained={k:sorted(set(l[k])-set(o[k])) for k in ('lines','text','tracked','ledger')}
    assert not set(lost['ledger'])&keep and set(l['ledger'])<=keep
    for k in lost['ledger']:
        assert state['table'][k]['state']=='valid'
    return dict(t=t,m=m,initial=True,protected=sorted(keep),actual=o,filtered=l,direct=r,lost=lost,gained=gained)
def audit():
    plan=pin(P/'method/组包诊断约定.md')
    assert plan=='10c99a0297e5069a2d2e90794c5001d40de65fdbe8a58702d5ac0ffa08541048'
    saved=[]
    for t in range(1,7):
        g,h=[test(t,m) for m in ['G','H']]
        assert {**g,'m':'H'}==h
        saved.extend([g,h])
    return dict(plan=plan,results=saved)
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect','show')
    d=audit()
    if sys.argv[1]!='show':check(P/'method/packing.json',d,sys.argv[1]=='save')
    for s in d['results']:
        if s['m']=='H' or not s['initial']:continue
        print(s['t'],[(s[v]['size'],s[v]['count_text'],s[v]['count_tracked'],s[v]['ledger_count'],s[v]['punctuation']) for v in ['actual','filtered','direct']],
            'text +/-',len(s['gained']['text']),len(s['lost']['text']),'lost',len(s['lost']['ledger']),s['lost']['tracked'])
        if s['t']==6:
            for k in ['actual','filtered','direct']:print(k,s[k]['critical_old_from_ledger'],s[k]['critical_old_from_source'])
