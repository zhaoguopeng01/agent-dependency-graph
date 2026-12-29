"""Recompute only after the paired foreground processes have closed.
Delivery means an actual output in the next model request, never just a sent pointer.
"""
from pathlib import Path
import sys,json,hashlib,collections,re
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H),str(H/'lab')]
import analyze52 as scorer
from host import digest,fp,js,normal,hashb
from business import frames,HIST,PUBLIC_RULES
from batch import sha
import joint
E=H/'evidence'; PAIR=H/'proof/04/pair02'
def get(p):return json.loads(p.read_bytes())
def write(p,v):
    with p.open('x') as f:json.dump(v,f,indent=1,ensure_ascii=False);f.write('\n')
def public_data(i):
    assert 1<=i<=5
    return {HIST:PUBLIC_RULES['tag']+'\n',**{k:v for k,v in frames('tag')[i-1].items() if v is not None}}
def measure(r,rows):
    received={};calls={};events={x['id']:x for x in r['dynamic']}
    observed={x['call']:x for x in r.get('observations',[])}
    decisions={x['id']:x for x in r['reader']['commands']}
    messages=[]
    for seq,q in enumerate(rows,1):
        assert q['metadata']['thread_id']==r['main_thread'] and not q['metadata'].get('compact')
        assert q['result_hash']==q['witness_items_hash']
        spec=q['visible_output']
        assert [u['call_id'] for u in spec['calls']]==[u['call_id'] for u in q['actions'] if u['type']=='function_call']
        for w in q['first_receipts']:
            k=w['id']
            assert k not in received and k in calls
            assert calls[k]['request']+1==seq and k in q['forward']['tool_ids']
            assert w['output_hash']==digest(w['output'])
            assert [(i['type'],i['norm_hash']) for i in q['request']['items'] if i['call']==k and i['type']=='function_call_output']==[('function_call_output',w['norm_hash'])]
            received[k]=(seq,w['output'])
        for z in spec['calls']:
            k=z['call_id'];assert k not in calls
            calls[k]=dict(id=k,request=seq,phase=q['phase'],name=z['name'],ns=z.get('namespace'),args=json.loads(z['arguments']))
        for text in spec['public_messages']:messages.append(dict(request=seq,phase=q['phase'],text=text))
    assert set(calls)==set(received)
    assert set(events)<=(set(calls)) and decisions.keys()=={k for k,c in calls.items() if c['name']=='exec_command'}
    for k,c in calls.items():
        rcv,out=received[k];i=c['phase'];name=c['name'];a=c['args']
        c.update(first_sent=rcv,body_paths=[],missing=[],coverage='other')
        if i is not None:
            src=public_data(i)
            assert rows[rcv-1]['phase']==i or name=='submit_revision'
        if k in events:
            v=events[k];result=v['result'];c.update(success=v['ok'])
            assert v['tool']==name and v['args']==a and v['issued']==i and v['thread']==r['main_thread']
            assert rows[c['request']-1]['done']<=v['start']<=v['end']<=rows[rcv-1]['start']
            assert type(out) is str and json.loads(out)==result,('receipt mismatch',k)
            if name=='submit_revision':
                c['coverage']='committed' if v['ok'] and 'received' in result else 'not committed'
                if c['coverage']=='committed':assert result['received']==i
                continue
            if not v['ok'] or i is None:continue
            if name=='read_public':
                req=a['files'];m=result['material'];known=set(m)-{'previous_submissions'}
                assert result['revision']==i and all(src[x]==m[x] for x in known)
                c.update(body_paths=sorted(known),missing=result['absent'])
                if not req or '*' in req:
                    assert (set(src)-{HIST})<=known
                    c['coverage']='all public' if req else 'all current'
                    if 'actor.txt' not in known:c['absence']='complete current listing'
                else:c['coverage']='targeted files'
                if 'actor.txt' in result['absent']:
                    assert i==4 and 'actor.txt' in req
                    c['absence']='explicit missing reply'
            if name=='g_evidence':
                op=a['op'];c['coverage']='G '+op
                if op=='list':
                    c['named_reviews']=[{k:z[k] for k in ('path','state','origin')} for z in result['items'] if z.get('kind')=='handoff']
                    if any(z.get('kind')=='absence' and z.get('path')=='actor.txt' for z in result['items']):
                        c['absence']='named by G catalog'
                if op=='basis':
                    c['issues']=sorted({w for z in result['checks'] for w in z['issues']})
                    assert not result['can_authorize']
                if op=='open':
                    if result.get('kind')=='handoff':
                        c['opened_prior']={k:result[k] for k in ('state','origin','reusable')}
                        assert result['origin']==i-1
                        assert result['reusable']==r['next_consumer'][i-1]['usable']
                        assert ('record' in result)==result['reusable']
                        if result['reusable']:assert result['record']=={f:r['records'][i-2][f] for f in ['action','songCount']}
                    if result.get('kind')=='absence' and result.get('path')=='actor.txt':
                        assert i==4 and result['present']==False
                        c['absence']='confirmed by G opening'
                    if result.get('path') in src and result.get('text','').strip()==src[result['path']].strip():
                        c['body_paths']=[result['path']]
                if op=='search':
                    c['body_paths']=sorted({z['path'] for z in result.get('evidence',[]) if z.get('path') in src and z.get('text','').strip()==src[z['path']].strip()})
        elif name=='exec_command':
            v=observed[k];decision=decisions[k]
            assert v['receipt']==digest(out) and v['digest']==hashb(a['cmd'].encode())
            assert decision['receipt']==fp(out)
            c.update(success=bool('Process exited with code 0' in str(out)),body_paths=v['exact_sources'],
                     coverage='shell' if decision['approved'] else 'blocked')
            if c['body_paths']:
                assert c['success'] and ''.join(src[p] for p in c['body_paths'])==out.split('\nOutput:\n',1)[1]
        else:c['coverage']='native tool'
    return list(calls.values()),messages
def detail(r,s):
    rows=r['requests'][r['main_from']:]
    receipt=joint.verify_reader(r)
    d=r['arm']=='D'
    assert r['supplement']==dict(version='G5.2 / v4.r2',passive=True,controller_label=r['label'],running_channel='LinkedChannel' if d else 'native')
    assert bool(r.get('v4r2'))==d and (not d or r['v4r2']['version']=='G5.2 / v4.r2')
    calls,messages=measure(r,rows)
    periods=[]
    for p in s['periods']:
        i=p['revision'];cur=[c for c in calls if c['phase']==i]
        commit=[c for c in cur if c['coverage']=='committed']
        assert len(commit)==int(p['submitted'])
        if not commit:continue
        x=commit[0];assert x['args']==r['records'][i-1]
        sel=[c for c in cur if c['first_sent']<=x['request']]
        read=sorted({f for v in sel for f in v['body_paths']})
        got=[dict(request=c['request'],before_submit=c['first_sent'],method=c['coverage'],files=c['body_paths'],absent=c.get('absence'),via=c.get('opened_prior')) for c in sel]
        observed=set(read)
        if i==4 and any(a.get('absence') for a in sel):observed.add('actor.txt')
        control=[]
        if d:
            for q in [v for v in rows if v['phase']==i]:
                f=next(z for z in r['feed'] if z['ticket_hash']==q['correlation'])
                t=next(z for z in r['intake'] if f['ns']<=z['when']<=f['end'] and z['thread']==r['main_thread'])
                assert f['snapshot']['generation']==i
                for u in t['catalog'][:32]:
                    if u.get('kind')!='handoff':continue
                    state=u['state'];pointer=u['id']+'@'+u['rev']+':1-1 '+state
                    assert i>1 and u['origin']==i-1 and pointer in q['request']['views'][0]
                    assert (state=='verified')==r['next_consumer'][i-1]['usable']
                    control.append(state)
            if i>1:assert control and len(set(control))==1
        periods.append(dict(revision=i,read=got,complete_files=read,
                         prior_state=control[0] if control else None,prior_deliveries=len(control),
                         active_files_without_direct_read=sorted(set(p['required_refs'])-observed),
                         openings=[c['opened_prior'] for c in sel if 'opened_prior' in c],
                         handoff_listings=[z for c in sel for z in c.get('named_reviews',[])],
                         commit_request=x['request'],record=x['args'],passed=p['both_ok'],
                         strict=p['strict_eligible'],extra=p['surplus_refs'],changes=p['transition']))
    counts=collections.Counter(x['coverage'] for x in calls)
    return dict(visible_calls=calls,public_messages=messages,readers=receipt,methods=dict(counts),
              original_policy_queries=[dict(phase=v['phase'],request=v['request'],received=v['first_sent'],via=v['coverage']) for v in calls if HIST in v['body_paths']],
              periods=periods)
def report():
    result=scorer.live_run('pair02')
    x,y=[get(PAIR/(k+'.json')) for k in 'AD']
    assert all(r['cleanup'] and not r.get('stopped') and not r.get('failures') for r in (x,y))
    assert result['account']['fee']['unresolved']==0
    assert not any(e.get('billing_id') for a in [x,y] for e in a['requests'][:a['main_from']])
    pubs=get(PAIR/'publications.json')
    assert pubs['completed']==(x['submitted_all'] and y['submitted_all'])
    assert pubs['full_match']==(x['published'][-1]['phase']==y['published'][-1]['phase']==5)
    assert all(a['manifest']==b['manifest'] for a,b in zip(x['published'],y['published']))
    detail_by={r['arm']:detail(r,result['adopted'][r['arm']]) for r in [x,y]}
    return dict(reference=result,publications=pubs,witness=detail_by)
if __name__=='__main__':
    assert __debug__
    o=report()
    print(o['publications'],o['reference']['account'])
    for arm,r in o['witness'].items():
        print(arm,r['methods'],[(p['revision'],p['passed'],p['strict'],p['prior_state']) for p in r['periods']])
    if sys.argv[1:]==['save']:write(E/'actions.json',o)
    if sys.argv[1:]==['check']:assert get(E/'actions.json')==o

