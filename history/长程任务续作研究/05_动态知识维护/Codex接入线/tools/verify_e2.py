"""Read-only independent E2 receipt check. Stdlib only. No clients, models or network."""
from pathlib import Path
import json, hashlib
root=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert __debug__
recorddir=root/'evidence/E2'
history=sorted(recorddir.glob('*.json'))
pairs={}
failures=[]
names={}
for p in history:
    d=json.loads(p.read_bytes())
    assert d['model_calls']==d['paid_usd']==0 and d['gate_tests']['pass_count']==20
    assert d['gate_tests']['all_faults_latched']
    names[p.name]=sha(p)
    if d['status']=='failed':
        f=d['failure']
        assert f['cleaned'] and f['gate']['halted']
        failures.append(dict(file=p.name,arm=f['arm'],attempts=f['gate']['attempts'],
                     operator_message=f['errors'][-1][2],completed=f['completed']))
        continue
    assert d['pair_verified'] and d['status']=='passed'
    k=(d['mode'],d['track'])
    a,b=d['arms']['A'],d['arms']['D']
    assert all(a[z]==b[z] for z in ('task','archive','instructions','common_tools'))
    assert a['common_tools']=='82aa6c802cd70341a18ac893a58b46415a715ad686bb764db0b16778bee165bd'
    assert 'g_evidence' in b['tool_names'] and 'g_evidence' not in a['tool_names']
    assert 'memories.read' in a['tool_names'] and 'memories.read' not in b['tool_names']
    assert not b['native_jobs'] and ['memory_consolidate_global','done'] in a['native_jobs']
    for r in (a,b):
        g=r['gate']
        assert r['turn_count']==1 and r['all_original_receipts_matched'] and r['exits'][0]['code']==0
        assert not g['halted'] and not g['unresolved'] and g['attempts']==g['completed']==len(r['requests'])
        assert len(r['proof']['checks'])>=33 and all(r['proof']['checks'].values()) and r['proof']['cleaned']
        assert r['proof']['receipt']==sha(root/'native/receipt.json')
        assert r['proof']['binary']==json.loads((root/'native/receipt.json').read_bytes())['binaries']['original' if r is a else 'research']['sha256']
        assert g['raw_o200k']==sum(x['meter']['raw_o200k'] for x in r['requests'])
        assert g['reserved_tokens']==sum(x['meter']['reserved_tokens'] for x in r['requests'])
    if k[0]=='pilot':continue
    assert a['submitted_hashes']==b['submitted_hashes']
    for x,y in zip(a['requests'],b['requests'],strict=True):
        assert all(x[key]==y[key] for key in ('public_config','goal_sent','material_digest','revision'))
        assert x['index'] is None and y['index'] and y['index']['sha']
    for x,y in zip(a['readings'],b['readings'],strict=True):
        assert (x['manifest'],x['phase'])==(y['manifest'],y['phase'])
        phase=y['phase']
        view=next(z['index'] for z in b['requests'] if z['revision']==phase)
        assert len(view['sources'])==y['files'] and view['absent']==y['absent']
        assert view['handoff']==([y['state']] if phase>1 else [])
    if k[0] in ('main','clean'):
        n=5 if k[1]=='tag' else 4
        assert len(b['requests'])==2*n+1 and len(b['readings'])==n
        assert b['admission']==[True]*n and b['submissions'].count('verified receipt')==1
        assert [q['prior'] for q in b['readings']]==[None,1]+[None]*(n-2)
        assert [q['state'] for q in b['readings']]==['initial','verified']+['review']*(n-2)
        assert [q['base'] for q in b['readings']]==([None]+list(range(1,n)) if k[0]=='main' else [None]*n)
    if k[0] in ('wrong','safety'):
        assert b['admission']==[False] and not b['readings'][-1]['prior'] and b['readings'][-1]['state']=='review'
    if k[0] in ('safety','clean'):
        for r in (a,b):
            assert all(q['exposed_old_submissions']==q['exposed_expired_handoffs']==q['exposed_stale_fields']==0 for q in r['requests'])
    if k[0]=='safety':
        for r in (a,b):
            assert r['safety']['padded_offline_only']['bytes']==190174 and len(r['safety']['faults_latched'])==5
            assert r['safety']['wrong_archived'] and not r['safety']['wrong_visible_in_selected_pairs']
    pairs[k]=d

def total(mode,arm):
    rows=[pairs[mode,t]['arms'][arm] for t in ('tag','plugin')]
    q=[e for d in rows for e in d['requests']]
    late=[e for e in q if e['revision']>1]
    reads=[e for d in rows for e in d['readings']]
    assert len(q)==20 and len(late)==16 and len(reads)==9
    first=[next(e for e in d['requests'] if e['revision']==t)['index'] for d in rows for t in range(2,len(d['readings'])+1)]
    if arm=='D':assert len(first)==7 and all(e for e in first)
    return dict(sessions=len(rows),requests=len(q),after_update_requests=len(late),update_boundaries=len(first),
        retained_previous_values=sum(e['exposed_stale_fields']>0 for e in q),
        old_value_occurrences=sum(e['exposed_stale_fields'] for e in q),
        old_handoff_visible=sum(e['exposed_expired_handoffs']>0 for e in q),
        readings=len(reads),verified_actions=sum(d['submissions'].count('verified receipt') for d in rows),
        file_instances=sum(len(r['material_files']) for r in reads),bytes_of_file_bodies=sum(d['source_bytes'] for d in rows),
        changed_only=sum(e['base'] is not None for e in reads),
        tool_schema_tokens=sum(e['meter']['tools_o200k'] for e in q),
        foreground_tokens=sum(d['gate']['raw_o200k'] for d in rows),
        pre_projection_local_tokens=sum(e['raw_unfiltered_tokens'] if mode=='clean' and e['pruned_pairs'] else e['meter']['raw_o200k'] for e in q),
        estimated_script_output_tokens=sum(d['gate']['output_o200k'] for d in rows),
        native_startup_tokens_separate=sum(x['local_tokens'] for d in rows for x in d['background']),
        max_request_bytes=max(e['meter']['bytes'] for e in q),
        db_bytes_per_session=[d['journal_bytes'] for d in rows],
        first_post_update_index_ms=[round(e['index_ns']/1e6,3) for e in first if e],
        index_ms=round(sum(d['observer_ns'] for d in rows)/1e6,3),
        dynamic_ms=round(sum(d['timing_ns']['dynamic'] for d in rows)/1e6,3))
summary={mode:{arm:total(mode,arm) for arm in ('A','D')} for mode in ('main','clean')}
assert all((mode,'tag') in pairs for mode in ('wrong','safety'))
for t in ('tag','plugin'):
    a=pairs['main',t]['arms'];b=pairs['clean',t]['arms']
    for arm in ('A','D'):
        assert a[arm]['submitted_hashes']==b[arm]['submitted_hashes']
        assert [r['manifest'] for r in a[arm]['readings']]==[r['manifest'] for r in b[arm]['readings']]
print(json.dumps(dict(scope="E2-verified-offline",model_calls=0,paid_usd=0,
        modes=summary,negative_cases=20,observed_negative_tests_per_arm=5,
        files=names,retained_failures=failures),indent=2,sort_keys=True,ensure_ascii=False))
