"""Actual local dispatcher -> graph -> current view -> intact shared simulated receiver."""
import sys,os
from pathlib import Path
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H),str(H/'tests')]
from inherit53 import ROOT,SUP,save,read,sha,VERSION
from fixtures53 import history,public,HIST,PUBLIC_RULES,fp
from entry53 import OfflinePair,TOOL,wire_tool,HANDOFF
from harness53 import merge
from host import js,digest,outs,views
from transport import _legacy as old
from transport.controller53 import witness

def lane():
    originals={c['name']:c['raw'] for c in history() if c['name'] in ['runA1','runD1']}
    assert len(originals['runD1'])==4
    trace=[];known=None
    with OfflinePair('tag') as pair:
        a,d=pair.arms.values()
        assert a.public==d.public and ('g_evidence' not in a.hooks)
        assert d.hooks['g_evidence'][0]==TOOL
        test_public=a.public
        for i in range(1,6):
            pair.equal()
            reports={}
            for k,l in pair.arms.items():
                assert l.jobs['visible']==public('tag',i)
                before=l.receive(pair.ctl)
                request=l.requests[-1][0]
                if i==1:
                    assert PUBLIC_RULES['tag'] not in js(request)
                    assert (HANDOFF in js(request))==(k=='A')
                    if l.d:assert l.r['journals'][0]['record'] in views(request)[0]
                if l.d:
                    assert request['tools'][-1]==wire_tool(TOOL) and len(views(request))==1
                    v=l.dispatch('g_evidence',{'op':'next'})
                    known=merge(v,known)
                    assert v['base']==(i-1 or None)
                    assert v['state']==['initial','verified','review','review','review'][i-1]
                    assert ('prior' in v)==(i==2)
                else:
                    assert request['tools'][2]['name']=='memories' and not views(request)
                    v=l.dispatch('read_public',{'files':['*']})
                    assert v['material']==public('tag',i)
                received=l.receive(pair.ctl,target=190_174 if i==5 else None)
                obj=l.requests[-1][0];event=l.r['dynamic'][-1]
                assert outs(obj)[event['id']]==js(event['result'])==js(v)
                assert obj['input'][3:-1]==l.tape
                assert received['wire_sha']==digest(old.payload(obj))
                assert received['receipt_count']==2*i-1
                if i<5:
                    raw=originals['runD1' if l.d else 'runA1'][i-1]
                    result=l.dispatch('submit_revision',raw)
                    assert result=={'received':i,'next_revision':i+1}
                reports[k]=dict(snapshot=fp(l.r['published'][i]['manifest']),first=before['bytes'],
                     incoming=received['bytes'],wire=received['wire_sha'],input=received['input_hash'],
                     tools=received['tools_hash'],items=received['item_count'],returns=received['receipt_count'],
                     output=fp(v),reserve=received['reserved_nanoUSD'])
            assert reports['A']['snapshot']==reports['D']['snapshot']
            assert known==(i,public('tag',i))
            trace.append(dict(revision=i,**reports))
        assert all(l.op.open==5 and len(l.op.subs)==4 for l in (a,d))
        assert a.op.subs==originals['runA1'][:4] and d.op.subs==originals['runD1']
        assert all(z['accepted'] for z in d.r['admissions']) and len(d.r['admissions'])==4
        assert trace[-1]['A']['incoming']==trace[-1]['D']['incoming']==190_174
        assert trace[-1]['A']['reserve']==trace[-1]['D']['reserve']==181030500
        assert trace[-1]['D']['wire']!=read(SUP/'recovery/live/runD1/D.json')['requests'][-1]['forward']['wire_sha']
        totals=pair.ctl.snapshot()
        assert totals['attempts']==20 and not totals['halted'] and not totals['unresolved']
        # No entry point for a personal API, native CLI or mutating policy.
        return dict(version=VERSION,offline=True,real_model_calls=0,actual_cost=0,simulated_ledger=totals,
             official_records_changed=False,fifth_submission_generated=False,old_records_used_per_arm=4,
             common_dispatch_descriptors=test_public,trace=trace)

def reject():
    from transport._meter import Blocked
    with OfflinePair('tag') as pair:
        a,d=pair.arms.values()
        left=pair.ctl.snapshot()
        for arm,inv in (('D',a),('A',d)):
            obj=inv._object()
            try:pair.ctl.invoke(arm,0,obj,witness(obj))
            except Blocked:pass
            else:raise AssertionError('foreign arm')
        d.jobs['inventory']={}
        try:pair.equal()
        except ValueError:pass
        else:raise AssertionError('unequal')
        assert left==pair.ctl.snapshot()
    return ['A-as-D','D-as-A','unequal-manifest']
if __name__=='__main__':
    res=lane();res['refused']=reject()
    p=H/'evidence/batch3.json'
    if sys.argv[1:]==['--record']:save(p,res)
    if p.exists():assert read(p)==res
    print('Batch 3',res['simulated_ledger']['attempts'],res['trace'][-1]['D']['incoming'],res['refused'])

