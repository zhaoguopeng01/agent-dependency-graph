"""Evaluation-only aggregation. Input is completed, unmasked study data. No API access."""
from shared_s import *
from lineage_s import agenda
from collections import Counter
from retrieval_s import Desk
import io,csv
def totals(entries):
    v=Counter()
    for r in entries:
        v['calls']+=1
        for col in ['input','cached','output','reason','retries']:v[col]+=r[col] or 0
        v[r['role']+'_calls']+=1
        v[r['role']]+=r['input']+r['output']
        v['wall']+=r['wall']
    assert v['input']+v['output']==v['write']+v['extract']
    return dict(calls=v['calls'],input=v['input'],output=v['output'],total=v['input']+v['output'],cached=v['cached'],reason=v['reason'],
        maintenance=v['extract'],maintenance_calls=v['extract_calls'],writer=v['write'],writer_calls=v['write_calls'],
        retries=v['retries'],wall_s=round(v['wall'],4),max_call=max([r['input']+r['output'] for r in entries]+[0]),
        max_structured=max([r['structured'] for r in entries]+[0]))
def row(t,m,unmask):
    r=table(t,m);rb=stage(t)/m
    h=read(rb/'handoff.json')
    steps=read(rb/'steps.json')['log']
    q=read(stage(t)/'quality_pass.json')['arms'][m]
    d=unmask[m];spent=totals(r['model'])
    assert spent['total']==d['cost']==r['spend']==q['full_cost']
    assert d['V']['stage']==d['A']['stage']==tag(t)
    assert d['status']==r['status']==q['status']
    assert d['initial']==tokens(h['active'])==q['initial']<=OPEN
    last,prev=recent(history(t,m))
    public='\n'.join(v for k,v in prev.items() if k!='notes.md')
    no_submit=not bool(r['delivered'])
    if not h['active']:assert not d['V']['pass']
    if no_submit:assert not d['A']['pass']
    prior=history(t+1,m)
    publicbytes=sum(len(v.encode()) for k,v in prior[tag(t)].items() if k!='notes.md')
    return dict(t=t,m=m,batch=(t+1)//2,previous=last,gap_docs=len(h.get('gap',[])),
             V=int(d['V']['pass']),A=int(d['A']['pass']),F=int(d['A']['F']) if t==6 else None,
             va=d['V']['alias'],aa=d['A']['alias'],status=r['status'],phase=(r['model'][-1]['role'] if no_submit and r['model'] else ''),
             opened=bool(h['active']),initial=h['initial_tokens'],first_msg=h['initial_message'],prev_public=tokens(public),
             new_source_count=q['issuance'].get('new',0),prior_source_count=q['issuance'].get('prior',0),
             original_tokens=sum(q['issuance_tokens'].values()),extract_incomplete=h.get('incomplete',False),
             extract_pages=len(h.get('pages',[])),lookup_ops=q['lookups'],tool_text_volume=sum(tokens(i['page']) for i in steps),
             draft_ops=sum(len(i['edits']) for i in steps),draft_errors=sum(bool(i['error']) for i in steps),
             delivered_bytes=publicbytes,storage_state_bytes=(rb/'state.json').stat().st_size,files_bytes=q['deliver_bytes'],
             runner_cpu_s=q['overhead']['parent_cpu'],**spent)
def aggregate(rows):
    count=len(rows);v={}
    if not count:return {}
    for k in ['V','A','maintenance','writer','input','output','cached','reason','total','calls','maintenance_calls','writer_calls','lookup_ops','tool_text_volume','draft_ops','draft_errors','retries','delivered_bytes','files_bytes','runner_cpu_s','wall_s']:
        v[k]=round(sum(r[k] for r in rows),6)
    v.update(n=count,F=rows[-1]['F'],statuses=dict(Counter(r['status'] for r in rows)),
       peak_call=max(r['max_call'] for r in rows),peak_initial=max(r['initial'] for r in rows),
       state_end_bytes=rows[-1]['storage_state_bytes'],state_snapshot_bytes=sum(r['storage_state_bytes'] for r in rows),
       first_handoff_delivery_pairs=dict(Counter(str(x['V'])+str(x['A']) for x in rows)),
       all_action_pass=all(x['A'] for x in rows),all_handoff_pass=all(x['V'] for x in rows),
       no_submission_tokens=sum(x['total'] for x in rows if x['status']!='submitted'),
       failed_action_tokens=sum(x['total'] for x in rows if x['A']==0),
       protocol_failures=[x['t'] for x in rows if x['status'] in ('over_total','over_output','insufficient_for_next')],
       simultaneous_success=sum(x['A'] and x['V'] for x in rows))
    return v
def make(n):
    assert 1<=n<=3
    epochs=range(1,2*n+1);period={};actual={};seen=set();reviews=[];traces={}
    for b in range(1,n+1):
        store=P/'judge'/f'B{b}'
        assert read(store/'decision.json')['ok']
        reviews.append(read(store/'blind_lock.json')['agreement'])
        unmasked=read(store/'comparison.json')
        for t in (2*b-1,2*b):
            period[t]={m:row(t,m,unmasked[tag(t)]) for m in ARMS}
            traces[t]=agenda(t)
            seen_calls={}
            for m in ARMS:
                for x in table(t,m)['model']:
                    assert seen_calls.setdefault(x['key'],x)==x
            assert len({r['thread'] for r in seen_calls.values()})==len(seen_calls)
            for y in seen_calls.values():
                assert y['thread'] not in seen
                seen.add(y['thread'])
            actual[t]=totals(list(seen_calls.values()))
            assert actual[t]['total']==read(stage(t)/'quality_pass.json')['paid']
            actual[t]['elapsed']=read(stage(t)/'run_time.json')['elapsed']
            db,new,day=sources(t)
            desk=Desk(t,db,new,day,{},read(P/'archive/brief.json')['task'])
            actual[t]['source_count']=len(db)
            actual[t]['new']=len(new);actual[t]['cutoff']=day
            actual[t]['full_rendered']=tokens(desk.render(dict.fromkeys(desk.db)))
            actual[t]['new_rendered']=tokens(desk.render(dict.fromkeys(new)))
    scopes={'all':list(epochs),'updates':list(epochs)[1:],'cold':[1],'post_change':list(epochs)[2:]}
    scopes.update({f'B{i}':[i*2-1,i*2] for i in range(1,n+1)})
    scopes.update({'operationally_paired':[t for t in epochs if t>1 and all(x['status']=='submitted' for x in period[t].values())]})
    roll={label:{m:aggregate([period[t][m] for t in dates]) for m in ARMS} for label,dates in scopes.items()}
    pairs={}
    for m in ('H','R'):
        pairs[m]={}
        for metric in ['V','A','F']:
            arr={'G_win':[],'G_loss':[],'both_pass':[],'both_fail':[]}
            for t in list(epochs)[1:]:
                g=period[t]['G'][metric];c=period[t][m][metric]
                if g is None:continue
                k=('G_win' if g>c else 'G_loss' if g<c else 'both_pass' if g else 'both_fail')
                arr[k].append(t)
            arr['net']=len(arr['G_win'])-len(arr['G_loss'])
            pairs[m][metric]=arr
    vs=roll['all']
    amounts={k:round(sum(r[k] for r in actual.values()),4) for k in ('input','output','total','cached','reason','maintenance','writer','calls','maintenance_calls','writer_calls','elapsed','wall_s','retries')}
    amount=sum(v['total'] for v in vs.values())
    assert amount>=amounts['total']
    probe=read(P/'qa/probe/usage.json')
    comparator={m:vs[m]['total'] for m in ['H','R'] if all(vs[m][x]==vs['G'][x] for x in ('V','A','F'))}
    return dict(batches=n,control='H',period=period,groups=roll,scopes=scopes,actual=actual,mechanism=traces,
        independent=amount,paid=amounts,shared_saved=amount-amounts['total'],paired=pairs,
        preflight=probe['input']+probe['output'],including_preflight=amounts['total']+probe['input']+probe['output'],
        ratings=reviews,equal_counts_controls=comparator,raw_savings=round(1-vs['G']['total']/min(comparator.values()),6) if comparator else None)
def as_csv(record):
    xs=[x for period in record['period'].values() for x in period.values()]
    out=io.StringIO(newline='')
    w=csv.DictWriter(out,fieldnames=list(xs[0]))
    w.writeheader();w.writerows(xs);return out.getvalue().encode('utf-8-sig')
if __name__=='__main__':
    from shared_s import P
    assert sys.argv[1] in ('show','save','inspect')
    n=int(sys.argv[2]);d=make(n)
    if sys.argv[1]!='show':
        assert n==3
        from experiment_s import write_bytes
        write_bytes(P/'method/results.json',fmt(d).encode(),sys.argv[1]=='save')
        write_bytes(P/'method/timepoints.csv',as_csv(d),sys.argv[1]=='save')
    for label,v in d['groups'].items():
        if not v['G']:continue
        print(label,[(m,o['V'],o['A'],o['F'],o['total']) for m,o in v.items()])
    print('actual',d['paid'],'probe',d['preflight'])
