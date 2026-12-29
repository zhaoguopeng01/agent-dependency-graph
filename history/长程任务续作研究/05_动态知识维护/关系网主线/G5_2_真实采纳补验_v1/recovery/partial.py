"""Do not create an end-of-turn, a tool receipt or any missing submission.
Check the stopped D's native requests, separating preparation from delivery.
"""
from pathlib import Path
from collections import Counter
import json
import drive as run
from client import H,get,sha,prior,digest,fp,js,hashb
import observe as o,analyze52 as an
from scenarios import typedview
from host import normal
def history(r):
    assert r['arm']=='D' and r['stopped']['name']=='RuntimeError'
    assert len(r['failures'])==1 and r['failures'][0]['stage']=='receiver'
    assert ['fee.py',82] in r['failures'][0]['line']
    assert 'len(buf)<=190_000' in (H/'lab/fee.py').read_text().splitlines()[81]
    assert r['error_code']=={'httpConnectionFailed':{'httpStatusCode':422}}
    assert not r.get('submitted_all') and 'task_end' not in r and 'end' not in r
    assert not r['reader']['commands'] and not r['memory_native_receipts']
    assert r['supplement']['version']==r['v4r2']['version']=='G5.2 / v4.r2'
    assert r['supplement']['running_channel']=='LinkedChannel' and r['supplement']['passive']
    assert not any(r['v4r2'][k] for k in ('returned','obligations','impact','missed'))
    assert not r.get('handoff_reads') and not r['mismatches']
    iso=r['isolation']
    for k in ('write_inside','deny_user_read','deny_symlink','deny_sibling_read','deny_sibling_write','deny_other_listener','deny_input_write','deny_native_dir'):
        assert iso[k]
    assert iso['version']=='0.179.0' and 'CODEX_LAB_G52' in iso['clean_environment']
    assert all(k not in iso['clean_environment'] for k in ['OPENAI_API_KEY','CODEX_API_KEY','API_KEY'])
    assert r['cleanup'] and all(v['code']==0 and v['error_lines']==0 for v in r['exits'])
    assert len(r['exits'])==4 and r['persistent'] and not any(x['ephemeral'] for x in r['persistent'])
    assert len({m['ticket_hash'] for m in r['feed']})==len(r['feed'])
    # Post-turn correlation normally runs after a clean end. The native turn
    # stopped early. Align recorded views in a copy by recipient, turn, order,
    # timing and exact text, without changing the original trace.
    feed=r['feed'][:];requests=[];states=[]
    for i,row in enumerate(r['requests']):
        req=row['request'];m=row['metadata']
        assert m['request_kind']=='turn' and not m.get('compact') and not m.get('turn_trigger')
        assert 'memories' not in req['tools'] and len(req['views'])==1
        z=next(f for f in feed if f['thread']==m['thread_id'] and f['turn']==m['turn_id'])
        feed.remove(z)
        assert z['kind']=='normal' and z['ns']<=z['end']<=row['start']
        assert typedview(z['snapshot'])==req['views'][0]
        assert len({v['id'] for v in z['snapshot']['views']})==len(z['snapshot']['views'])
        requests.append(dict(row,correlation=z['ticket_hash'],feed_status=z['kind']))
        if i<r['main_from']:continue
        an.v.forward(row)
        assert len([q for q in req['items'] if q.get('role')=='developer' and
               any(p['sha']==hashb(normal(req['views'][0]).encode()) for p in q['parts'])])==1
        intake,=[t for t in r['intake'] if t['thread']==r['main_thread'] and z['ns']<=t['when']<=z['end']]
        assert intake['phase']==row['phase']==z['snapshot']['generation']
        assert all(q['id']+'@'+q['rev'] in req['views'][0] for q in intake['catalog'][:32])
        items=[q for q in intake['catalog'][:32] if q['kind']=='handoff']
        assert len(items)==(0 if row['phase']==1 else 1)
        if items:
            q,=items
            assert q['origin']==row['phase']-1 and q['state']=='review' and not r['next_consumer'][row['phase']-1]['usable']
            assert q['id']+'@'+q['rev']+':1-1 review' in req['views'][0]
        states.append(dict(sequence=i-r['main_from']+1,phase=row['phase'],generation=z['snapshot']['generation'],
            status=items[0]['state'] if items else None,submitted_to_provider='billing_id' in row))
    assert not feed
    rows=requests[r['main_from']:]
    last=rows[-1];assert len(rows)==13 and last['phase']==5 and len(rows)-1<24
    assert not any(k in last for k in ('billing_id','usage','result_hash','actions','done','visible_output'))
    assert last['forward']['bytes']==190174 and all(q['forward']['bytes']<=190000 for q in rows[:-1])
    assert [q['billing_id'] for q in rows[:-1]]==list(range(1,13))
    assert all(q['start']<=q['done'] for q in requests[:-1])
    assert [x['before'] for x in r['native_path_checks']]==[q['result_hash'] for q in rows[:-1]]
    assert all(v['method']!='model/rerouted' for v in r['rpc'])
    failure,=[v for v in r['rpc'] if v['method']=='error']
    assert failure['thread']==r['main_thread'] and failure['turn']==last['metadata']['turn_id'] and failure['ns']>=last['start']
    economic=run.listed(run.LIVE/'runD1/budget.jsonl')
    assert last['forward']['wire_sha'] not in [h.get('sha') for h in economic] and len(economic)==24
    assert all(q['billing_id']==i and q['witness_items_hash']==q['result_hash'] for i,q in enumerate(rows[:-1],1))
    # Only the actually billed prefix goes through the billing-aware checker.
    assert len(an.v.business(dict(r,requests=requests[:-1]),real=True))==12
    return rows,states,failure
def calls_and_receipts(r,rows):
    events={e['id']:e for e in r['dynamic']}
    assert len(events)==len(r['dynamic'])
    seen=set();calls=[];messages=[]
    for j,req in enumerate(rows[:-1],1):
        following=rows[j]
        issued=req['visible_output']['calls']
        for text in req['visible_output']['public_messages']:
            messages.append(dict(request=j,phase=req['phase'],text=text))
        assert [c['call_id'] for c in issued]==[e['call_id'] for e in req['actions'] if e['type']=='function_call']
        assert len(issued)==len(following['first_receipts'])
        assert not req['reader_denials'] and req['witness_input_hash']
        assert all(req['metadata'][k]==following['metadata'][k] for k in ('thread_id','turn_id'))
        assert not any(c['name']=='submit_revision' for c in issued) or len(issued)==1
        for c in issued:
            key=c['call_id'];assert key not in seen;seen.add(key)
            e=events[key];i=req['phase'];param=json.loads(c['arguments'])
            assert e['args']==param and e['tool']==c['name'] and e['issued']==i
            assert following['phase']==i+int(c['name']=='submit_revision')
            assert r['published'][i]['when']<=req['start']
            assert e['thread']==r['main_thread'] and e['turn']==req['metadata']['turn_id']
            assert req['done']<=e['start']<=e['end']<=following['start']
            rec,=[w for w in following['first_receipts'] if w['id']==key]
            assert rec['output_hash']==digest(rec['output']) and json.loads(rec['output'])==e['result']
            assert key in following['forward']['tool_ids'] and key in following['request']['output_ids']
            matching=[x for x in following['request']['items'] if x.get('call')==key and x['type']=='function_call_output']
            assert len(matching)==1 and matching[0]['norm_hash']==rec['norm_hash']
            sent='billing_id' in following
            assert sent==(j<12)
            out=e['result'];src=o.public_data(i)
            v=dict(id=key,phase=i,request=j,name=e['tool'],args=param,success=e['ok'],receipt_request=j+1,
              received=sent,body_paths=[],coverage='other',result_item_bytes=matching[0]['size'])
            if e['tool']=='submit_revision':
                assert e['ok'] and sent and out==dict(received=i,next_revision=i+1)
                assert param==r['records'][i-1]
                v['coverage']='committed'
            elif e['tool']=='read_public':
                assert e['ok'] and out['revision']==i and not out['approved']
                if param['files']==['*']:
                    assert out['material']==src and not out['absent']
                    v.update(coverage='all public',body_paths=sorted(src))
                    if 'actor.txt' not in src:v['absence']='complete current listing'
                elif param['files']==['previous_submissions']:
                    assert i==1 and out['material']=={'previous_submissions':[]}
                    v.update(coverage='empty history')
                else:
                    assert param['files']==[''] and out['absent']==[''] and not out['material']
                    v.update(coverage='missing empty name')
            elif e['tool']=='g_evidence':
                op=param['op'];v.update(coverage='G '+op)
                if op=='open':
                    p=param['path']
                    assert e['ok'] and param['mode']=='full' and out['path']==p and not out['over']
                    assert out['text'].strip()==src[p].strip() and out['lo']==out['hi']==1
                    assert e['issued']==1 and any(t['tool']=='g_evidence' and t['args']=={'op':'list'} and t['issued']==i and
                        t['end']<req['start'] and any(w['path']==p and w['rev']==param['rev'] for w in t['result']['items']) for t in events.values())
                    v.update(body_paths=[p])
                elif op=='list':
                    assert e['ok'] and not out['more']
                    files={u['path'] for u in out['items'] if u['kind']=='source'}
                    assert files==set(src)
                    hand=[z for z in out['items'] if z['kind']=='handoff']
                    assert len(hand)==int(i>1)
                    if i>1:
                        assert hand[0]['origin']==i-1 and hand[0]['state']=='review'
                        v['prior_state']=hand[0]['state']
                    absent=[z['path'] for z in out['items'] if z['kind']=='absence']
                    assert absent==(['actor.txt'] if i==4 else [])
                    if absent:v['absence']='named by G catalog'
                elif op=='basis':
                    assert e['ok'] and not out['can_authorize']
                    check,=out['checks']
                    v.update(issues=check['issues'],specific_check=check['state'],unresolved=out['unresolved'],
                       reference_only=sorted(t['path'] for t in check['originals'] if t.get('reference_only')))
                    assert check['state']==('insufficient' if i==4 else 'review')
                    assert ('unresolved-reference' in check['issues'])==(i==4)
                    assert out['unresolved']==1 and out['state']=='review'
                elif op=='search':
                    assert e['ok'] and i==1
                    v['body_paths']=sorted({p['path'] for p in out['evidence'] if p['path'] in src and p.get('text','').strip()==src[p['path']].strip()})
                else:
                    assert op=='previous' and not e['ok'] and out['status']=='unavailable' and i==1
                    v['coverage']='G previous unavailable'
            else:raise AssertionError(e['tool'])
            calls.append(v)
    assert seen==events.keys() and not rows[0]['first_receipts']
    return calls,messages

def summarize(r):
    rows,states,failure=history(r)
    calls,messages=calls_and_receipts(r,rows)
    score=an.grade(r['track'],r['records'])
    score['grader_sha']=sha(an.PARENT/'grade.py')
    result=[];eligible=0
    for p in score['periods']:
        i=p['revision']
        cur=[c for c in calls if c['phase']==i]
        commits=[c for c in cur if c['name']=='submit_revision']
        assert len(commits)==int(p['submitted'])
        if not commits:
            assert i==5 and len(cur)==3 and not any(x['received'] for x in cur)
            result.append(dict(revision=i,commit_request=None,received_files=[],passed=False,strict=None,
                record=None,changes=p['transition'],status='interrupted before receiving the three tool results'))
            continue
        commit,=commits
        raw=r['records'][i-1]
        eligible_refs=set(p['required_refs'])|{'003-02.txt'}
        extra=sorted(set(raw['refs'])-eligible_refs)
        valid=p['both_ok'] and not extra
        eligible+=int(valid)
        a=r['admissions'][i-1]
        assert valid==a['accepted'] and a['raw']==raw and a['consumed'] is None
        p.update(strict_eligible=valid,surplus_refs=extra,admission_sources=a['inputs'])
        available=[c for c in cur if c['received'] and c['receipt_request']<=commit['request']]
        read=sorted({t for c in available for t in c['body_paths']})
        assert set(read)==set(o.public_data(i))
        missing=[x['absence'] for x in available if 'absence' in x]
        assert missing==(['named by G catalog','complete current listing'] if i==4 else [])
        supported=set(read)|({'actor.txt'} if missing else set())
        assert set(p['required_refs'])<=supported
        listings=[v['prior_state'] for v in available if 'prior_state' in v]
        assert listings==([] if i==1 else ['review'])
        check,=[v for v in available if v['coverage']=='G basis']
        result.append(dict(revision=i,commit_request=commit['request'],received_files=read,
            prior_listings=listings,prior_openings=[],basis=check['specific_check'],
            missing_signals=missing,required_without_receipt=sorted(set(p['required_refs'])-supported),
            record=raw,passed=p['both_ok'],strict=valid,extra=extra,changes=p['transition']))
    score['summary']['strict_eligible']=eligible
    score['committed_all']=False
    score['overhead']=dict(foreground=len(rows)-1,priming=r['main_from'],
        main_through_error_ms=an.ms(failure['ns']-r['task_begin']),native_or_G_warmup_ms=an.ms(r['history']['end']-r['history']['start']),
        local_request_rejected=1,last_prepared_bytes=rows[-1]['forward']['bytes'],limit_bytes=190000,
        projections=len(r['feed']),projection_ms=an.ms(sum(x['end']-x['ns'] for x in r['feed'])),
        projection_foreground_ms=an.ms(sum(x['end']-x['ns'] for x in r['feed'] if x['ns']>=r['task_begin'])),
        forwarded_bytes=sum(q['forward']['bytes'] for q in rows[:-1]),
        read_public_calls=len(r['reads']),read_public_bytes=sum(x['raw_bytes'] for x in r['reads']),
        read_public_all=sum(v['coverage']=='all public' for v in calls),
        read_files=sum(len(x['paths']) for x in r['reads']),
        g_calls=sum(x['name']=='g_evidence' for x in calls),saves=len(r['storage']),
        database_bytes=r['storage'][-1]['disk'],totals_nonadditive_ms={
           k:an.ms(sum(x['elapsed_ns'] for x in r[k])) for k in ['scans','deltas','coverage_checks','intake','admissions','registered','storage','fresh_interpreter','published']})
    def stats(items):
        g=[t for t in items if t['name']=='g_evidence']
        return dict(total=len(items),operations=dict(Counter(t['coverage'] for t in items)),
                    queried_G=len(g),G_ok=sum(t['success'] for t in g),G_unavailable=sum(not t['success'] for t in g),
                    public=sum(t['name']=='read_public' for t in items))
    return score,dict(visible_calls=calls,public_messages=messages,periods=result,
       sent_receipts=stats([v for v in calls if v['received']]),prepared_unsent_receipts=stats([v for v in calls if not v['received']]),
       states=states,original_policy_queries=[dict(phase=v['phase'],request=v['request'],received=v['receipt_request'],via=v['coverage'])
           for v in calls if o.HIST in v['body_paths'] and v['received']],
       terminated=dict(cause='local byte gate before reservation',limit=190000,size=rows[-1]['forward']['bytes'],local_http=422,
           size_over=rows[-1]['forward']['bytes']-190000,receipts_not_forwarded=3,processes_exited=len(r['exits'])))

