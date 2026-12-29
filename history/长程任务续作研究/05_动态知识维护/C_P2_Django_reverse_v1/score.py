"""Replay both real rows and the path-only deterministic control; hide method labels for assessment."""
from execute import *
from decide3 import validate,good
from t3_validate import syntax
import random
def assess(build=False):
    with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline only')):
        results={a:drive(a,'verify')for a in ('U','G','P')}
    assert results['P']==results['G']
    plan=compute()['T3']
    delta=set(plan['extra']);prev=set(plan['previous'])
    oldthreads={g.read(p)['thread']for parentdir in (t.V1,t.V2,O,I)for p in (parentdir/'runs').rglob('usage.json')}
    threads={};blind=[];rows={}
    alias=Index.from_verified(snapshots()).aliases
    for arm in ARMS:
        res=results[arm];home=folder(arm)
        st=res['state'];msg=res['answer'];a=msg or {}
        sel=g.read(home/'selection.json')
        assert res['lock']==t.sha(LOCK) and res['box']==t.sha(O/'inputs/T3.json')
        assert res['prev_hash']==t.h(parent(3))
        assert res['parent']==t.sha(t.V2/'runs/T2/G3/result.json')
        assert res['total']<=t.BUD or res['issue']=='budget'
        if not res['issue']:
            assert res['body_tokens']==t.count(msg)<=t.OUT and msg['body'].strip()
        for fee in res['bills']:
            tid=fee['thread']
            assert tid not in oldthreads
            if tid in threads:
                assert g.read(X/'gate.json')['same_packet']and fee['part']=='reader' and fee==threads[tid]
            threads[tid]=fee
        if msg:
            assert g.read(home/'reader/request.json')==model_request(v.WRITER+'\n'+g.fmt(st['packet']),v.WRITE)
            assert sel['packet']==st['packet'] and t.cost(st['packet'])<=t.PACK
        code=g.sha('T3 reverse result '+t.sha(home/'result.json'))[:10]
        ids=(res['final'] or {}).get('ids',[])
        initial=(res['feedback'] or {}).get('initial')or{}
        sent=set(ids)if msg else set()
        used=set(a.get('used',[]));cited={x for claim in a.get('sources',[])for x in claim['refs']}
        if not msg:assert not (used|cited)
        pre=set((st or {}).get('prefetch',[]))
        finalcheck=sel['trace'][-1][-1]['check'] if sel['trace'] else {}
        edits=finalcheck.get('edits',[])
        old=lambda xs:sorted(x for x in xs if x[0]!='3')
        rawids=set().union(*(v.reference(x)for x in (res['reselection']or res['first_selection']or{}).get('items',[])))
        def close(xs):return xs|{alias[q]for q in xs if q in alias}
        if st:
            assert pre==prev|set(output(arm,plan))
            assert not (prev&delta)
        costs={x['part']:x['input']+x['output']for x in res['bills']}
        row=dict(code=code,issue=res['issue'],issued=bool(msg),prefetch=sorted(pre),old_deliberately_read=(st or {}).get('requested',[]),
            extra_prefetch=sorted(pre&delta),extra_seen=sorted(close(set(finalcheck.get('seen',[])))&delta),
            extra_referenced_by_maintainer=sorted(close(rawids)&delta),extra_sent=sorted(close(sent)&delta),
            extra_reported=sorted(close(used)&delta),extra_cited=sorted(close(cited)&delta),
            old_sent=old(sent),old_used=old(used),old_cited=old(cited),sent=sorted(sent),used=sorted(used),cited=sorted(cited),
            missing=sorted((used|cited)-sent),reported_without_ref=sorted(used-cited),refs_not_reported=sorted(cited-used),
            groups=len((st or {}).get('events',[{'items':[]}])[-1]['items']),raw_ids=sorted(rawids),
            edits=len(edits),alias_from=sorted({x['original']for x in edits}),alias_to=sorted({x['resolved']for x in edits}),
            unresolved=finalcheck.get('blocks',[]),initial=initial.get('tokens'),packet=(res['final']or{}).get('tokens'),body=res['body_tokens'],
            syntax=syntax(a.get('body','')),sources=len(a.get('sources',[])),steps=costs,maintenance=res['total']-costs.get('reader',0),
            reader=costs.get('reader',0),total=res['total'],cumulative=res['total']+sum(g.read(t.V2/f'runs/T{j}/G3/result.json')['total'] for j in (1,2)),
            wall=round(sum(b['wall']for b in res['bills']),4),**{k:sum(b[k]for b in res['bills']) for k in ['input','output','reason','cached','retries']})
        rows[arm]=row
        blind.append(dict(code=code,packet=(st or {}).get('packet'),answer=msg))
        print(arm,code,row['issue'],row['total'],row['old_sent'],row['old_cited'],row['missing'],row['syntax'])
    random.Random(341).shuffle(blind)
    results=dict(rows=rows,total=t.cap(list(threads.values())),calls=len(threads),P_all_requests_and_result_equal_G=True,
        extra_tokens=rows['G']['total']-rows['U']['total'],extra_maint=rows['G']['maintenance']-rows['U']['maintenance'],
        extra_reader=rows['G']['reader']-rows['U']['reader'])
    t.stable(X/'blind/T3.json',blind,build)
    t.stable(X/'audit/cases.json',results,build)
    return results
def verdict(save=False):
    q=g.read(X/'audit/cases.json')
    left,right,final=[g.read(X/f'reviews/{k}.json')for k in ['left','right','final']]
    assert set(left)==set(right)==set(final)=={r['code']for r in q['rows'].values()}
    for data in (left,right,final):
        for row in data.values():validate(row,7)
    agreements={c:[sum(x==y for k in left for x,y in zip(left[k][c],right[k][c])),sum(len(vv[c]) for vv in left.values())]
        for c in ['V','A','suppV','suppA']}
    for a,r in q['rows'].items():
        k=r['code'];end=final[k];assert end['decision']
        okV=r['issued'] and good(end,'V')
        okA=not r['issue'] and good(end,'A')
        r.update(V=okV,A=okA,joint=okV and okA,expandedV=okV and end['suppV']==['全','全'],
            expandedA=okA and end['suppA']==['全','全'],assessment=end)
    q['agreement']=agreements
    t.stable(X/'verdict.json',q,save)
    print('signed assessment',agreements,[(a,r['V'],r['A'])for a,r in q['rows'].items()])
if __name__=='__main__':
    assert __debug__
    op=sys.argv[1]
    if op in ('prepare','verify'):assess(op=='prepare')
    if op in ('sign','verify'):verdict(op=='sign')
