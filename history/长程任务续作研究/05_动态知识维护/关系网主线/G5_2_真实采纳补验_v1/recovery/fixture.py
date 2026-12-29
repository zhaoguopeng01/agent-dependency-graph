"""Strictly offline: original attempted request is adapted only to a different
ephemeral test home. The model responses here are all scripted, never graded."""
import json
from unittest.mock import patch
from client import prior,H,sha,get
from host import say,call,shell,outs,js
def simulate(l,probe,ledger):
    assert l.label=='native-bench-r2'
    old=get(prior.D/'A.json')['requests'][-1]['visible_output']['calls'][0]
    actions=get(H/'proof/04/pair02/A.json')['records']
    seq=[]
    if not l.d:
        assert old['name']=='search' and old['namespace']=='memories'
        args=json.loads(old['arguments'])
        def memory(t,**kv):return call(t,kv,'memories')
        seq+=[['absolute-search'],[memory('search',**dict(args,path='MEMORY.md'))],
              ['absolute-read','absolute-list'],[memory('read',path='MEMORY.md'),memory('list')],
              [memory('read',path='no-such-item.md')]]
    seq+=[[shell('rg --files evidence')],[shell('cat evidence/actor.txt')]]
    for i,sub in enumerate(actions,1):
        if l.d and i>1:seq+=[[call('g_evidence',dict(op='open',path='prior-submission'))]]
        if l.d and i==4:seq+=[[call('g_evidence',dict(op='open',path='actor.txt'))]]
        seq+=[[call('read_public',dict(files=['*']))],[call('submit_revision',sub)]]
    seq+=[[say('End of offline test.')]]
    def bridge(fake,buf):
        assert fake is None
        batch=seq.pop(0)
        req=json.loads(buf)
        assert req['model']==prior.fee.MODEL and req['reasoning']['effort']=='medium'
        if not l.d:
            local=l.b.home/'memories'
            def build(z):
                if not isinstance(z,str):return z
                if z=='absolute-search':return memory('search',**dict(args,path=str(local/'MEMORY.md')))
                if z=='absolute-read':return memory('read',path=str(local/'MEMORY.md'))
                if z=='absolute-list':return memory('list',path=str(local))
                raise AssertionError
            batch=[build(z) for z in batch]
        return {},dict(id=f'resp_mock_{len(seq)}',model=prior.fee.MODEL,service_tier='default',status='completed',
                   usage=dict(input_tokens=10000,output_tokens=120,total_tokens=10120,input_tokens_details=dict(cached_tokens=2000),output_tokens_details=dict(reasoning_tokens=50)),output=batch)
    with patch.object(prior.fee,'send',side_effect=bridge),patch.object(prior.fee,'key',side_effect=AssertionError):
        prior.operate(l,'tag',prior.transport(None,probe,ledger),paid=True)
    assert not seq and l.r['records']==actions and l.r['submitted_all'] and l.r['cleanup']
    assert not l.r.get('failures')

