"""Offline qualification. Only original signed bytes may become an evidence index."""
from pathlib import Path
import sys,json,subprocess,copy,time,statistics
from unittest.mock import patch
from contextlib import contextmanager
from equivalence import Index,digest,stamp,require
R=Path(__file__).resolve().parent
O=R.parent/'C_P2_Django_T3_v1'
sys.path.insert(0,str(O))
import t3_run as t
g,v=t.g,t.v
HOME=O/'runs/T3/G3'
PARENT=t.V2/'runs/T2/G3/result.json'
FEEDBACK=t.old
def signed():
    assert __debug__
    out={}
    for p in (O,t.V2,t.V1):
        out[p.name]=[t.sealed(p),t.sha(p/'SHA256SUMS')]
    assert t.pins3()==g.read(O/'lock.json')['pins']
    assert t.ident()==g.read(O/'lock.json')['pins']['model']
    assert [t.BUD,t.PACK,t.OUT]==[128000,16384,4096]
    return out
def snapshots():
    source=[]
    for j,b in enumerate(t.originals(),1):
        folder=(O if j==3 else t.V1)/f'sources/T{j}'
        source.append((j,b,g.read(folder/'manifest.json'),folder))
    return source
def visible(payload):
    return payload['新增']+payload['前期原件']+payload.get('另调原件',[])
def payload(prompt):
    return json.loads(prompt.splitlines()[-1])
def original(folder,part,prompt,schema):
    req=g.bridge.request('G',prompt,schema)
    raw=(folder/part/'request.json').read_bytes()
    require((g.fmt(req)+'\n').encode()==raw,'request drift: '+part)
    require(t.h(req)==g.read(folder/part/'usage.json')['request_sha256'],'billing mismatch')
    return digest(raw)
def match(index,ans,prompt):
    doc=visible(payload(prompt))
    clean,report=index.resolve(ans,doc)
    require(report['may_compile'],'unresolved items: '+str(report['held_keys']))
    seen=set(report['seen'])
    assert all(v.reference(item)<=seen for item in clean['items'])
    assert clean['read']==ans['read'] and [x['key'] for x in clean['items']]==[x['key']for x in ans['items']]
    return clean,report
def diagnostics(idx,arch):
    # Exhaust all single-record directed pairs and both self-reference and empty contexts.
    oracle=g.read(R/'audit/oracle.json')
    links={u:v for d,f in oracle['pairs'] for u,v in ((d,f),(f,d))}
    assert dict(idx.aliases)==links
    totals=dict(tp=0,tn=0,fp=0,fn=0)
    rows={}
    for present,record in arch.items():
        have=idx.visible([record])
        for ask in arch:
            got=idx.lookup(ask,have)
            if present==ask:
                assert got==ask
                continue
            truth=links.get(ask)==present
            assert got is None or got==present
            outcome=('tp' if truth else 'fp') if got else ('fn' if truth else 'tn')
            totals[outcome]+=1
            kind=present[1]+'→'+ask[1]
            rows.setdefault(kind,dict(tp=0,tn=0,fp=0,fn=0))[outcome]+=1
        assert idx.lookup(present,set()) is None and idx.lookup(present,arch.keys())==present
    assert totals['tp']==2*len(oracle['pairs']) and totals['fp']==totals['fn']==0
    assert sum(totals.values())==len(arch)*(len(arch)-1)
    # Every full span must work in both directions in all slots. Never rewrite a read operation.
    for src,dst in links.items():
        item=dict(key='01',policy=[src],context=[src],evidence=[[src],[src,src]])
        query=dict(read=[src],items=[item])
        alt,n=idx.resolve(query,[arch[dst]])
        assert len(n['edits'])==5 and n['may_compile'] and alt['read']==[src]
        assert alt['items']==[dict(key='01',policy=[dst],context=[dst],evidence=[[dst],[dst,dst]])]
        assert query['items'][0]['policy']==[src]
    # No group dropped for a real unread or a manufactured non-existent reference.
    return dict(pairs=totals,directions=rows,self=len(arch),empty=len(arch),all_slots=5*len(links),
                per_stage=[sum(v['stage']==j for v in idx.proof.values())for j in (1,2,3)])
def rerun(j,series,ix):
    root={'original':t.V1,'feedback':t.V2,'T3':O}[series]
    path=root/f'runs/T{j}/G3'
    record=g.read(path/'result.json')
    trace=[]
    raw_call=v.call
    def recorded(where,prompt,schema,live,bills):
        assert where.parent==path and not live
        request_hash=original(path,where.name,prompt,schema)
        text=raw_call(where,prompt,schema,False,bills)
        if where.name in ('maintain','reread'):
            trace.append((prompt,json.loads(text),request_hash))
        return text
    with patch.object(v,'call',recorded):
        if series=='original':rebuilt=v.runone(j,'G3',False)
        elif series=='feedback':rebuilt=FEEDBACK.step(j,'G3',False)
        else:rebuilt=t.step(j,'G3',False)
    assert record==rebuilt
    parent=None if j==1 else g.read((t.V2 if j==3 else root)/f'runs/T{j-1}/G3/result.json')['state']
    b=t.originals()[j-1]
    def produce(last):
        calls=[]
        def fixed(part,base,schema):
            before,answer,_=trace[len(calls)]
            assert before.endswith(base) and payload(base)==payload(before)
            calls.append(part)
            return copy.deepcopy(last if len(calls)==len(trace) else answer)
        state=t.native('G3',b,parent,fixed)
        assert len(trace)==len(calls)
        return state
    prompt,ans,rawsha=trace[-1]
    st=produce(ans)
    new,report=match(ix,ans,prompt)
    alt=produce(new)
    assert set(report['seen'])=={z['id']for z in b['docs']}|set(st['reread'])
    assert st['archive']==alt['archive'] and st['events'][:-1]==alt['events'][:-1]
    out=dict(period=j,series=series,source_hash=t.sha(path/'result.json'),request=rawsha,
        seen=len(report['seen']),seen_via_equivalence=len(set(ix.aliases[u] for u in report['seen'] if u in ix.aliases)-set(report['seen'])),
        unchanged=st==alt,original_issue=record['issue'],actual_cost=record['total'],
        original_packet=t.cost(st['packet']),after=t.cost(alt['packet']),edits=report['edits'])
    if j<3:
        assert record['state']==st==alt and not report['edits'] and new==ans
        assert not st['fallback']
    else:
        assert (st['packet']==record['initial_packet'] and record['state']==produce(record['reselection'])
                and st['fallback']=='invalid selection' and record['issue']=='over_packet' and ans==record['first_selection'])
        assert len(trace)==1 and not ans['read'] and not st['requested']
        assert not alt['fallback'] and not alt['unknown'] and not alt['hold']
        assert len(report['edits'])==1 and len(alt['events'][-1]['items'])==len(ans['items'])
        expected=g.read(O/'identity.json')['steps']
        assert t.measure(alt['packet'])==expected['first_selection']['offline_substitution']
        assert 0<t.cost(alt['packet'])<=t.PACK
        repeated,rep=match(ix,record['reselection'],prompt)
        comparison=produce(repeated)
        assert t.measure(comparison['packet'])==expected['reselection']['offline_substitution']
        assert len(rep['edits'])==1
        out.update(reselection_offline_only=t.cost(comparison['packet']),new_packet=t.measure(alt['packet']),
            state_sha=t.h(alt),intended_groups=len(ans['items']),actual_ids=sorted(set().union(*(v.reference(x) for x in ans['items']))),
            original_selection_hash=t.h(ans),changed_selection_hash=t.h(new),seen_ids=report['seen'],parent_sha=t.h(parent))
    return out
def bench(data,idx):
    prompt=g.read(HOME/'maintain/request.json')['messages'][0]['content']
    ans=g.read(HOME/'result.json')['first_selection']
    records=visible(payload(prompt))
    def test(fn,n):
        fn()
        xs=[]
        for _ in range(n):
            start=time.perf_counter_ns();fn();xs.append((time.perf_counter_ns()-start)/1e6)
        return dict(repeats=n,median_ms=round(statistics.median(xs),6),max_ms=round(max(xs),6))
    return dict(index=test(lambda:Index.from_verified(data),20),resolve=test(lambda:idx.resolve(ans,records),100))
def run(save=False):
    if not __debug__:raise ValueError('assertions disabled')
    checks=signed()
    for cmd in ['oracle.py','guard.py']:
        subprocess.run([sys.executable,'-B',str(R/'audit'/cmd)],check=True,cwd=R)
    data=snapshots()
    idx=Index.from_verified(data)
    archive={x['id']:x for j,b,m,d in data for x in b['raw']+b['docs']}
    report=diagnostics(idx,archive)
    print(report,flush=True)
    trials=[]
    with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline')):
        for j in (1,2,3):
            for series in (['original','feedback'] if j<3 else ['T3']):
                r=rerun(j,series,Index.from_verified(data[:j]))
                trials.append(r)
                print(series,j,r['original_packet'],r['after'],r['seen'],r['unchanged'],flush=True)
    data_index=dict(stamps=dict(idx.seals),aliases=dict(idx.aliases),proof=dict(idx.proof))
    t.stable(R/'audit/index.json',data_index,save)
    out=dict(manifests=checks,gate=True,scope='same snapshot full-content only',
        offline_model_calls=0,checks=report,trials=trials,bytes_index=(R/'audit/index.json').stat().st_size,
        guard=t.sha(R/'audit/guard.json'),oracle=t.sha(R/'audit/oracle.json'))
    t.stable(R/'qualification.json',out,save)
    if save and not (R/'audit/benchmark.json').exists():g.put(R/'audit/benchmark.json',bench(data,idx))
    assert signed()==checks
    return out
if __name__=='__main__':
    run('--build' in sys.argv)
