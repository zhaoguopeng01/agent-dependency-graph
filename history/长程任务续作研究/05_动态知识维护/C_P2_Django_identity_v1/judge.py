"""Independent accounting and packet/answer checks. Use the unchanged T3 review contract."""
from branch import *
from decide3 import validate,good,agree
from t3_validate import syntax
def inspect_case(build=False):
    with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline')):
        r=branch()
    st=r['state'];p=st['packet'];a=r['answer'];w=ARM/'reader'
    assert a is not None
    req=g.read(w/'request.json')
    assert req==g.bridge.request('G',v.WRITER+'\n'+g.fmt(p),v.WRITE)
    assert t.h(req)==g.read(R/'preflight.json')['reader_hash']
    assert not list(ARM.rglob('unresolved.json'))
    ansfile,=w.glob('try*/answer.json')
    answer=g.read(ansfile)['raw']
    c=answer['audit']
    assert c['binary_sha256']==t.ident()['client'] and c['authentication']=='chatgpt'
    assert c['per_call_ephemeral'] and c['isolated_dynamic_tools'] and c['local_transport_verified']
    assert not c['tools_requested'] and not c['inherited_sources']
    assert c['base_instructions']==c['developer_instructions']==''
    assert c['agent_items'].count('userMessage')==1 and c['effort']==t.ident()['effort']
    orig=g.read(HOME/'result.json')
    previous=[g.read(t.V2/f'runs/T{i}/G3/result.json') for i in (1,2)]
    oldthreads={g.read(q)['thread']for folder in (O,t.V1,t.V2)for q in (folder/'runs').rglob('usage.json')}
    first,last=r['bills']
    assert last['thread']not in oldthreads and first==orig['bills'][0]
    assert first['part']=='maintain' and last['part']=='reader' and last['window']==475000
    assert r['total']==first['input']+first['output']+last['input']+last['output']
    assert not r['issue'] or r['issue']in ('budget','over_output','empty')
    assert t.cost(p)<=t.PACK and r['initial_packet']==p
    if not r['issue']:assert r['total']<=t.BUD and t.count(a)<=t.OUT and a['body'].strip()
    oldfees=sum(e['total']for e in previous)
    ids=[d['id']for d in p['docs']]
    cited={k for z in a['sources'] for k in z['refs']}
    used=set(a['used'])
    def hist(keys):return sorted(k for k in keys if k.startswith(('1','2')))
    helper=g.read(R/'audit/branch_proof.json')
    assert helper['packet']==p and len(ids)==len(set(ids)) and set(ids)<=set(helper['report']['seen'])
    assert not helper['report']['blocks']
    mapping=helper['report']['edits']
    data={d['id']:d for b in t.originals() for d in b['raw']+b['docs']}
    assert all(d==data[d['id']] for d in p['docs'])
    alias_trace=[dict(origin=x['original'],replacement=x['resolved'],attached=x['resolved'] in ids,
        reported=x['resolved'] in used,numbered_sources=[j for j,z in enumerate(a['sources'],1) if x['resolved'] in z['refs']]) for x in mapping]
    code=g.sha('identity-adjudicate-'+t.sha(ARM/'result.json'))[:10]
    audit=dict(code=code,issue=r['issue'],packet=t.cost(p),body_including_sources=t.count(a),actual_delivery=True,
        attached=ids,used=a['used'],cited=sorted(cited),bad_refs=sorted((used|cited)-set(ids)),
        missing_in_used=sorted(cited-used),uncited_used=sorted(used-cited),syntax=syntax(a['body']),source_count=len(a['sources']),
        old_sent=hist(ids),old_used=hist(used),old_cited=hist(cited),mapping=alias_trace,
        previous_discarded=[d['id']for d in previous[0]['state']['packet']['docs']if d['id'] not in previous[1]['final']['ids'] and d['id']in ids],
        copied_maintenance=t.cap([first]),fresh_reader=t.cap([last]),this_branch=r['total'],
        total_margin=t.BUD-r['total'],packet_margin=t.PACK-t.cost(p),body_margin=t.OUT-t.count(a),
        prior_two=oldfees,branch_three=oldfees+r['total'],historical_three=oldfees+orig['total'],
        combined_T3_unique_tokens=orig['total']+t.cap([last]),combined_all_unique_tokens=oldfees+orig['total']+t.cap([last]),
        reported_cached=last['cached'],reader_wall=last['wall'],new_calls=1,prior_retry=orig['total']-t.cap([first]),
        reader_retries=last['retries'],state_bytes=len(g.fmt({k:v for k,v in st.items()if k not in ('archive','packet')}).encode()),
        client=c['client'],backend_verified=c['backend_internal_instructions_verified'])
    t.stable(R/'audit/case.json',audit,build)
    t.stable(R/'blind/T3.json',[dict(code=code,packet=p,answer=a)],build)
    print('audit',audit,flush=True)
    return audit
def decide(save):
    stats=g.read(R/'audit/case.json')
    code=stats['code']
    def read(name):
        z=g.read(R/f'reviews/{name}.json')
        assert list(z)==[code]
        row=z[code];validate(row,7)
        return row
    left,right,end=[read(name)for name in ('left','right','final')]
    assert end['decision']
    votes={k:dict(same=sum(x==y for x,y in zip(left[k],right[k])),n=len(left[k]))for k in ('V','A','suppV','suppA')}
    valid=good(end,'V') and stats['actual_delivery']
    article=not stats['issue'] and good(end,'A')
    report=dict(V=valid,A=article,joint=valid and article,
        expandedV=valid and end['suppV']==['全','全'],expandedA=article and end['suppA']==['全','全'],
        review_match=votes,assessment=end,cost=stats['this_branch'],new=stats['fresh_reader'])
    t.stable(R/'verdict.json',report,save)
    print('verdict',valid,article,votes)
if __name__=='__main__':
    mode=sys.argv[1]
    assert __debug__ and mode in ('anonymize','sign','verify')
    if mode!='sign':inspect_case(mode=='anonymize')
    if mode!='anonymize':decide(mode=='sign')
