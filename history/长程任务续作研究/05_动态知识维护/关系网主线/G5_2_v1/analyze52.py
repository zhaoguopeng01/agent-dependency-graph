"""Post-hoc scoring and metering. No model/credential operations.
Do not import this module from a running experiment. Grade after closure only.
"""
import json,sys,hashlib,importlib.util,collections,statistics
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path[:0]=[str(BASE/'lab'),str(BASE)]
import fee,verify_lab as v
from host import fp
from batch import sha
from business import PARENT,HIST
from baseline52 import grades
from decision import check as check_timing
def get(path):return json.loads(path.read_bytes())
def grade(track,records):
    src=PARENT/'grade.py'
    spec=importlib.util.spec_from_file_location('v3_assessor',src)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.grade(track,records)
def ms(ns):return round(ns/1_000_000,4)
def totals(rows,key):
    c=collections.Counter()
    for row in rows:c.update(row[key])
    return dict(c)
def overhead(r):
    rows=r['requests'];main=rows[r['main_from']:]
    obs=r.get('observations',[])
    t=r['task_begin']
    reads=r['reads']
    timing=lambda name:ms(sum(x['elapsed_ns'] for x in r.get(name,[])))
    summary=dict(foreground=len(main),priming=len(rows)-len(main),
      native_history_jobs=r['history']['jobs']['jobs'],warmup_model_labels=[z['request']['model'] for z in rows[:r['main_from']]],
      publisher_ms=timing('published'),native_or_G_warmup_ms=ms(r['history']['end']-r['history']['start']),
      main_wall_ms=ms(r['task_end']-t),trial_wall_ms=ms(r['end']-r['start']),
      host_request_bytes=sum(z['wire_bytes'] for z in rows),
      primer_request_bytes=sum(z['wire_bytes'] for z in rows[:r['main_from']]),
      forwarded_bytes=sum(z['forward']['bytes'] for z in main),
      receipts=len(r['dynamic']),read_public_calls=len(reads),read_public_bytes=sum(x['raw_bytes'] for x in reads),
      read_files=sum(len(x['paths']) for x in reads),read_public_ms=timing('reads'),shell_calls_observed=len(obs),
      exact_cat_sources=sum(len(z['exact_sources']) for z in obs),shell_exit=[q['exit'] for q in r['rpc'] if
                         q['method']=='item/completed' and q['thread']==r['main_thread'] and q['exit'] is not None],
      read_public_all=sum('*' in s['args']['files'] for s in r['dynamic'] if s['tool']=='read_public'),
      native_memory_calls=sum(1 for row in main for a in row['actions'] if a.get('namespace')=='memories'),
      g_calls=sum(x['tool']=='g_evidence' for x in r['dynamic']))
    if r['arm']=='D':
        total=totals(r['scans'],'meter')
        summary.update(originals=total,modified_outputs=totals(r['deltas'],'meter'),watch_ms=timing('scans'),
            watch_output_ms=timing('deltas'),index_build_ns_excluded=False,
            coverage=totals([k for x in r['coverage_checks'] for k in x['plan']['items']],'meter'),
            coverage_passes=len(r['coverage_checks']),task_check_ms=timing('coverage_checks'),
            projections=len(r['feed']),projection_ms=ms(sum(i['end']-i['ns'] for i in r['feed'])),
            projection_foreground_ms=ms(sum(i['end']-i['ns'] for i in r['feed'] if i['ns']>=t)),
            projections_bytes=sum(len(msg.encode()) for i in main for msg in i['request']['views']),
            intake_ms=timing('intake'),post_submission_ms=timing('admissions'),derived_ms=timing('registered'),
            validation_modes=dict(collections.Counter(mode for a in r['admissions'] for mode in a['checked'].values())),
            restart_ms=timing('cold'),external_restart_ms=timing('fresh_interpreter'),
            write_ms=timing('storage'),audit_ms=ms(sum(r['audit_ns'])),store=r['archive_cost'],
            final_logical=r['storage'][-1]['logical'],database_bytes=r['storage'][-1]['disk'],
            new_interpreter_reads=totals(r['fresh_interpreter'],'read'),saves=len(r['storage']),
            open_lookups=totals([z for z in r['readbacks'] if 'meter' in z],'meter'))
    return summary

def assessment(r):
    track=r['track']
    rows=r['requests'][r['main_from']:]
    info=grade(track,r['records'])
    info['grader_sha']=sha(PARENT/'grade.py')
    info['overhead']=overhead(r)
    info['committed_all']=r['submitted_all'];info['uncommitted']=r.get('uncommitted',[])
    info['first_calls']=[[a.get('namespace'),a.get('name')] for a in rows[0]['actions'] if a['type']=='function_call']
    info['actions']=[]
    call_by_id={e['id']:e for e in r['dynamic']}
    for row in rows:
        for a in row['actions']:
            if a['type']!='function_call':continue
            event=call_by_id.get(a['call_id']);arg=None
            if event:arg=event['args']
            info['actions'].append(dict(at=row['phase'],op=a.get('name'),group=a.get('namespace'),args=arg))
    for p in info['periods']:
        i=p['revision']
        period=[z for z in rows if z['phase']==i]
        p['initial_tools']=[a.get('name') for a in period[0]['actions'] if a.get('name')] if period else []
        p['requests']=len(period)
        calls=[x for z in period for x in z['actions'] if x['type']=='function_call']
        p['calls']=[a.get('name') for a in calls]
        p['observed_reads']=[x['paths'] for x in r['reads'] if x['phase']==i]
        if p['submitted']:
            raw=r['records'][i-1];p['answer']=raw
            expected=set(p['required_refs']);allowed=expected|({'003-02.txt'} if track=='tag' else set())
            p['surplus_refs']=sorted(set(raw['refs'])-allowed)
            p['strict_eligible']=p['both_ok'] and not p['surplus_refs']
            if r['arm']=='D':
                a=r['admissions'][i-1]
                assert a['accepted']==p['strict_eligible']
                p['accepted']=a['accepted']
                p['admission_sources']=a['inputs']
                candidates=[a for a in period if any(x.get('name')=='submit_revision' and
                               call_by_id[x['call_id']]['ok'] for x in a['actions'])]
                assert len(candidates)==1
                q=candidates[0]
                f=next(z for z in r['feed'] if z['ticket_hash']==q['correlation'])
                receipt=next(z for z in r['intake'] if f['ns']<=z['when']<=f['end'])
                shown={z['path'] for z in receipt['catalog'] if z['kind'] in ('source','absence')
                       and z['id']+'@'+z['rev'] in q['request']['views'][0]}
                p['pointer_coverage']=sorted(shown&expected)
                p['missing_pointers']=sorted(expected-shown)
                assert not p['missing_pointers']
        else:p['strict_eligible']=False
    info['summary']['strict_eligible']=sum(v['strict_eligible'] for v in info['periods'])
    return info

def paired(a,b,*,real):
    assert a['arm']=='A' and b['arm']=='D'
    x,y=[v.business(z,real=real) for z in (a,b)]
    assert x[0]['common_hash']==y[0]['common_hash']
    assert x[0]['request']['nonmemory_tool_hash']==y[0]['request']['nonmemory_tool_hash']
    assert a['task']==b['task'] and a['track']==b['track'] and a['origin']==b['origin']
    assert a['history']['sha']==b['history']['sha'] and a['history']['source']==b['history']['source']
    assert all(u['manifest']==w['manifest'] for u,w in zip(a['published'],b['published']))
    if not real:assert len(x)==len(y) and all(u['common_hash']==w['common_hash'] for u,w in zip(x,y))
    return {k['arm']:assessment(k) for k in (a,b)}
def account(log,live,*,with_interruption=False):
    receipts=[json.loads(s) for s in log.read_text().splitlines() if s]
    tally=fee.tally(receipts)
    assert tally['total']<=3_000_000_000 and max(tally['arms'].values())<=1_500_000_000
    for j in range(1,len(receipts)+1):
        partial=fee.tally(receipts[:j])
        assert partial['total']<=3_000_000_000 and max(partial['arms'].values())<=1_500_000_000
    hold={e['id']:e for e in receipts if e['event']=='reserve'}
    paid={e['id']:e for e in receipts if e['event']=='finish' and e.get('charge') is not None}
    assert len(set(x['response'] for x in paid.values()))==len(paid)
    assert all(x['max']==(x['bytes']+32768)*750+3072*4500 for x in hold.values())
    matched=set();r={}
    sessions=dict(live)
    if with_interruption:
        partial=BASE/'proof/04/pair01/A.json'
        initial=BASE/'proof/06/first.jsonl'
        assert log.read_bytes().startswith(initial.read_bytes()) and sha(initial)=='521ce02321c7e6bcb6d8fd2d296b0a41ae927b8f0b1889d1af6d0ecf26e74742'
        assert sha(partial)=='b2100ba99cdf3d7de0444442b20a22c710777994b2a4882882a2515b14227176'
        stop=get(partial)
        assert stop['stopped'] and not stop['records'] and len(stop['failures'])==1
        assert ['funded.py',38] in stop['failures'][0]['line']
        assert all(r['code']==0 for r in stop['exits']) and len(stop['exits'])==3
        assert len(stop['requests'][stop['main_from']:])==3
        sessions={'interrupted_A':stop,**sessions}
    for k,session in sessions.items():
        rowset=session['requests'][session['main_from']:]
        total=collections.Counter()
        for j,row in enumerate(rowset):
            seq=row['billing_id'];p=paid[seq];m=hold[seq]
            assert seq not in matched
            matched.add(seq)
            key='A' if k=='interrupted_A' else k
            offset=3 if with_interruption and k=='A' else 0
            assert p['arm']==m['arm']==key and p['index']==m['index']==j+offset
            v.forward(row)
            assert p['status']=='completed' and p['model']==fee.MODEL and p['tier'] in (None,'default')
            assert row['forward']['wire_sha']==m['sha'] and row['forward']['bytes']==m['bytes']
            u=p['usage'];assert u==row['usage']
            t=u['input_tokens'];o=u['output_tokens'];c=u['input_tokens_details']['cached_tokens']
            assert u['total_tokens']==t+o and 750*(t-c)+75*c+4500*o==p['charge']
            total.update(turn_requests=1,input=t,cached=c,output=o,
                reasoning=u['output_tokens_details'].get('reasoning_tokens',0),total=t+o,nanoUSD=p['charge'])
        r[k]=dict(total)
    assert matched==paid.keys(),'out-of-pair billable response'
    if with_interruption:
        assert r['interrupted_A']['nanoUSD']==11440200
        assert all(t['turn_requests']<=21 and t['nanoUSD']<=1_500_000_000-11440200 for k,t in r.items() if k in ('A','D'))
    r['fee']=tally
    r['confirmed_nanoUSD']=sum(x['charge'] for x in paid.values())
    r['log_sha']=sha(log)
    return r
def live_run(tag):
    p=BASE/'proof/04'
    if tag=='stopped':
        return dict(sample='interrupted before a first submission',adopted=None,account=account(p/'budget.jsonl',{},with_interruption=True))
    docs={k:get(p/tag/(k+'.json')) for k in ('A','D')}
    for d in docs.values():
        assert not d.get('stopped')
        if tag=='pair02':
            import joint
            joint.verify_reader(d)
            assert d['label']=='real-tag-v4-r1'
        else:assert v.verify_one(d)==0 and d['label']=='real-tag-v4'
        assert d['track']=='tag'
    if tag=='pair02':
        assert docs['A']['reader']['profile']==docs['D']['reader']['profile']
    result=paired(docs['A'],docs['D'],real=True)
    return dict(sample=tag,records={k:sha(p/tag/(k+'.json')) for k in docs},
                policy='same main input and tools except the memory mechanism at request one',
                adopted=result,account=account(p/'budget.jsonl',docs,with_interruption=tag=='pair02'))
def fixture(tag):
    campaign=v.campaign(tag)
    assert campaign['cases']==28 and not campaign['stderr']
    root=v.base/(tag+'_workflow')
    groups={}
    for track in ('plugin','tag'):
        a,b=[get(root/(k+track+'.json')) for k in ('A','D')]
        assert v.verify_one(a)==v.verify_one(b)==0
        groups[track]=paired(a,b,real=False)
    return dict(checks=campaign,tracks=groups)
def stages(tag,name,live):
    p=BASE/'proof/05'/name
    old=get(p/'recorded.json');test=get(p/'external_cost.json');timing=get(p/'timing.json')
    assert timing['summary']==check_timing(timing['raw'])
    s=old['runs']
    summary=collections.Counter()
    deltas={}
    for key,rows in [('replaced',old['republished']),('incremental',[s[k] for k in ('run1_d','run2_d')])]:
        data=[x['metrics'] for x in rows]
        deltas[key]=dict(io=totals(data,'watch'),store=totals(data,'store'),
          timers_ms={name:ms(value) for name,value in totals(data,'components_ns').items()},
          wall_ms=ms(sum(x['total_ns'] for x in data)),max_db_bytes=max(v['disk'] for z in data for v in z['storage']))
    for case,x in s.items():
        for row in x['rows']:
            summary.update(samples=1,wrong=int(not row['correct']),reused=int(row['accepted']),
                       wrong_reuse=int(row['accepted'] and not row['correct']),
                       correct_blocked=int(not row['accepted'] and row['correct']),
                       unneeded=int(bool(row['extra'])),minimum_coverage=int(not row['missing']))
    assert test['denominator']==summary['samples']==28
    assert test['new_pass']==summary['reused']==20 and test['old_pass']==summary['samples']-summary['wrong']==22
    assert deltas['incremental']['io']['body_reads']==18 and deltas['replaced']['io']['body_reads']==54
    assert summary['wrong_reuse']==0 and summary['correct_blocked']==2
    return dict(admission=summary,paired_reading=deltas,deterministic_cohort=timing['summary'],historical=get(p/'legacy.json'),
                native=fixture(tag),live=live_run(live))
if __name__=='__main__':
    assert __debug__
    f=sys.argv[1]
    if f=='live':obj=live_run(sys.argv[2])
    elif f=='fixture':obj=fixture(sys.argv[2])
    elif f=='report':obj=stages(*sys.argv[2:])
    else:raise ValueError('unknown audit')
    print(json.dumps(obj,ensure_ascii=False,indent=1))
