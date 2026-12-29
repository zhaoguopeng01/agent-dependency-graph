"""Only reviewer-side post-batch diagnostics. Rescore no submissions. No writes during live calls."""
from paged_s import *
from state_s import claims_changed
from collections import Counter
from copy import deepcopy
def flatproof(universe,rules,new,old):
    # Exhaustive reachability from independent evidence, no stored links.
    stable={k for k,v in new.items() if claims_changed(old.get(k),v)=='核查'}
    proof=set()
    for _ in range(len(universe)+1):
        recent=set(proof)
        for k,r in universe.items():
            if r['state']!='valid':continue
            if not rules.get(k):proof.add(k)
            for g in rules.get(k,[]):
                if len(g) and all(x in proof and (k in new or x not in stable) for x in g):
                    proof.add(k)
        if recent==proof:return proof
    raise AssertionError('support graph')
def isolate(t):
    from state_s import parsed
    m='G';folder=stage(t)/m
    prior=read(stage(t-1)/m/'state.json') if t>1 else {}
    z,scope,gap=cover(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    result=table(t,m);q=read(folder/'handoff.json');st=read(folder/'state.json')
    assert q['desk']==z.visible
    location=q['extraction']['older']|q['extraction']['current']
    if q['incomplete'] and q['opening']:
        scope.index='登记分页未完成，未列事项需查。\n'+scope.index
    resp=dict(changes=[])
    if q['opening']:
        for root in result['model']:
            if root['role']=='write':break
            assert root['role']=='extract' and root['structured']<=ONE
            pointer=stage(t)/'calls'/root['key']
            r=read(next(pointer.glob('try*/answer.json')))['raw']['choices'][0]['message']['content']
            resp['changes'].extend(json.loads(r)['changes'])
    assert not q['opening'] or len(resp['changes'])==sum(x['count'] for x in q['pages'])
    table_old=prior.get('table',{})
    fresh,edges,bad=parsed(z,resp,location)
    universe=table_old|fresh
    ok=flatproof(universe,st['rules'],fresh,table_old)
    assert {k for k,r in st['table'].items() if r['state']=='valid'}==ok
    liveg,signals,gnet=resolver(z,'G',prior,resp,location)
    assert signals==q['review']
    assert liveg==read(folder/'pre_state.json')
    if q['opening']:
        checkop,checkids=evidence_packet(scope,liveg,signals,gnet)
        assert checkop==q['active'] and checkids==q['shown']
        assert Session(z,checkop,config(t)).make(TOTAL-sum(r['input']+r['output'] for r in result['model'] if r['role']=='extract'))==q['opening']
    sim,alerts,none=resolver(z,'H',dict(table=table_old),resp,location)
    assert none is None
    op,ids=evidence_packet(scope,sim,alerts,none)
    different=[k for k in sim['table'] if sim['table'][k]!=st['table'][k]]
    graph=q['review']
    def totalpairs(rules):return sum(len(g) for rr in rules.values() for g in rr)
    h=read(stage(t)/'H'/'handoff.json')
    g_obs=graph['lines'];h_obs=alerts['lines']
    return dict(t=t,checks='full unindexed proof reconstruction agrees',
        G_rows=len(st['table']),new_or_rechecked=len(fresh),live_use_dependencies=totalpairs(st['rules']),
        inherited_dependencies=totalpairs(prior.get('rules',{})),new_declared=totalpairs(edges),new_groups={k:v for k,v in edges.items() if v},
        old_proofs_visited=sorted(set(graph['visited'])-set(fresh)),additional_holds=graph['checked'],
        scan_lines=len(graph['prior_scan']),subscription_lines=len(graph['via_graph']),
        additional_lines=sorted(set(g_obs)-set(h_obs)),common_hits=sorted(set(graph['via_graph'])&set(h_obs)),
        same_input=op==q['active'] if q['active'] else None,same_raw=ids==q['shown'] if q['active'] else None,
        differences=different,flat_sim_tokens=tokens(op),actual_tokens=q['initial_tokens'],
        actual_GH_equal_material=h['active']==q['active'],actual_GH_equal_request=h['opening']==q['opening'],
        actual_GH_equal_files=table(t,'H')['delivered']==result['delivered'],bad_pins=bad)
def cost(t,m):
    r=table(t,m);folder=stage(t)/m;s=read(folder/'state.json');bill=r['model']
    tally=Counter()
    for k in bill:
        for name in ['input','output','reason','cached','wall','retries']:
            tally[name]+=k[name] or 0
        tally['calls']+=1
        tally[k['role']]+=k['input']+k['output']
    t0=read(stage(t)/'quality_pass.json')['arms'][m]
    tm=t0['overhead']
    return dict(t=t,arm=m,**dict(tally),total=r['spend'],opening=t0['initial'],delivered=t0['deliver_bytes'],
                CPU=tm['parent_cpu'],end_to_end=tm['pre_elapsed']+tm['write_elapsed'],
                state_bytes=(folder/'state.json').stat().st_size,ledger_bytes=len(fmt(s.get('table',{})).encode()),
                raw_bytes=sum((P/'archive'/(tag(i)+'.json')).stat().st_size for i in range(1,t+1)),
                tool_ops=t0['lookups'],peak=t0['peak'],raw_initial=t0['issuance'],raw_initial_tokens=t0['issuance_tokens'])
def inspect(t):
    s=read(stage(t)/'quality_pass.json');calls={}
    for m in ARMS:
        for r in table(t,m)['model']:calls[r['key']]=r
    actual={k:sum(r[k] or 0 for r in calls.values()) for k in ('input','output','cached','reason','wall','retries')}
    actual.update(count=len(calls),elapsed=read(stage(t)/'run_time.json')['elapsed'],total=s['paid'])
    return dict(trace=isolate(t),costs={m:cost(t,m) for m in ARMS},actual=actual)
if __name__=='__main__':
    i=int(sys.argv[2]);assert 2<=i<=3
    for t in (i*2-1,i*2):
        assert (P/'judge'/f'B{i}'/'comparison.json').exists()
        review=inspect(t)
        check(P/'judge'/f'B{i}'/f'diagnostic{t}.json',review,sys.argv[1]=='save')
        print(t,fmt(review['trace'])[:1250],review['actual']['total'])

