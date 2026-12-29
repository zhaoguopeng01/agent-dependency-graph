"""Single paired diagnostic. Reuse only a byte-identical first maintenance step, pay its full bill, call only the original writer."""
import shutil,hashlib
from check import *
LOCK=R/'lock.json'
RUN=R/'runs'
ARM=RUN/'T3/G3'
def pins():
    held=['equivalence.py','check.py','protocol.md','branch.py','qualification.json','judge.py',
          'audit/index.json','audit/benchmark.json','audit/oracle.py','audit/guard.py','audit/oracle.json','audit/guard.json']
    return dict(files={f:t.sha(R/f)for f in held},parents=signed(),model=t.ident(),limits=[t.BUD,t.PACK,t.OUT],
       parent=t.sha(PARENT),timing='after first selection before compilation',reader_calls=1,
       original_result=t.sha(HOME/'result.json'),input=t.sha(O/'inputs/T3.json'),rubric=t.sha(O/'hidden/grade.md'),
       previous_review=t.sha(O/'review.md'),original_request=t.sha(HOME/'maintain/request.json'))
def freeze():
    assert not LOCK.exists() and not ARM.exists()
    gate=g.read(R/'qualification.json')
    assert gate['gate'] and gate['checks']['pairs']['fp']==gate['checks']['pairs']['fn']==0
    assert [x['unchanged'] for x in gate['trials']]==[True]*4+[False]
    assert gate['trials'][-1]['after']<=t.PACK and gate['manifests']==signed()
    assert gate['guard']==t.sha(R/'audit/guard.json') and gate['oracle']==t.sha(R/'audit/oracle.json')
    # No historical score, reference manuscript, or prior writer output enters the new work directory.
    ARM.mkdir(parents=True)
    (R/'inputs').mkdir(exist_ok=True)
    shutil.copyfile(O/'inputs/T3.json',R/'inputs/T3.json')
    shutil.copytree(HOME/'maintain',ARM/'maintain')
    g.put(LOCK,dict(pins=pins(),utc=g.utc()))
    print('frozen',t.sha(LOCK),flush=True)
def branch(live=False,preview=False):
    assert __debug__ and not (preview and live)
    assert g.read(LOCK)['pins']==pins() and t.sha(O/'inputs/T3.json')==t.sha(R/'inputs/T3.json')
    for f in (HOME/'maintain').rglob('*'):
        if f.is_file():assert t.sha(f)==t.sha(ARM/f.relative_to(HOME))
    if live:
        assert not (ARM/'result.json').exists() and not (ARM/'reader').exists()
        assert (R/'preflight.json').is_file()
    q=g.read(R/'qualification.json')['trials'][-1]
    data=snapshots()
    ix=Index.from_verified(data)
    refs=g.read(HOME/'result.json')
    first=refs['bills'][0]
    parent=g.read(PARENT)['state']
    assert t.h(parent)==q['parent_sha'] and t.sha(PARENT)==refs['parent']
    assert refs['first_selection']['read']==[]
    native0=t.native;call0=v.call
    steps=[];lineage={}
    def native(arm,box,old,ask):
        assert arm=='G3' and old==parent and box==data[-1][1]
        def resolve_answer(part,base,schema):
            assert part=='maintain'
            choice=ask(part,base,schema)
            assert choice==refs['first_selection'] and t.h(choice)==q['original_selection_hash']
            # The G3 controller supplies original records in these fields; catalog rows do not qualify.
            full=g.read(ARM/'maintain/request.json')['messages'][0]['content']
            assert full.endswith(base) and payload(base)==payload(full)
            modified,info=match(ix,choice,full)
            assert info['edits']==q['edits'] and info['seen']==q['seen_ids']
            assert t.h(modified)==q['changed_selection_hash']
            lineage.update(report=info,raw=choice,canonical=modified)
            return modified
        st=native0(arm,box,old,resolve_answer)
        assert t.h(st)==q['state_sha'] and t.measure(st['packet'])==q['new_packet']
        assert st['events'][:-1]==parent['events'] and st['events'][-1]['items']==lineage['canonical']['items']
        assert not st['fallback'] and not st['hold'] and not st['unknown']
        assert st['archive']==refs['state']['archive'] and st['prefetch']==refs['state']['prefetch']
        assert set(q['new_packet']['ids'])<=set(q['seen_ids'])
        assert all(x in st['archive'] for x in st['packet']['docs'])
        assert t.cost(st['packet'])<=t.PACK
        lineage.update(packet=st['packet'])
        return st
    class Ready(Exception):pass
    def limited(folder,prompt,schema,active,bills):
        assert folder.parent==ARM and active==live
        if not steps:
            assert folder.name=='maintain' and not bills
            assert original(ARM,'maintain',prompt,schema)==q['request']
            text=call0(folder,prompt,schema,False,bills)
            assert bills==[first] and json.loads(text)==refs['first_selection']
            steps.append(folder.name)
            return text
        assert steps==['maintain'] and folder.name=='reader' and bills==[first]
        assert schema==v.WRITE and prompt==v.WRITER+'\n'+g.fmt(lineage['packet'])
        req=g.bridge.request('G',prompt,schema)
        assert req['model']==t.ident()['name'] and req['reasoning_effort']==t.ident()['effort']
        assert len(req['messages'])==1 and req['messages'][0]==dict(role='user',content=prompt)
        plan=dict(maintenance_bytes_equal=True,maintenance_cost=t.cap(bills),reader_hash=t.h(req),
                  estimated_input=t.count(prompt),remaining=t.BUD-t.cap(bills),
                  initial_packet=t.measure(lineage['packet']),lineage_sha=t.h(lineage),
                  parent=t.sha(PARENT),lock=t.sha(LOCK))
        t.stable(R/'preflight.json',plan,preview)
        t.stable(R/'audit/branch_proof.json',lineage,preview)
        assert plan['remaining']>plan['estimated_input']+t.OUT
        if preview:raise Ready
        steps.append(folder.name)
        return call0(folder,prompt,schema,active,bills)
    if live:g.install()
    marker=ARM/'begin.json'
    if preview and not marker.exists():g.put(marker,dict(utc=g.utc(),lock=t.sha(LOCK),parent=t.h(parent)))
    assert g.read(marker)['utc']>=g.read(LOCK)['utc']
    with patch.object(t,'ROOT',R),patch.object(t,'RUN',RUN),patch.object(t,'LOCK',LOCK),patch.object(t,'native',native),patch.object(v,'call',limited):
        try:result=t.step(3,'G3',live)
        except Ready:
            assert preview and steps==['maintain'] and not (ARM/'reader').exists()
            print('ready',g.read(R/'preflight.json')['initial_packet']['tokens'],flush=True)
            return
    assert steps==['maintain','reader'] and not preview
    assert result['parent']==t.sha(PARENT) and result['prev_hash']==t.h(parent)
    assert result['first_selection']==refs['first_selection'] and not result['feedback']['reselect']
    assert result['reselection'] is None and result['state']['packet']==lineage['packet']
    assert result['bills'][0]==first and result['total']==t.cap(result['bills'])
    assert len(result['bills'])==2 and result['bills'][-1]['request_sha256']==g.read(R/'preflight.json')['reader_hash']
    assert g.read(LOCK)['pins']==pins()
    return result
if __name__=='__main__':
    if not __debug__:raise ValueError('enable assertions')
    mode=sys.argv[1]
    assert mode in ['freeze','preview','live','verify']
    if mode=='freeze':freeze()
    if mode=='live':
        result=branch(live=True)
    else:
        with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline only')):
            result=branch(preview=mode in ('freeze','preview'))
    if result:print('result',result['issue'] or 'submitted',result['total'],result['body_tokens'])
