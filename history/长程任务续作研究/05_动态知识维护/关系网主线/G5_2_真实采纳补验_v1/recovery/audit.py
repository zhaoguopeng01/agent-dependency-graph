"""Post-close reinspection. Imported only in a separate isolated process.
Use the inherited task, scoring, admissibility, publication and evidence checks.
"""
import os,sys,re,json
from pathlib import Path
from collections import Counter
from unittest.mock import patch
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import drive as run
from client import H,prior,get,write,sha,verify,normal,fp,digest
import totals,partial,observe as o,analyze52 as an,cutoff
PIN='4023ee564b7a93f83e1e84652405538428369a6b7a7302aa1f880754cfc494d3'
def interrupted():
    r=get(run.P/'A.json')
    assert run.previous_eligible(r) and r['arm']=='A' and len(r['failures'])==1 and not r['dynamic']
    assert ['funded.py',66] in r['failures'][0]['line']
    assert r['error_code']['httpConnectionFailed']['httpStatusCode']==422
    assert not r['reader']['commands']
    q,=r['requests'][r['main_from']:]
    c,=q['visible_output']['calls']
    assert (c['name'],c['namespace'])==('search','memories')
    assert 'done' not in q and 'actions' not in q
    assert all(v.get('id')!=c['call_id'] for v in r['rpc'])
    x=json.loads(c['arguments'])['path']
    assert normal(x)=='/research/isolated/ch/memories/MEMORY.md'
    assert q['billing_id']==1 and q['usage']['input_tokens']==6648
    assert r['isolation']['deny_user_read'] and r['isolation']['binary']==get(H/'build/build.json')['binaries']['original']['sha256']
    assert all(v['code']==0 for v in r['exits'])
    return dict(interrupted=True,before_native_execution=True,model_result='completed',local_http=422,
        request='memories.search',location=normal(x),formal_submissions=0,formal_score=None,
        account=an.account(run.OLD3,{'A':r})['A'],raw=sha(run.P/'A.json'))
def recheck_start(d,arm,books):
    start=get(d/'start.json')
    assert start==dict(arm=arm,real=True,state=run.accumulated([run.OLD3,*books]),
             labels=[b.parent.name for b in books],hashes=[sha(b) for b in books],
             script=sha(R/'drive.py'),client=sha(R/'client.py'),pins=PIN)
    assert all(z['arm']==arm for z in run.listed(d/'budget.jsonl'))
    assert start['state']['counts'][arm]<21
def pair(dirs):
    assert set(dirs)==set(run.LIVE.iterdir()) and len(dirs)==2
    docs={};pins={};books=[]
    profile=prior.initial()['report']
    expected=get(H/'proof/04/pair02/A.json')
    early=get(run.P/'A.json')
    for k,d in zip('AD',dirs,strict=True):
        recheck_start(d,k,books)
        books.append(d/'budget.jsonl')
        r=docs[k]=get(d/(k+'.json'))
        assert r['label']=='real-recovery-r2' and r['arm']==k and r['track']=='tag'
        assert r['history']['sha']==expected['history']['sha']==early['history']['sha']
        assert r['task']==expected['task']==early['task']
        assert r['cleanup']
        if k=='A':assert not r.get('stopped') and not r['failures']
        if k=='D':assert r.get('stopped') and len(r['failures'])==1
        assert r['isolation']['binary']==get(H/'build/build.json')['binaries'][r['variant']]['sha256']
        assert not any(t.get('billing_id') for t in r['requests'][:r['main_from']])
        assert r['history']['jobs']['jobs']==profile[k]['jobs']
        assert prior.score_facts_from(r)==prior.score_facts_from(expected)[:len(r['published'])]
        assert r['reader']['profile']==expected['reader']['profile']==early['reader']['profile']
        assert r['main_thread'] not in (expected['main_thread'],early['main_thread'])
        rows=r['requests'][r['main_from']:]
        paid=[q for q in rows if 'billing_id' in q]
        assert 0<len(paid)<=run.AUTH['remaining_at_approval'][k] and paid==rows[:len(paid)]
        assert rows[0]['common_hash']==profile[k]['common']==early['requests'][-1]['common_hash']
        assert len({v['metadata']['turn_id'] for v in rows})==1
        assert all(q['request']['nonmemory_tool_hash']==profile[k]['nonmemory'] and q['live_eligible_tools']==profile[k]['tools'] for q in rows)
        for row in paid:
            assert row['result_hash']==row['witness_items_hash']
            assert not set(row['request']['tools'])&{'goals','message_user','view_image','multi_agent_v1','multi_agent_v2'}
            assert all(c.get('namespace')!='goals' and c.get('name')!='add_ad_hoc_note' for c in row['actions'])
            assert row['metadata']['thread_id']==r['main_thread'] and not row['metadata']['compact']
            assert not row.get('parallel_submissions')
        pins[k]=sha(d/(k+'.json'))
        if k=='A':
            audit=get(d/'receipt.json')
            assert audit==dict(arm=k,readers=verify(r),simulated=False,source=pins[k],ledger=sha(books[-1]))
        else:assert not (d/'receipt.json').exists()
    a,b=docs.values()
    assert a['main_thread']!=b['main_thread']
    assert a['end']<b['start']
    assert a['task']==b['task'] and a['track']==b['track'] and a['origin']==b['origin']
    assert a['history']['sha']==b['history']['sha'] and a['history']['source']==b['history']['source']
    x=a['requests'][a['main_from']]; y=b['requests'][b['main_from']]
    assert x['common_hash']==y['common_hash'] and x['request']['nonmemory_tool_hash']==y['request']['nonmemory_tool_hash']
    publications=dict(A=len(a['published'])-1,D=len(b['published'])-1,
        full_match=prior.score_facts_from(a)==prior.score_facts_from(b) and len(b['published'])==6,
        completed=bool(a.get('submitted_all') and b.get('submitted_all')),
        A_submissions=len(a['records']),D_submissions=len(b['records']),same_nonmemory_start=True)
    assert all(len(r['published'])==min(2+len(r['records']),6) for r in (a,b))
    an.v.business(a,real=True)
    grades={'A':an.assessment(a)}
    examined={'A':o.detail(a,grades['A'])}
    grades['D'],examined['D']=partial.summarize(b)
    assert grades['A']['grader_sha']==grades['D']['grader_sha']
    return dict(publication=publications,record_pins=pins,assessment=grades,observations=examined)
def assess():
    run.check_previous()
    assert sha(R/'prelive.sha256')==PIN
    prior.match(R/'prelive.sha256')
    assert cutoff.incident()==get(H/'evidence/cutoff.json')
    stop=interrupted()
    dirs=[run.LIVE/t for t in ('runA1','runD1')]
    metering=totals.meter(dirs)
    trial=pair(dirs)
    return dict(cutoff='evidence/cutoff.json',pair03_initial=stop,pair03=trial,all_books=metering)
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in (['save'],['check'],['preview'])
    os.umask(0o077)
    result=assess()
    if sys.argv[1:]==['save']:write(R/'result.json',result)
    if sys.argv[1:]==['check']:assert get(R/'result.json')==result
    print(result['pair03']['publication'])
    for k in 'AD':
        print(k,result['pair03']['assessment'][k]['summary'],result['pair03']['observations'][k].get('methods',result['pair03']['observations'][k].get('sent_receipts')))
    print('all books',result['all_books']['totals'])

