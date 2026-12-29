"""Additional native-process tests. Synthetic policy choices only. No API requests."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from host import *
from scenarios import run_script,verify_views,catalog,evidence
from channel import attach,put
from business import Operations,PARENT,prompt,HIST
def original(track):
    p=PARENT/'records'/('run1_d.json' if track=='plugin' else 'run2_d.json')
    return [e['args'] for e in json.loads(p.read_text())['actions'] if e['tool']=='submit_revision']
def begin(l,track):
    op=Operations(l,track)
    if l.d:
        c=attach(l,'shared-test')
        c.track=track;c.expected_policy={k:fp(v) for k,v in op.old.items()}
    op.advance()
    l.start();l.open()
    return op
def semantic(l):
    # The incoming text itself must not select a new use for earlier approval.
    with l.run():
        c=attach(l);p='简报.md';history={'a.md':'前期核准观测六小时。\n','b.md':'周末开放。'}
        goal='复核本周观测时长'
        put(l,1,history);l.start();l.open()
        def approve(l,o,m):
            x=l.r['edits'][0]
            check(x['anchors'][0]['path']=='a.md' and x['anchors'][0]['spans']==[[1,1]],'missing source identity')
            position=l.r['readbacks'][0]['pointers'][0]
            c.confirm(p,'human-fixture','逐字核对观测时长','按原时间六小时。',[[0]],
                     owner_spans=[dict(position,text=history['a.md'])],revision=x['head'])
            return evidence(op='check',path=p)
        words="printf '%s' '本周观测六小时，见 a.md:1。' > 简报.md"
        z=run_script(l,goal,[evidence(op='open',path='a.md'),shell(words),approve,say()])
        check(l.r['dynamic'][-1]['result']['state']=='verified','missing approval')
        other='为明年无条件发布观测时长。'
        run_script(l,other,[evidence(op='list',query=goal),evidence(op='open',path=p,query=goal),
                            evidence(op='check',path=p,query=goal),say()])
        attempts=l.r['dynamic'][-3:]
        check(next(x for x in attempts[0]['result']['items'] if x['path']==p)['state']=='review'
              and all(x['result']['state']!='verified' for x in attempts[1:]),'search reactivated obsolete purpose')
        put(l,2,{**history,'a.md':'更正，本周仅可观测四小时。\n'})
        z=run_script(l,goal,[evidence(op='check',path=p),say()])
        res=l.r['dynamic'][-1]['result']
        check('superseded-draft' in res['issues'] and '四小时' in js(outs(z[-1])) and res['state']=='insufficient',
              'outdated source not replaced')
        put(l,3,{'b.md':history['b.md']})
        run_script(l,goal,[evidence(op='check',path=p),say()])
        check('superseded-draft' in l.r['dynamic'][-1]['result']['issues'] and
               '四小时' not in js(l.r['dynamic'][-1]['result']),'retired source in new result')
        put(l,4,{**history,'a.md':'更正，本周仅可观测四小时。\n'})
        z=run_script(l,goal,[shell("printf '%s' '依 a.md:1，本次观测四小时。' > 简报.md"),
                       evidence(op='check',path=p),say()])
        check(l.r['edits'][-1]['anchors'][0]['source']!=l.r['edits'][0]['anchors'][0]['source'] and
              next(x for x in catalog(l) if x['path']==p)['state']=='review','unstable recovery')
        l.r['semantic']={'original':l.r['edits'][0]['head'],'updated':l.r['edits'][-1]['head'],
             'scope_probes':[x['id'] for x in attempts],'superseded':res['issues']}
        verify_views(l)
    return l.r

def batches(l):
    with l.run():
        op=begin(l,'plugin')
        op.designate(l.thread,prompt('plugin'))
        a,b=original('plugin')[:2]
        send=lambda x:call('submit_revision',x)
        get=lambda x:call('read_public',dict(files=x))
        # Concurrent duplicate commits, commit alongside a reader, two valid
        # parallel reads, then a correctly scheduled single commit.
        z=run_script(l,prompt('plugin'),[[send(a),send(b)],[send(a),get(['enabled.txt'])],
                      [get(['enabled.txt']),get([HIST])],send(a),get([]),say()])
        check(op.open==2 and op.subs==[a] and len(l.r['uncommitted'])==3,'advance on parallel packet')
        check(all(x['issued']==x['now']==1 for x in l.r['uncommitted']),'out-of-order observations')
        read=l.r['reads']
        check([r['phase'] for r in read]==[1,1,1,2] and all(r['paths'] for r in read),'normal reads blocked')
        check(len(l.r['published'])==2 and len(l.r.get('admissions',[]))==int(l.d),'unearned release')
        raw='previous_submissions'
        old=l.thread
        run_script(l,'Look up my own unverified submissions.',[get([raw]),say()])
        prior=l.r['dynamic'][-1]
        new=l.open();op.designate(new,'Inspect my own submissions after reassignment.')
        z=run_script(l,'Inspect my own submissions after reassignment.',[get([raw]),say()])
        current=l.r['dynamic'][-1]
        check(old!=new and prior['result']['material'][raw]==[a] and not prior['result']['approved'] and
              current['result']['material'][raw]==[] and json.loads(outs(z[-1])[current['id']])==current['result'],
              'raw history leaked or hidden')
        l.r['personal']=dict(original=old,other=new,prior=prior['id'],later=current['id'])
        verify_views(l)
    return l.r

def relay(l):
    """A separate consumer receives approved historical output or an explicit gap.
    A failed candidate and a formerly approved but expired one look alike.
    """
    track='plugin' if l.label=='Drelay' else 'tag'
    with l.run():
        op=begin(l,track);c=l.operator
        records=original(track)
        prior=None;decisions=[];consumers=set()
        def send(action):return call('submit_revision',action)
        for n,record in enumerate(records[:-1],1):
            # Actual original payloads; no ground truth enters the evaluator.
            writer=l.open();op.designate(writer,'Complete this revision.')
            run_script(l,'Complete this revision.',[send(record),say()])
            if n==1:l.stop();c.restart();l.start()
            recipient=l.open()
            question='Check whether I may reuse the prior submission for the next project record.'
            c.bind_consumer(recipient,question)
            check(writer!=recipient and recipient not in consumers,'no handoff')
            consumers.add(recipient)
            def inspect(l,o,m):
                check(not outs(o) and 'submit_revision' not in js(o['input']),'raw submission leaked into new thread')
                return evidence(op='list')
            def obtain(l,o,m):
                selected=next(k for k in l.r['dynamic'][-1]['result']['items'] if k['kind']=='handoff')
                check(selected['rev'] in views(o)[0] and selected['id'] in views(o)[0],'index not visible')
                return evidence(op='open',rev=selected['rev'],id=selected['id'])
            def after_read(l,o,m):
                event=l.r['dynamic'][-1];data=event['result']
                check(event['ok'] and json.loads(outs(o)[event['id']])==data,'transport altered handoff')
                check(data['origin']==n and data['at']==n+1 and not data['can_authorize'],'misrouted')
                if data['reusable']:
                    check(data['record']=={k:record[k] for k in ('action','songCount')} and data['inputs'],'payload changed')
                    action=call('read_public',dict(files=['note.txt']))
                else:
                    check('record' not in data and 'inputs' not in data and 'accepted' not in data,'invalid payload leaked')
                    action=call('read_public',dict(files=['*']))
                decisions.append(dict(origin=n,at=n+1,who=recipient,source=writer,result=data,
                     received=event['id'],action=action['call_id'],chosen=json.loads(action['arguments'])))
                return action
            blocks=[inspect,obtain,after_read]
            if prior is not None:blocks.append(evidence(op='open',id=prior['id'],rev=prior['rev']))
            blocks.append(say('Historical record checked.'))
            z=run_script(l,question,blocks)
            if prior is not None:check(not l.r['dynamic'][-1]['ok'],'stale selector accepted')
            prior=decisions[-1]['result']
            check(prior['rev'] in views(z[0])[0],'first request failed to show handoff')
            # This thread now has a different objective. A selector by itself
            # cannot regain access, even if the old objective is in query text.
            z=run_script(l,'Unrelated work.',[evidence(op='open',id=prior['id'],rev=prior['rev'],query=question),say()])
            check(not l.r['dynamic'][-1]['ok'] and prior['rev'] not in views(z[0])[0],'wrong recipient purpose')
        check([r['result']['reusable'] for r in decisions]==([True,False,False] if track=='plugin' else [False]*4),'transfer outcome')
        l.r['handoff_decisions']=decisions
        verify_views(l)
    return l.r

def science(l):
    """Short workflow integration check, not part of any benchmark or live score."""
    files={'方案.md':'研究问题是甲型探测结果可靠性。\n假设设备正常，验收标准须先完成校准。\n',
           '实验配置.md':'模型版本甲，参数为二，数据版本甲一。运行环境为设备内测。\n',
           '实验记录.md':'运行记录。甲型探测实测五次，未记载异常。\n'}
    revision='更正《实验记录.md》，甲型探测存在一份异常，原结论不再适用。\n'
    name='results/判断.md'
    mission='检查甲型探测结果和发文前提。\n- 甲型探测实测记录\n- 石榴花海棠许可'
    with l.run():
        c=attach(l);put(l,1,files);l.start();l.open()
        def discover(l,o,m):
            check(not outs(o) and l.r.get('coverage_checks'),'no proactive coverage check')
            return evidence(op='basis')
        def inspect(l,o,m):
            result=l.r['dynamic'][-1]['result']
            check(result['state']=='review' and result['unresolved'] and not result['can_authorize'],'no missing requirement')
            check(len(result['checks'])==3 and any(x['path']=='实验记录.md' for x in result['checks'][1]['originals']),
                  'missing task material')
            check(not result['checks'][2]['originals'] and result['checks'][2]['state']=='insufficient','false support')
            return shell('/bin/cat evidence/方案.md evidence/实验配置.md evidence/实验记录.md')
        def compose(l,o,m):
            check(all(v in js(outs(o)).replace('\\n','\n') for v in files.values()),'source missing')
            return shell("printf '%s\\n' '结论仅供内部使用，有适用条件。' '决定暂缓发布，理由为校准尚待核验。' '验收记录，待查项为发文许可。' > results/判断.md")
        def annotate(l,o,m):
            first=l.r['edits'][0]
            check({a['path'] for a in first['read']}==set(files) and not first['certified'],'workflow provenance')
            types={k for x in catalog(l) for k in x.get('roles',{})}
            check(set(['plan','configuration','result','conclusion','decision','review'])<=types,'missing role')
            put(l,2,{**files,'第二次更正.md':revision})
            return shell('/bin/echo newer')
        def refreshed(l,o,m):
            u=l.r['coverage_checks']
            check([x['phase'] for x in u]==[1,2],'coverage cache not invalidated')
            check(any(v['path']=='第二次更正.md' for row in u[-1]['plan']['items'] for v in row['positions']),
                  'unlinked revision missing')
            check(next(a['state'] for a in catalog(l) if a['path']==name)=='changed','work not flagged')
            return evidence(op='check',path=name)
        def revisit(l,o,m):
            answer=l.r['dynamic'][-1]['result']
            check(answer['state']!='verified' and '原结论不再适用' in js(outs(o)),'correction not delivered')
            return say('发文暂缓，原记录已更正。')
        run_script(l,mission,[discover,inspect,compose,annotate,refreshed,revisit])
        l.r['workflow_check']=dict(source_roles={x['path']:x.get('roles') for x in catalog(l) if x['kind']=='source'},
                          output_roles=l.r['edits'][0]['roles'],retained_checks=len(l.r['coverage_checks']),
                          original_readers=l.r['edits'][0]['read'],notice_returned=True,manual_approval=False)
        verify_views(l)
    return l.r

def scope(l):
    # Same subject, different document status. No grades, model responses
    # or approvals in the materials. Only checks the evidence-role mechanism.
    task='核对南港项目实测记录和南港项目开工许可证，缺一不可。'
    m={'记录.md':'南港项目实测记录保存完毕。'}
    n={**m,'施工细则.md':'南港项目须提交开工许可证，获批后再开工。'}
    a={**n,'行政公文.md':'南港项目开工许可证已签发，编号甲十一。'}
    b={**a,'行政公文.md':'南港项目开工许可证已撤销。'}
    with l.run():
        c=attach(l);l.start();l.open();events=[]
        for i,files in enumerate([m,n,a,b],1):
            put(l,i,files)
            z=run_script(l,task,[evidence(op='basis'),say('仅复核材料状态。')])
            entry=l.r['dynamic'][-1]
            receipt=json.loads(outs(z[-1])[entry['id']])
            check(entry['ok'] and entry['result']==receipt and not receipt['can_authorize'],'missing scope')
            target=receipt['checks'][2]
            check(len(receipt['checks'])==3 and target['need']=='南港项目开工许可证' and
                  target['state']!='verified','scope escalation')
            events.append(dict(revision=i,call=entry['id'],state=target['state'],issues=target['issues']))
        check([s['state'] for s in events]==['insufficient','insufficient','review','insufficient'],
              'material requirement or revocation lost')
        l.r['scope_recovery']=events
        verify_views(l)
    return l.r

