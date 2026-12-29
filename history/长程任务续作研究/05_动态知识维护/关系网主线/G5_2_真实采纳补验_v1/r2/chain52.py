"""A manuscript copied through an actual tool receipt, a separate read-only
negative, cold resume and two different kinds of withdrawal. Synthetic decisions.
"""
from pathlib import Path
from flow52 import *
from runtime52 import attach,VERSION
from lineage import key
from watch52 import digest_map
from host import safe

POLICY='交班手续.md'
RECORD='交班时按简报登记许可上限，不登记实际完成量。\n'
GOAL='逐字核对本周上限，交接许可，不能作为已完成的记录。'
ORDER='批准件.md'
FIRST='results/简报.md'
FINAL='results/接班记录.md'
OTHER_FILE='results/查阅须知.md'
PHRASE='本周仅可观测四小时。'
ALT='本周仅可观测三小时。'
NOTE='物资台账按颜色分别编目。'
SOURCE={ORDER:PHRASE+'\n',POLICY:RECORD,'库房.md':NOTE+'\n'}

def chain(l):
    with l.run():
        op=attach(l,'linked-conditions');op.share_drafts=True
        put(l,1,SOURCE);l.start();written=l.open()
        outcomes=[];l.r['steps_52']=outcomes
        def state(p):
            return next(v for v in catalog(l,l.thread) if v['path']==p)
        def receive(o):
            result=l.r['dynamic'][-1];assert result['ok'] and result['thread']==l.thread
            assert json.loads(outs(o)[result['id']])==result['result']
            return result
        def compose(p,body):
            assert p in (FIRST,FINAL,OTHER_FILE)
            return shell("printf '%s' "+shlex.quote(body)+' > '+p)
        def pointer(name,text):
            row=next(k for k in reversed(l.r['readbacks']) if k.get('pointers') and k['thread']==l.thread
                       and k['phase']==op.version and k['pointers'][0]['path']==name)
            return dict(row['pointers'][0],text=text)
        def approve(p,text,span,parents=()):
            record=next(x for x in reversed(l.r['edits']) if x['name']==p)
            assert record['custodian']==l.thread
            return op.confirm(p,'trusted-owner-fixture','核对许可措辞、用途与所列依据',text,[[0]],
                owner_spans=[span],revision=record['head'],depends=parents)
        def writer(revision,claim):
            def draft(l,o,m):
                ev=receive(o);assert ev['result']['text']==claim+'\n'
                return compose(FIRST,revision+'。'+ev['result']['text'].strip())
            def sign(l,o,m):
                assert state(FIRST)['state']!='verified'
                r=approve(FIRST,claim,pointer(ORDER,claim+'\n'))
                outcomes.append(dict(operation='issued',review=r,author=l.thread,at=op.version,
                           head=state(FIRST)['rev'],claim=claim))
                return evidence(op='check',path=FIRST)
            def seen(l,o,m):
                x=receive(o)['result']
                assert x['state']=='verified' and x['basis']==claim
                return say('许可文字已登记。')
            run_script(l,GOAL,[evidence(op='open',path=ORDER),draft,sign,seen])
            return outcomes[-1]['review']
        a=writer('初稿',PHRASE)
        recipient=l.open()
        def consumer(review,revision,claim):
            def obtain(l,o,m):
                item=state(FIRST)
                assert item['state']=='verified' and item['id']+'@'+item['rev'] in views(o)[0]
                return evidence(op='check',id=item['id'],rev=item['rev'])
            def rules(l,o,m):
                e=receive(o)
                assert e['result']['basis']==claim and e['result']['state']=='verified'
                outcomes.append(dict(operation='reused',read=e['id'],thread=l.thread,at=op.version,revision=revision))
                return evidence(op='open',path=POLICY)
            def write(l,o,m):
                e=receive(o);assert e['result']['text']==RECORD
                actual=json.loads(outs(o)[outcomes[-1]['read']])['basis']
                assert actual==claim
                return compose(FINAL,revision+'。'+actual)
            def witness(l,o,m):
                t=l.r['edits'][-1];row=outcomes[-1]
                assert state(FINAL)['state']!='verified' and t['name']==FINAL and not t['certified'] and not t['anchors']
                observed=t['work_returns']
                edge=next(e for e in observed if e['call']==row['read'])
                assert edge['binding']=='review' and edge['node']==key(FIRST) and edge['review']==review
                actual=(l.b.work/FINAL).read_text()
                i,j=edge['location']
                assert actual==revision+'。'+claim and actual[i:j]==claim
                assert '仅可' in actual and '已经' not in actual
                ref=pointer(POLICY,RECORD)
                # A re-read of an independent filing rule alone must not authorize
                # the copied limit. Missing a parent is an intentional negative.
                try:approve(FINAL,claim,ref)
                except ValueError as exc:
                    assert 'missing explicit dependency' in str(exc)
                else:raise AssertionError('silent endorsement')
                count=len(l.r['trusted_reviews'])
                approved=approve(FINAL,claim,ref,[review])
                assert len(l.r['trusted_reviews'])==count+1
                row.update(approved=approved,normal_review_failed=True,copied=edge['read_id'],depends=review,
                      destination=t['head'],actual=actual,source=edge['head'],span=edge['location'])
                return evidence(op='check',path=FINAL)
            def final(l,o,m):
                x=receive(o)['result']
                assert x['state']=='verified' and x['basis']==claim and state(FINAL)['state']=='verified'
                # This group is deliberately independent of the original order.
                # The upstream limit can only be supplied through its parent.
                assert [[p['path'] for p in b] for b in x['sources']]==[[POLICY]]
                return say('上限已交接。')
            run_script(l,GOAL,[obtain,rules,write,witness,final])
        consumer(a,'交接一',PHRASE)
        # Same received memo, but the next output has different content and a
        # separate complete witness. It is not a semantic downstream decision.
        def note(l,o,m):
            r=receive(o)['result'];assert r['text']==NOTE+'\n'
            return compose(OTHER_FILE,NOTE)
        def logs(l,o,m):
            row=l.r['edits'][-1];assert row['name']==OTHER_FILE
            assert row['work_returns'] and all(v['binding']=='observed' for v in row['work_returns'])
            review=approve(OTHER_FILE,NOTE,pointer('库房.md',NOTE+'\n'))
            outcomes.append(dict(operation='unrelated',review=review,head=row['head']))
            return evidence(op='check',path=OTHER_FILE)
        z=run_script(l,GOAL,[evidence(op='check',path=FIRST),evidence(op='open',path='库房.md'),note,logs,say()])
        assert receive(z[-1])['result']['basis']==NOTE
        l.stop();op.restart();l.start();new=l.open()
        def consumer_cold(l,o,m):
            assert not outs(o) and PHRASE not in js(o)
            for path in (FIRST,FINAL,OTHER_FILE):
                rd=state(path);assert rd['state']=='verified' and rd['id']+'@'+rd['rev'] in views(o)[0]
            return evidence(op='check',path=FINAL)
        z=run_script(l,GOAL,[consumer_cold,say()])
        assert receive(z[-1])['result']['basis']==PHRASE
        outcomes.append(dict(operation='after-restart',thread=new,read=receive(z[-1])['id']))
        def hold(l,o,m):
            x=receive(o);assert x['result']['state']!='verified' and 'basis' not in x['result']
            assert state(FINAL)['state']=='changed'
            # The second change happens to share the scheduling word with
            # the task. Do not convert low lexical overlap into an approval.
            assert state(OTHER_FILE)['state']==('verified' if op.version==1 else 'changed')
            outcomes.append(dict(operation='hold',at=op.version,call=x['id'],unrelated=state(OTHER_FILE)['rev']))
            return evidence(op='check',path=OTHER_FILE)
        def recheck():
            z=run_script(l,GOAL,[evidence(op='check',path=FINAL),hold,say()])
            result=receive(z[-1])['result']
            if op.version==1:assert result['basis']==NOTE
            else:assert result['state']!='verified' and 'basis' not in result
        # Edit only the upstream work product. Public originals do not change.
        amended=writer('复核新版',PHRASE)
        assert amended!=a
        recheck()
        later=l.open();consumer(amended,'交接二',PHRASE)
        # Now change only the original permit. No product file is edited.
        put(l,2,{**SOURCE,ORDER:ALT+'\n'})
        recheck()
        # The original owner must inspect the newly highlighted permit too.
        # This recheck is measured, not retroactively counted as a true change.
        l.open(resume=recipient)
        def verify_again(l,o,m):
            public=receive(o)
            assert public['result']['text']==ALT+'\n'
            pin=pointer('库房.md',NOTE+'\n')
            try:approve(OTHER_FILE,NOTE,pin)
            except ValueError as exc:assert 'unexamined amendment' in str(exc)
            else:raise AssertionError('old proof cleared a newly recognized change')
            old=next(x for x in l.r['edits'] if x['name']==OTHER_FILE)
            review=op.confirm(OTHER_FILE,'trusted-owner-fixture','复核新许可和库房原件，观测上限不改变编目口径。',NOTE,[[0]],
                    owner_spans=[pin,pointer(ORDER,ALT+'\n')],revision=old['head'])
            outcomes.append(dict(operation='costly-restoration',thread=l.thread,review=review,
                 held_without_new=True,new_source_read=public['id'],same_body=old['head']))
            return evidence(op='check',path=OTHER_FILE)
        z=run_script(l,GOAL,[evidence(op='open',path='库房.md'),evidence(op='open',path=ORDER),verify_again,say()])
        assert receive(z[-1])['result']['basis']==NOTE and state(OTHER_FILE)['state']=='verified'
        updated=writer('时段修订',ALT)
        last=l.open();consumer(updated,'交接三',ALT)
        assert len({written,recipient,new,later,last})==5
        # No release or old private conversation is needed to perform the
        # second recovery check. Exact dialogue permission stays separate.
        l.stop();op.restart();l.start();other=l.open()
        z=run_script(l,GOAL,[evidence(op='check',path=FINAL),say()])
        assert not outs(z[0]) and receive(z[-1])['result']['basis']==ALT and PHRASE not in js(z[0])
        z=run_script(l,'统计实际已经完成的时长。',[evidence(op='check',path=FINAL,query=GOAL),say()])
        t=receive(z[-1])
        assert t['result']['state']!='verified' and 'basis' not in t['result']
        outcomes.append(dict(operation='different-goal',declined=t['id'],held_in_context=ALT in js(outs(z[-1]))))
        verify_views(l)
    return l.r

def audit(r):
    assert verify_one(r)==0 and not any(t.get('billing_id') for t in r['requests'])
    x=r['v4r2']
    assert x['version']==VERSION and not x['missed'] and len(r['fresh_interpreter'])==2 and len(r['exits'])==3
    assert [p['manifest'] for p in r['published']]==[digest_map(SOURCE),digest_map({**SOURCE,ORDER:ALT+'\n'})]
    assert [q['monitored'] for q in x['active_roots']]==[0,1,1]
    assert [v['phase'] for v in r['intake']]==[z['snapshot']['generation'] for z in r['feed']]
    acts=r['steps_52'];issued=[m for m in acts if m['operation']=='issued']
    copied=[m for m in acts if m['operation']=='reused']
    holds=[m for m in acts if m['operation']=='hold']
    assert [c['actual'] for c in copied]==['交接一。'+PHRASE,'交接二。'+PHRASE,'交接三。'+ALT]
    assert [a['at'] for a in holds]==[1,2] and len({a['unrelated'] for a in holds})==1
    assert len({a['thread'] for a in copied})==len(issued)==3
    byid={a['id']:a for a in r['dynamic']}
    marks={e['read_id']:e for e in x['returned']}
    approvals={a['review']:a for a in r['trusted_reviews']}
    for i,(writer,q) in enumerate(zip(issued,copied,strict=True)):
        m=marks[q['copied']]
        assert m['node']==key(FIRST) and m['call']==q['read'] and m['reader']==q['thread']
        assert m['review']==writer['review']==q['depends'] and m['head']==q['source']
        rcv=r['requests'][m['ordinal']]
        assert m['request']==rcv['request']['input_hash'] and m['call'] in rcv['request']['output_ids']
        ev=byid[m['call']]
        assert m['response']==fp(ev['result']) and m['returned']==fp(writer['claim'])
        assert ev['result']['basis']==writer['claim'] and ev['thread']==m['reader'] and ev['turn']==m['turn']
        e=next(v for v in x['obligations'] if v['read_id']==q['copied'] and v['head']==q['destination'])
        assert e['target']==key(FINAL) and e['recorded']>rcv['done'] and e['binding']=='review'
        assert q['normal_review_failed'] and q['actual'][slice(*q['span'])]==writer['claim']
        assert approvals[q['approved']]['depends']==[writer['review']] and approvals[q['approved']]['source']==[[POLICY]]
        if i<2:
            assert byid[holds[i]['call']]['result']['state']!='verified'
            assert 'basis' not in byid[holds[i]['call']]['result']
    effects=[(n['phase'],n['origin'],p['prior'],p['target']) for n in x['impact'] for p in n['affected']]
    assert effects==[(1,'work-product',key(FIRST),key(FINAL)),(2,'publication',key(FIRST),key(FINAL))]
    assert acts[-1]['operation']=='different-goal' and byid[acts[-1]['declined']]['result']['state']!='verified'
    assert [e['name'] for e in r['edits']].count(OTHER_FILE)==1
    assert len([n for n in x['obligations'] if n['binding']=='observed' and n['target']==key(OTHER_FILE)])==1
    assert [q['when'] for q in r['rechecks'] if q['name']==OTHER_FILE]==[2]
    notices=[n for n in x['review_queue'] if n['node']==key(OTHER_FILE)]
    assert len(notices)==1 and notices[0]['needs_review'] and not notices[0]['can_authorize']
    assert notices[0]['source']==ORDER and notices[0]['signals']==['本周']
    extra=next(m for m in acts if m['operation']=='costly-restoration')
    assert extra['held_without_new'] and byid[extra['new_source_read']]['result']['text']==ALT+'\n'
    assert extra['same_body']==next(q['head'] for q in r['edits'] if q['name']==OTHER_FILE)
    assert extra['thread']==next(w['thread'] for w in r['persistent'] if w['resume'])
    assert approvals[extra['review']]['source']==[['库房.md']]
    return dict(processes=len(r['exits']),threads=len(set(m['thread'] for m in r['persistent'])),requests=len(r['requests']),model_calls=0,
         old_or_changed=2,temporarily_held_unrelated=1,added_review=1,wrong_rewrite=0,unrecovered=0,exact_copy_obligations=len(copied),rejections_missing_parent=len(copied),
         avoid_certifying_action=True,preserved_in_history=acts[-1]['held_in_context'],cold=2,
         bookkeep_ns=sum(x['timings'].values()),storage=r['archive_cost'])
def main(stage,label):
    d=new(label);l=Lab(stage,'D',label='Dfulldep')
    try:
        r=chain(l)
        save(d,'D',r);s=audit(get(d/'D.json'));save(d,'audit',s);print(s)
    except Exception as e:
        v=dict(kind=type(e).__name__,stack=tracepoint(e),edits=[(z['name'],len(z.get('work_returns',[]))) for z in l.r['edits']],
           steps=[v['operation'] for v in l.r.get('steps_52',[])],failed=l.r.get('failures',[]),
           last=[(p['tool'],p['ok'],p['result'].get('state')) for p in l.r['dynamic'][-3:]],
           rechecks=[a['name'] for a in l.r.get('rechecks',[])],marks=l.r.get('v4r2',{}).get('impact'))
        save(d,'failure',v);print(type(e).__name__,tracepoint(e),flush=True);raise
