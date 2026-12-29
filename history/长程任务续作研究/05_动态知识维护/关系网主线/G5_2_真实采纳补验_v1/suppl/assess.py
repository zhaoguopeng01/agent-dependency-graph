"""Offline only. Keep earlier interruptions, simulated test streams and the new pair distinct."""
import sys,json,re,hashlib
from pathlib import Path
S=Path(__file__).resolve().parent
H=S.parent
sys.path[:0]=[str(H/'checks'),str(H/'lab'),str(H),str(S)]
import observe as o,analyze52 as an,cutoff,verify_results as old
from observe import get,sha,write
import fee,joint
from host import fp
BASE=H/'proof/04'
def check_tools(d,sim=False):
    probe=get(S/'offline/probe3.json')
    documents=[get(d/(k+'.json')) for k in 'AD']
    x,y=documents
    info=an.paired(x,y,real=True)
    report={}
    for k,r in zip('AD',documents):
        assert r['label']==('profile-r2-fixture' if sim else 'profile-r2-live')
        assert r['history']['sha']==get(BASE/'pair02/A.json')['history']['sha']
        assert r['isolation']['binary']==get(H/'build/build.json')['binaries'][r['variant']]['sha256']
        assert r['cleanup'] and not r.get('stopped') and not r['failures']
        assert not any(t.get('billing_id') for t in r['requests'][:r['main_from']])
        rows=r['requests'][r['main_from']:]
        assert 0<len(rows)<=21
        priors=probe['report'][k]
        assert rows[0]['common_hash']==priors['common']
        assert r['history']['jobs']['jobs']==priors['jobs']
        for row in rows:
            assert row['live_eligible_tools']==priors['tools']
            assert row['request']['nonmemory_tool_hash']==priors['nonmemory']
            assert not set(row['request']['tools'])&{'goals','message_user','view_image','multi_agent_v1','multi_agent_v2'}
            assert all(c.get('namespace')!='goals' and c.get('name')!='add_ad_hoc_note' for c in row['actions'])
        assert [m['manifest'] for m in r['published']]==[m['manifest'] for m in get(BASE/'pair02/A.json')['published'][:len(r['published'])]]
        report[k]=o.detail(r,info[k])
    status=get(d/'publications.json')
    assert status==dict(A=len(x['published'])-1,D=len(y['published'])-1,full_match=len(x['published'])==len(y['published'])==6,
             completed=x['submitted_all'] and y['submitted_all'])
    if sim:
        assert all(a['common_hash']==b['common_hash'] for a,b in zip(x['requests'][x['main_from']:],y['requests'][y['main_from']:],strict=True))
        assert x['records']==y['records'] and all(v['readers']['denied']==v['readers']['approved']==v['readers']['started']==1 for v in report.values())
        assert get(d/'fixture.json')['simulated'] and get(d/'fixture.json')['real_calls']==0
    assert x['reader']['profile']==y['reader']['profile']
    return {'assessment':info,'observations':report,'publication':status,'data':{k:sha(d/(k+'.json')) for k in 'AD'}}
def check_cost(d):
    prev=cutoff.incident()['account']
    a={k:get(d/(k+'.json')) for k in 'AD'}
    book=d/'budget.jsonl'
    add=an.account(book,a)
    assert add['fee']['unresolved']==0
    rows=[json.loads(v) for v in book.read_text().splitlines()]
    oldrows=[json.loads(v) for v in (BASE/'budget.jsonl').read_text().splitlines()]
    assert len(rows)==2*add['fee']['attempts'] and len(oldrows)==36
    start=prev['fee']['total']
    assert start==67622550
    seen={x['response'] for x in oldrows if 'response' in x}
    new={'A':0,'D':0};spent={'A':0,'D':0};peak=0;D=False
    for j,(take,finish) in enumerate(zip(rows[::2],rows[1::2]),1):
        assert take['event']=='reserve' and finish['event']=='finish'
        assert take['id']==finish['id']==j and take['arm']==finish['arm']
        assert take['utc']>=oldrows[-1]['utc'] and finish['utc']>=take['utc']
        if j>1:assert rows[2*j-3]['utc']<=take['utc']
        arm=take['arm']
        if arm=='D':D=True
        assert not D or arm=='D'
        assert take['index']==finish['index']==new[arm]<21
        assert finish['response'] not in seen
        seen.add(finish['response'])
        assert take['max']==(take['bytes']+32768)*750+3072*4500
        assert spent[arm]+take['max']<=1439073450
        assert spent[arm]+take['max']+prev['fee']['arms'][arm]<=1500000000
        peak=max(peak,start+sum(spent.values())+take['max'])
        assert peak<=3000000000
        u=finish['usage']
        bill=750*u['input_tokens']-675*u['input_tokens_details']['cached_tokens']+4500*u['output_tokens']
        assert 0<=bill==finish['charge']<=take['max']
        spent[arm]+=bill;new[arm]+=1
    assert spent==add['fee']['arms'] and sum(spent.values())==add['confirmed_nanoUSD']
    return {'prior':prev,'new':add,'total_nanoUSD':sum(spent.values())+start,'peak_with_reservation':peak,'new_attempts':new,
        'all_paid_attempts':add['fee']['attempts']+prev['fee']['attempts'],'remaining_nanoUSD':3000000000-start-sum(spent.values())}
def offline():
    prev=cutoff.incident()
    assert get(H/'evidence/cutoff.json')==prev
    assert sha(S/'cutoff.sha256')=='dd16f229ebb1e7d601911e4c21d16f455949785fb6288b94d50c12b869be6bd8'
    old.manifest(S/'cutoff.sha256',H)
    old.manifest(H/'proof/06/paid-freeze.sha256',H)
    recheck=check_tools(S/'offline/simulated1',sim=True)
    replay=get(S/'offline/shadow1.json')
    assert replay['model_calls']==0 and replay['real_A_submissions']==sha(BASE/'pair02/A.json')
    assert replay['source']==sha(S/'shadow.py')
    src=replay['raw']
    assert src['records']==get(BASE/'pair02/A.json')['records']
    assert src['cleanup'] and src['submitted_all'] and not src['failures'] and not any(z.get('billing_id') for z in src['requests'])
    assert [m['manifest'] for m in src['published']]==[m['manifest'] for m in get(BASE/'pair02/A.json')['published']]
    details=o.detail(src,an.assessment(src))
    assert [z['prior_state'] for z in details['periods']]==[None,'verified','review','review','review']
    assert [z['reusable'] for z in replay['review']]==[True,False,False,False]
    assert replay['admitted']==[True,True,True,False,True]
    assert all(not any(c['active_files_without_direct_read'] for c in r['periods']) for r in [details])
    assert any(x.get('absence')=='confirmed by G opening' and x['phase']==4 for x in details['visible_calls'])
    return {'account_prior_nanoUSD':prev['account']['confirmed_nanoUSD'],'complete_pair02':False,
        'simulated_requests':[recheck['assessment'][k]['overhead']['foreground'] for k in 'AD'],
        'matched_control':recheck['publication'],'prior_opened_in_replay':[z['reusable'] for z in replay['review']],
        'replay_no_purchases':True}
def allchecks():
    out=offline()
    d=S/'pair03'
    if not d.exists():return out
    assert (S/'approved.json').exists()
    old.manifest(S/'prelive.sha256',H)
    result=check_tools(d)
    result['account']=check_cost(d)
    assert result['account']['all_paid_attempts']<=60
    out.update(new_pair=result)
    return out
if __name__=='__main__':
    assert __debug__
    result=allchecks()
    if sys.argv[1:]==['save']:write(S/'outcome.json',result)
    if sys.argv[1:]==['check']:assert result==get(S/'outcome.json')
    print({k:v for k,v in result.items() if k!='new_pair'})
    if 'new_pair' in result:
        q=result['new_pair'];print(q['publication'],q['account']['total_nanoUSD'])
        for k in 'AD':print(k,q['assessment'][k]['summary'],q['observations'][k]['methods'])

