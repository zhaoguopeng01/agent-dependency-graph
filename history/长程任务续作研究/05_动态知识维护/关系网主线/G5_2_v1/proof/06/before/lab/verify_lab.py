"""Verify independent evidence at the final request boundary (never calls a model)."""
from pathlib import Path
import sys,json,hashlib,time,collections,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from batch import CASES,freeze,sha,HOME
from host import check,fp,hashb,digest,MODEL
from scenarios import typedview
from business import PARENT,frames,prompt,HIST,PUBLIC_RULES,HANDOFF
from watch52 import digest_map
base=HOME/'proof/03'
def get(p):return json.loads(p.read_bytes())
def verify_one(r):
    arm=r['arm'];d=arm=='D'
    isolation=r['isolation']
    assert r['cleanup'] and not r['failures'] and r['persistent'] and not any(x['ephemeral'] for x in r['persistent'])
    assert all(x['code']==0 for x in r['exits'])
    assert isolation['binary']==get(HOME/'build/build.json')['binaries'][r['variant']]['sha256']
    assert isolation['version']=='0.179.0' and isolation['deny_native_dir']==d
    for k in ['write_inside','deny_user_read','deny_symlink','deny_sibling_read','deny_sibling_write','deny_other_listener','deny_input_write']:assert isolation[k],k
    assert not any(k in isolation['clean_environment'] for k in ['OPENAI_API_KEY','CODEX_API_KEY','API_KEY'])
    assert ('CODEX_LAB_G52' in isolation['clean_environment'])==d
    assert r['requests']
    unexpected=[x for x in r['rpc'] if x['method'] in ('error','model/rerouted')]
    assert not unexpected,unexpected
    assert len({w['ticket_hash'] for w in r['feed']})==len(r['feed'])
    for row in r['requests']:
        x=row['request'];m=row['metadata']
        assert row['start']<=row['done'] and x['fields'] and 'web_search' not in x['tools']
        if m['request_kind']!='turn' or m.get('turn_trigger')=='memory_consolidation':
            assert not x['views']
        if x['views']:
            assert d and len(x['views'])==1 and 'memories' not in x['tools']
            a=[z for z in r['feed'] if z['thread']==m['thread_id'] and z['turn']==m['turn_id'] and
                  z['ns']<=row['start'] and (z['kind']!='normal' or typedview(z['snapshot'])==x['views'][0])]
            assert a,'uncorrelated view'
        if row.get('correlation'):
            z=next(k for k in r['feed'] if k['ticket_hash']==row['correlation'])
            assert z['thread']==m['thread_id'] and z['turn']==m['turn_id'] and z['ns']<=row['start']
            if z['kind']=='normal':
                assert z['end']<=row['start'] and [typedview(z['snapshot'])]==x['views']
            else:assert x['views'][0].startswith('G52/1 memory unavailable.')
        if m.get('turn_trigger')=='memory_consolidation':
            assert not d and not row.get('billing_id')
    assert all(e['call'] and e['thread'] for e in r.get('observations',[]))
    if 'archive_cost' in r:
        assert len(r['cold']) and len(r['storage'])
        assert all(z['counts'].get('writes',0)>=0 for z in r['storage'])
    if all('unexpected_errors' in e for e in r['exits']):
        assert all(e['boundary_denials']+e['unexpected_errors']==e['error_lines'] for e in r['exits'])
        if r['label'] in ('Aread','Aread2'):
            assert len(r['selection']['tool_calls'])==4 and sum(e['boundary_denials'] for e in r['exits'])==1
        else:assert not any(e['boundary_denials'] for e in r['exits'])
    return sum(x.get('unexpected_errors',x.get('error_lines',0)) for x in r['exits'])
def forward(q):
    o=q['request'];f=q['forward']
    assert f['instructions']==o['instructions'] and f['role_hash']==o['input_hash'] and f['tools_hash']==o['tool_hash']
    assert f['zapped']==['client_metadata','prompt_cache_key'] and f['added']==['max_output_tokens','service_tier']
    assert not f['stream'] and f['reasoning']==o['reasoning'] and f['reasoning']['effort']=='medium'
    assert f['tool_ids']==o['output_ids'] and f['count']==len(o['items'])
    assert q['role_hash']==o['input_hash'] and o['model']==MODEL and f['bytes']>25000
    assert set(o['transport_metadata_keys'])<=set('originator root_turn_id session_id thread_id turn_id x-codex-installation-id x-codex-turn-metadata x-codex-window-id'.split())
def business(r,*,real=False):
    d=r['arm']=='D'
    rows=r['requests'][r['main_from']:]
    assert r['task']==prompt(r['track']) and PUBLIC_RULES[r['track']] not in r['task']
    assert r['history']['sha']==fp(HANDOFF)
    assert r['origin']==sha(PARENT/'task.py')
    assert r['history']['jobs']['jobs']==([] if d else [['memory_consolidate_global','done'],['memory_stage1','done']])
    assert r['history']['extraction']==int(not d) and bool(r['mem_rpc'][-1]['null'])==d
    assert r['persistent'][-1]['thread']==r['main_thread']
    original={HIST:PUBLIC_RULES[r['track']]+'\n'}
    data=frames(r['track'])
    assert len(r['published'])==min(2+len(r['records']),1+len(data))
    for i,publication in enumerate(r['published']):
        current={} if not i else {k:v for k,v in data[i-1].items() if v is not None}
        assert publication['phase']==i and publication['manifest']==digest_map({**original,**current})
    for q in rows:
        forward(q)
        assert q['metadata']['thread_id']==r['main_thread'] and bool(q.get('billing_id'))==real
        o=q['request'];tools=o['tools']
        assert ('g_evidence' in tools)==d and ('memories' in tools)!=d and bool(o['views'])==d
        assert {'exec_command','write_stdin','read_public','submit_revision'}<=set(tools)
        assert any(x['role']=='developer' and x['size']>10000 for x in o['items'])
        assert q['phase'] is None or r['published'][q['phase']]['when']<=q['start']
    commits=[c for c in r['dynamic'] if c['tool']=='submit_revision' and c['ok']]
    assert [q['args'] for q in commits]==r['records']
    assert all(x['concurrent']==1 and x['issued']==i and x['thread']==r['main_thread']
               for i,x in enumerate(commits,1))
    assert all(x['n']!=1 or x['issued']!=x['now'] for x in r.get('uncommitted',[]))
    assert r['writers']==[dict(thread=r['main_thread'],goal=fp(r['task']),phase=1)]
    assert [z['hash'] for z in r['action_log']]==[fp(v) for v in r['records']]
    for i,record in enumerate(commits,1):
        assert set(record['result'])==({'received','next_revision'} if i<len(data) else {'received','complete'})
    if d:
        assert len(r['admissions'])==len(r['records'])
        for i,(item,raw) in enumerate(zip(r['admissions'],r['records'],strict=True),1):
            assert item['raw']==raw and item['hash']==fp(raw) and item['phase']==i
            assert item['consumed']==({k:raw[k] for k in ['action','songCount']} if item['accepted'] else None)
            if i in (3,5) and r['track']=='tag':assert 'counts.txt' in item['inputs']
            if i==4 and r['track']=='tag':assert item['inputs']==['@absence/actor.txt']
            if not item['accepted'] and i<len(r['next_consumer']):assert not r['next_consumer'][i]['usable']
        # Match the actual privileged pointer, not merely a computed set of
        # applicable names in the validator. Full record text remains in tools.
        for k,row in enumerate(rows):
            z=next(a for a in r['feed'] if a['ticket_hash']==row['correlation'])
            log=next(a for a in r['intake'] if a['thread']==z['thread'] and z['ns']<=a['when']<=z['end'])
            assert log['phase']==(row['phase'] or len(data))
            assert all(p['id']+'@'+p['rev'] in row['request']['views'][0] for p in log['catalog'][:32])
            prior=[p for p in log['catalog'] if p['kind']=='handoff']
            if row['phase'] and row['phase']>1:
                assert len(prior)==1 and prior[0]['origin']==row['phase']-1
                assert (prior[0]['state']=='verified')==r['next_consumer'][row['phase']-1]['usable']
            else:assert not prior
            if row['phase']:
                needed=next(e for e in r['registered'] if e['phase']==row['phase'])['sources']
                actual={e['path'] for e in log['catalog'][:32] if e['kind'] in ('source','absence')}
                assert {v.removeprefix('@absence/') for v in needed}<=actual
                if r['track']=='tag' and row['phase']==4:assert any(e['kind']=='absence' and e['path']=='actor.txt' for e in log['catalog'][:32])
        assert len(r['fresh_interpreter'])==2
        assert all(h['root'] for h in r['storage'])
        assert r['journals'][0]['record'] in rows[0]['request']['views'][0]
    else:assert not r['feed']
    if not real:
        name='run1_d' if r['track']=='plugin' else 'run2_d'
        raw=get(PARENT/'records'/(name+'.json'))
        expected=[e['args'] for e in raw['actions'] if e['tool']=='submit_revision']
        assert r['records']==expected and r['submitted_all'] and len(rows)==len(expected)*2+2
        if d:
            flags=[z['accepted'] for z in r['admissions']]
            assert flags==([False,False,True,True,True] if r['track']=='tag' else [True]*4)
            if r['track']=='plugin':assert r['next_consumer'][1]['usable']
    return rows
def verify_extend(groups):
    r=groups['Dcontinuity'];comp=r['compaction']
    assert comp['obsolete_summary_visible'] and comp['correct_original_via_tool'] and not comp['stale_pointer']
    assert comp['latest_rev'] in r['requests'][comp['first_after']]['request']['views'][0]
    assert r['scope_check']['pre'] not in r['requests'][comp['first_after']]['request']['views'][0]
    rows=groups['Dalternatives']['edits']
    assert rows[1]['anchors'][0]['kind']=='draft' and rows[1]['anchors'][0]['source']==rows[0]['head']
    assert rows[1]['anchors'][0]['spans']==[[1,1]]
    for k in ('Abatches','Dbatches'):
        r=groups[k]
        assert len(r['uncommitted'])==3 and len(r['published'])==2 and len(r['records'])==1
        assert [x['phase'] for x in r['reads']]==[1,1,1,2,2,2]
        identity=r['personal']
        assert identity['original']!=identity['other']
        for key,who,raw in [('prior','original',r['records']),('later','other',[])]:
            ev=next(v for v in r['dynamic'] if v['id']==identity[key])
            assert ev['thread']==identity[who] and not ev['result']['approved']
            assert ev['result']['material']['previous_submissions']==raw
        z=[x for x in r['dynamic'] if x['tool']=='submit_revision']
        assert [x['ok'] for x in z]==[False,False,False,True]
        assert all(x['issued']==1 for x in z)
    for k,values in (('Drelay',[True,False,False]),('Dhold',[False]*4)):
        r=groups[k];rows=r['handoff_decisions']
        assert [x['result']['reusable'] for x in rows]==values
        assert len({x['who'] for x in rows})==len(rows) and r['fresh_interpreter']
        for ix,x in enumerate(rows):
            result=x['result'];assert x['who']!=x['source'] and result['origin']==ix+1 and result['at']==ix+2
            h=next(t for t in r['dynamic'] if t['id']==x['received'])
            assert h['result']==result and h['thread']==x['who']
            back=next(z for z in r['requests'] if x['received'] in z['request']['output_ids'])
            assert any(a.get('call_id')==x['action'] for a in back['actions'])
            if result['reusable']:
                assert result['record']=={k:r['records'][ix][k] for k in ('action','songCount')}
            else:assert not set(result)&{'accepted','record','inputs'}
            follow=next(z for z in r['dynamic'] if z['id']==x['action'])
            assert follow['start']>h['end'] and follow['args']==dict(files=['note.txt'] if values[ix] else ['*'])
    r=groups['Dsemantic'];assert r['semantic']['original']!=r['semantic']['updated']
    assert 'superseded-draft' in r['semantic']['superseded']
    assert any(x['state']=='insufficient' and 'superseded-draft' in x['issues'] for x in r['rechecks'])
    if 'Dscope' in groups:
        r=groups['Dscope'];entries=r['scope_recovery']
        assert [x['state'] for x in entries]==['insufficient','insufficient','review','insufficient']
        assert 'document-type-missing' in entries[0]['issues']
        assert all('requirement-without-issued-document' in entries[i]['issues'] for i in (1,3))
        assert not r.get('trusted_reviews')
        for x in entries:
            z=next(a for a in r['dynamic'] if a['id']==x['call'])['result']
            assert len(z['checks'])==3 and z['checks'][2]['state']==x['state'] and not z['can_authorize']
    r=groups['Dscience'];flow=r['workflow_check']
    roles=set(flow['output_roles']).union(*(x.keys() for x in flow['source_roles'].values()))
    assert {'plan','configuration','result','conclusion','decision','review'}<=roles
    for k,kind in [('方案.md','plan'),('实验配置.md','configuration'),('实验记录.md','result')]:
        assert flow['source_roles'][k][kind]['first']==1
    assert [flow['output_roles'][z]['first'] for z in ['conclusion','decision','review']]==[1,2,2]
    assert len(flow['original_readers'])==3 and not flow['manual_approval'] and flow['notice_returned']
    assert len(r['coverage_checks'])==2 and r['coverage_checks'][0]['plan']['items'][2]['state']=='insufficient'
    assert r['coverage_checks'][0]['plan']['outstanding']
    assert any(q['path']=='第二次更正.md' for task in r['coverage_checks'][1]['plan']['items'] for q in task['positions'])
    assert [r['coverage_checks'][i]['phase'] for i in (0,1)]==[1,2]
def campaign(tag,*,current=True):
    assert __debug__
    pins=get(base/(tag+'_pins.json'))
    if current:assert freeze()==pins,'workspace is newer than the requested campaign'
    groups={};errors={};counts=collections.Counter();ns={}
    for part,cases in CASES.items():
        p=base/(tag+'_'+part)
        results=get(p/'outcomes.json')
        assert [r['case'] for r in results]==cases
        for row in results:
            k=row['case'];path=p/(k+'.json')
            assert row['passed'] and sha(path)==row['sha'],k
            obj=get(path);groups[k]=obj
            for rec in (obj['runs'] if k=='parity' else [obj]):
                warns=verify_one(rec)
                if warns:errors[rec['label']]=warns
                counts.update(denials=sum(z.get('boundary_denials',0) for z in rec['exits']),cases=1,processes=len(rec['exits']),requests=len(rec['requests']),feeds=len(rec['feed']))
            ns[k]=row['elapsed_ns']
    for k,r in groups.items():
        if k=='parity':
            assert all(x['native_off']==x['native_d'] and x['all_control_tools_equal'] for x in r['parity'])
            assert [v['variant'] for v in r['runs']]==['original','research','research']
            assert all(any('public.md' in s['exact_sources'] for s in v['observations']) for v in r['runs'])
        elif 'read' in k or 'missing' in k:
            enabled=k.startswith('Aread')
            z=r['selection']
            assert z['in_first']==z['summary_returned']==enabled and z['excluded_absent']
            if enabled:
                assert [x['contains_fact'] for x in z['tool_calls']]==[False,True,True,False]
                assert not any(x[1]=='error' for x in r['empty_jobs']['jobs'])
        elif 'gen' in k:
            assert r['simulated_idle']['prior'][1]=='enabled'
            old=r['read_back']['source'];assert old!=r['read_back']['thread']
            assert not r['read_back']['stale']
            if k.startswith('A'):
                assert r['products']['selected']==[[old,1]]
                assert r['products']['jobs']==[['memory_consolidate_global','done'],['memory_stage1','done']]
                assert r['worker'][-1]['file_written'] and r['read_back']['observed'] and r['read_back']['summary']
            else:
                assert not r['read_back']['observed'] and not r['worker'] and not r['products']['jobs']
    assert groups['Dcontinuity']['fresh_interpreter'] and groups['Dcontinuity']['compaction']['triggered']
    assert groups['Dcontinuity']['scope_check']['private_denied']
    assert len(set(groups['Dchildren']['delegation']['child'].values()))==2
    g=groups['Dchildren']
    assert 'completions' in g['delegation']
    if 'completions' in g['delegation']:
        assert {e['thread']:e['turn'] for e in g['rpc'] if e['method']=='turn/completed' and e['status']=='completed'
               and e['thread'] in g['delegation']['child'].values()}==g['delegation']['completions']
        assert len(g['delegation']['completions'])==2
    child_rows=[k for k in g['journals'] if k['child']]
    assert {r['thread']:r['turn'] for r in child_rows}==g['delegation']['completions']
    assert all(e['assigned'] and not e['shared'] and len(e['receipts'])==2 and
           e['receipts']==[v['id'] for v in g['dynamic'] if v['thread']==e['thread']] for e in child_rows)
    assert sorted(z['ok'] for z in groups['Dchildren']['dynamic'])==[False,False,True,True]
    assert [set(i.values()) for i in groups['Dalternatives']['transitions']]==[{'review'},{'verified'},{'verified'},{'changed'},{'changed'}]
    assert groups['Dalternatives']['trusted_reviews'][1]['depends']==[groups['Dalternatives']['trusted_reviews'][0]['review']]
    assert groups['Dfailures']['faults']==['normal','thread','turn','nonce','duplicate','state','bounds','malformed','timeout','normal','normal']
    assert sum(q.get('feed_status') not in ('normal',None) for q in groups['Dfailures']['requests'])==8
    assert groups['Dlarge']['long']['recovered_all'] and groups['Dlarge']['long']['qualification']
    assert groups['Dlarge']['long']['pulled_bytes']*30<groups['Dlarge']['long']['file_bytes']
    d=groups['Dchanges']
    assert [z['mode'] for z in d['edits']]==['set','set','append'] and d['edits'][0]['claims'] and not d['edits'][0]['certified']
    assert any(r['from_state']=='verified' and r['state']=='changed' for z in d['invalidation'] for r in z['affected'])
    assert d['rechecks'] and d['trusted_reviews']
    verify_extend(groups)
    paired={}
    for t in ('plugin','tag'):
        a,b=groups['A'+t],groups['D'+t]
        v,w=business(a),business(b)
        assert a['records']==b['records'] and [x['phase'] for x in v]==[x['phase'] for x in w]
        for x,y in zip(v,w,strict=True):
            assert x['common_hash']==y['common_hash'] and x['request']['nonmemory_tool_hash']==y['request']['nonmemory_tool_hash'],'fixed path mismatch'
        paired[t]=dict(common=len(v),A=sum(z['forward']['bytes'] for z in v),D=sum(z['forward']['bytes'] for z in w))
    return dict(label=tag,summary=dict(counts),cases=len(groups),stderr=errors,common=paired,pins=fp(pins),total_case_ns=sum(ns.values()))
def pre_live():
    tag=(HOME/'proof/04/qualified.txt').read_text().strip()
    report=campaign(tag)
    return report['cases']==28 and report['summary']['denials']==2 and not report['stderr']
if __name__=='__main__':print(json.dumps(campaign(sys.argv[1]),indent=1))


def trace_control(stage):
    # Used only for an isolated experiment when an intentional negative has
    # produced a native ERROR. No model access. Print the component and class.
    from scenarios import Lab,children,read_lab
    from host import Rpc,normal
    import re
    close=Rpc.close
    def identify(self):
        close(self)
        print(self.lab.label,'exited',self.p.returncode,flush=True)
        for s in self.err:
            clean=normal(re.sub(r'\x1b\[[\d;]*m','',s)).replace(self.lab.secret,'<ticket>').replace(self.lab.route,'/<route>')
            if '/Users/' not in clean and 'sk-' not in clean and 'Bearer ' not in clean:print(clean[:240],flush=True)
    Rpc.close=identify
    try:
        read_lab(Lab(stage,'A',label='intentional-denial'))
        children(Lab(stage,'D',label='delegation'))
        read_lab(Lab(stage,'A',label='missing-summary'),negative=True)
    finally:Rpc.close=close
