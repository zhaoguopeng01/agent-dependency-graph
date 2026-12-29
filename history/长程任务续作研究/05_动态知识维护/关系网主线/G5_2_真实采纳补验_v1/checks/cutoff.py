"""Frozen result for pair02. Never reclassify a transport stop as a model answer."""
from pathlib import Path
import sys,json,hashlib,os
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'checks'),str(H/'lab'),str(H)]
import observe as o,analyze52 as an
from host import normal,js
from batch import sha
def incident():
    a,d=[o.get(o.PAIR/f'{k}.json') for k in 'AD']
    assert 'stopped' not in a and a['submitted_all'] and d.get('stopped') and not d['records']
    charges=an.account(H/'proof/04/budget.jsonl',{'A':a,'D':d},with_interruption=True)
    assert charges['confirmed_nanoUSD']==67622550 and charges['fee']['unresolved']==0
    assert charges['fee']['attempts']==18
    an.v.business(a,real=True)
    aout=an.assessment(a)
    audit=o.detail(a,aout)
    assert d['track']=='tag' and a['track']=='tag' and a['task']==d['task'] and a['origin']==d['origin']
    assert all(x['cleanup'] and all(z['code']==0 for z in x['exits']) for x in [a,d])
    assert a['reader']['profile']==d['reader']['profile']
    assert all(a['history'][k]==d['history'][k] for k in ['source','sha'])
    assert a['history']['extraction']==1 and d['history']['extraction']==0
    assert d['supplement']['running_channel']=='LinkedChannel'
    assert [r['manifest'] for r in d['published']]==[r['manifest'] for r in a['published'][:2]]
    assert d['isolation']['binary']==o.get(H/'build/build.json')['binaries']['research']['sha256']
    assert d['isolation']['deny_native_dir'] and d['isolation']['deny_user_read']
    start=a['requests'][a['main_from']]
    first,=d['requests'][d['main_from']:]
    assert first['common_hash']==start['common_hash']
    assert first['request']['nonmemory_tool_hash']==start['request']['nonmemory_tool_hash']
    assert 'goals' in start['request']['tools'] and 'goals' in first['request']['tools']
    assert a['history']['jobs']['jobs']==[['memory_consolidate_global','done'],['memory_stage1','done']] and d['history']['jobs']['jobs']==[]
    assert first['billing_id']==18 and first['phase']==1
    calls=first['visible_output']['calls']
    assert [(c['namespace'],c['name']) for c in calls]==[('goals','get_goal'),('goals','create_goal')]
    assert not d['dynamic'] and not d['reader']['commands'] and 'actions' not in first and 'done' not in first
    assert ['funded.py',73] in d['failures'][0]['line'] and d['failures'][0]['stage']=='receiver'
    assert d['error_code']['httpConnectionFailed']['httpStatusCode']==422
    assert all(not any(e['id']==c['call_id'] for e in d['rpc']) for c in calls)
    assert all(k['code']==0 for v in (a,d) for k in v['exits'])
    return dict(sample='pair02',paired=False,account=charges,same_start=True,common_releases=2,
                A=dict(score=aout,observed=audit),D=dict(submitted=0,official_score=None,technical_stop='local controller rejected displayed namespace',tools=[c['name'] for c in calls],
                              executed=False,model_response='completed',local_http=422),
                closed={k:sha(o.PAIR/f'{k}.json') for k in 'AD'})
if __name__=='__main__':
    assert __debug__
    os.umask(0o077)
    v=incident()
    if sys.argv[1:]==['save']:o.write(o.E/'cutoff.json',v)
    else:assert o.get(o.E/'cutoff.json')==v
    print('pair02',v['A']['score']['summary'],v['D'],v['account']['fee'])

