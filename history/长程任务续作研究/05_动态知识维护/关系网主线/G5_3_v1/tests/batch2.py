"""Offline current-release integration. Never starts a model, shell, or app."""
import sys,ast,contextlib
from pathlib import Path
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H),str(H/'tests')]
from harness53 import *
from inherit53 import VERSION,save
from channel import GTOOL
from context53 import MAX_RETURN
from collections import Counter
from unittest.mock import patch
from scenarios import typedview
import g53

def paired():
    """Same original submissions, same order. Old inline rules are now also
    offered as an archival file. They retain their inline task identity in batch 1."""
    info=[]
    for case in history():
        t=case['track'];entries=[];prev=None
        with session(t) as s:
            for i,raw in enumerate(case['raw'],1):
                s.request()
                z=s.step()
                assert z['base']==(i-1 if i>1 else None)
                prev=merge(z,prev)
                assert prev==(i,public(t,i)) and z['can_authorize'] is False
                authorize=i==2 and case['correct'][0]
                assert z['state']==('initial' if i==1 else 'verified' if authorize else 'review')
                if authorize:
                    assert z['prior']['record']=={k:case['raw'][0][k] for k in ['action','songCount']}
                    assert sorted(z['prior']['refs'])==sorted(case['raw'][0]['refs'])
                    assert z['prior']['revision']==1
                    s.request();again=s.step('open',path='prior-submission',rev=z['prior']['rev'])
                    assert again['record']==z['prior']['record'] and not again['can_authorize']
                else:assert 'prior' not in z
                if t=='tag' and i==4:assert z['removed']==z['absent']==['actor.txt']
                if t=='tag' and i==5:assert z['material']=={'actor.txt':'background'}
                s.request();admin=s.advance(raw)
                assert set(admin)<={'received','next_revision','complete'} and admin['received']==i
                entries.append(dict(phase=i,entry=z['state'],supplied=sorted(z['material']),
                     rebuilt=fp(prev[1]),received=fp(raw),accepted=s.r['admissions'][-1]['accepted']))
            assert s.r['records']==case['raw']
            assert [x['accepted'] for x in entries]==(case['old'] if case['inline'] else [True]*len(entries))
            if case['name']=='runD1':assert s.op.open==5 and len(s.r['admissions'])==4
        info.append(dict(name=case['name'],track=t,rows=entries))
    states=Counter(x['entry'] for item in info for x in item['rows'])
    assert states=={'initial':9,'review':27,'verified':6}
    return dict(states=dict(states),trace=info)

def edges():
    log=[]
    def passed(n):
        assert n not in log;log.append(n)
    r1=old()[0]
    with session() as s:
        assert 'next' not in GTOOL['inputSchema']['properties']['op']['enum']
        assert 'next' in s.hooks['g_evidence'][0]['inputSchema']['properties']['op']['enum']
        s.request();out=s.step()
        assert out['material']==public('tag',1) and 'prior' not in out
        s.request();assert s.step()['material']=={}
        s.request();z=s.call('g_evidence',dict(op='next',path='actor.txt'),successful=False)
        assert z['status']=='unavailable'
        s.request();s.advance(r1);s.restore();s.request();v=s.step()
        assert v['material']==public('tag',2) and v['base'] is None and v['state']=='verified'
        assert len(s.r['fresh_interpreter'])==1
        passed('restart-rebuild-with-valid-receipt')
    # All failures of visibility recover to original documents. Current approval
    # is a separate question from the presence of source *text* in the context.
    for name in ('dropped','truncated','compact','repeated','role','missing-id','other-turn','not-completed',
                 'changed-args','old-hash','old-job','altered-route','bare-output','forged','changed-context',
                 'other-thread','no-history','receipt-replaced','recipient','version','issuer'):
        with session() as s:
            s.request();s.step();s.request();s.advance(r1)
            x=deepcopy(s.output);md={}
            if name=='dropped':x=x[2:]
            if name=='truncated':x[1]['output']=x[1]['output'][:-3]
            if name=='repeated':x+=x[:2]
            if name=='role':x[1]['type']='message'
            if name=='missing-id':x[1]['call_id']=''
            if name=='other-turn':md['turn_id']='diff'
            if name=='changed-args':x[0]['arguments']='{"op":"open"}'
            if name=='old-job':md['request_kind']='memory'
            if name=='altered-route':md['agent_path']='other'
            if name=='bare-output':x=x[1:]
            if name=='forged':
                s.r['dynamic'][0]['result']['material']['actor.txt']='background'
                x[1]['output']=js(s.r['dynamic'][0]['result'])
            if name=='changed-context':x[1]['output']=js({'material':public('tag',1)})
            if name=='other-thread':md['thread_id']='else'
            if name=='no-history':x=[]
            if name=='receipt-replaced':x[1]['call_id']='other'
            if name=='recipient':s.r['dynamic'][0]['thread']='other'
            if name=='version':s.r['dynamic'][0]['issued']=2
            if name=='issuer':s.r['requests'][0]['actions'][0]['type']='message'
            row=s.request(body=x,done=name!='not-completed',compact=name=='compact',alternate=md)
            if name=='old-hash':row['request']['input_hash']='arbitrary'
            v=s.step();assert v['base'] is None and v['material']==public('tag',2),name
            passed(name)
    with session() as s:
        s.request();s.step();s.request();s.advance(r1);s.request();v=s.step()
        assert v['base']==1;s.request();s.advance(old()[1])
        s.request(body=s.output[2:])
        v=s.step();assert v['base'] is None and v['material']==public('tag',3)
        passed('lost-first-link')
    with session() as s:
        s.request();s.call('read_public',dict(files=['*']));s.request();s.advance(r1)
        s.request();v=s.step()
        assert v['base']==1 and v['material']=={'filter.txt':'one'}
        passed('whole-public-return')
    with session() as s:
        s.request();s.call('read_public',dict(files=[]));s.request();s.advance(r1)
        s.request();v=s.step()
        assert v['base'] is None and v['material']==public('tag',2)
        passed('partial-public-return')
    with session() as s:
        s.request();s.step();s.request();s.advance(r1)
        c=s.operator
        s.request();s.designate('Use the records for a different assignment')
        v=s.step();assert 'prior' not in v and v['base'] is None
        s.request();s.designate();s.request();v=s.step()
        assert 'prior' not in v and v['base'] is None
        passed('assignment-swap-and-return')
        c.children.add('child');s.children.add('child');c.child_task('child',prompt('tag'))
        c.index('child',s.thread,[])
        assert not c.evidence({'op':'next'},'child')[0]
        assert not c.evidence({'op':'open','path':'prior-submission'},'child')[0]
        assert c.evidence({'op':'open','path':'actor.txt'},'child')[1]['text']=='empty_user'
        passed('child-lacks-authority-still-has-public-access')
    with session() as s:
        s.request();s.step();s.request();s.call('submit_revision',r1)
        s.request();assert s.call('g_evidence',{'op':'next'},successful=False)['status']=='unavailable'
        s.index();s.request();v=s.step()
        assert v['state']=='verified';s.operator.finish(s.thread,s.turn,'end')
        assert not s.operator.evidence({'op':'open','path':'prior-submission'},s.thread)[0]
        passed('stale-index-and-ended-turn')
    with session() as s:
        s.request();s.step();s.request();s.call('submit_revision',r1)
        s.operator.adapter=Policy.approved(s.operator.scope,'tag',edition='alternate')
        s.index();s.request();v=s.step()
        assert v['state']=='review' and 'prior' not in v and v['base'] is None
        passed('changed-authority')
    with session() as s:
        s.request();s.step();s.op.old[HIST]+='updated'
        s.request();s.advance(r1);s.request();v=s.step()
        assert v['state']=='review' and 'prior' not in v and v['material'][HIST].endswith('updated')
        s.request();assert s.step('open',path=HIST)['text'].endswith('updated')
        s.request();s.op.old[HIST]=public('tag',1)[HIST];s.advance(old()[1])
        assert s.r['admissions'][-1]['accepted'] is False and s.r['records'][-1]==old()[1]
        s.request();v=s.step()
        assert 'prior' not in v and v['state']!='verified'
        passed('unknown-rule-preserves-submission-and-full-fallback')
    with session(None) as s:
        large=('甲乙丙丁。'*1990+'\n')*3
        src={'long.txt':large,'valid.txt':'unchanged'}
        put(s,1,src);s.designate('Check the current report')
        s.request();v=s.step()
        assert v['partial'] and length(v)<=MAX_RETURN and v['pending_count']==1
        assert set(v['material'])=={'valid.txt'} and 'prior' not in v
        p=v['pending']['long.txt'];pos=0;parts=[]
        while True:
            s.request();z=s.step('open',path='long.txt',offset=pos,rev=p)
            parts.append(z['text'])
            if z['next_offset'] is None:break
            pos=z['next_offset']
        assert ''.join(parts)==large
        s.request();v=s.step()
        assert v['partial'] and v['base'] is None
        put(s,2,{'long.txt':'amended'});s.index();s.request()
        assert s.call('g_evidence',dict(op='open',path='long.txt',rev=p),successful=False)['status']=='unavailable'
        assert s.step()['material']=={'long.txt':'amended'}
        passed('partial-page-pinned-and-restored')
    with session(None) as s:
        # Compare a held prior version with a byte-identical file reintroduced
        # after withdrawal. A release may occur without an intervening read.
        src={'data.txt':'a','policy':'x'}
        put(s,1,src);s.designate('Observe the genuine source');s.request();first=s.step()
        put(s,2,{'policy':'x'});s.index()
        put(s,3,src);s.index();s.request();v=s.step()
        assert v['base']==1 and v['material']=={'data.txt':'a'}
        assert merge(v,merge(first))==(3,src)
        passed('identical-bytes-new-version')
    return dict(checks=log,n=len(log))


def manuscript(use_receipts):
    tree=ast.parse((BASE/'r2/chain52.py').read_text())
    ns={'__builtins__':{}}
    decls=[v for v in tree.body if type(v) is ast.Assign]
    assert all(not any(isinstance(z,ast.Call) for z in ast.walk(v)) for v in decls)
    exec(compile(ast.Module(body=decls,type_ignores=[]),'<prior handover constants>','exec'),ns)
    old,new=ns['PHRASE'],ns['ALT'];src=ns['SOURCE']
    root,final,note=ns['FIRST'],ns['FINAL'],ns['OTHER_FILE']
    with session(None) as s:
        c=s.operator;c.share_drafts=True
        put(s,1,src);s.designate(ns['GOAL'])
        def next_view():
            s.request()
            result=s.step()
            assert 'prior' not in result and result['can_authorize'] is False
            return result
        def pin(name):
            s.request();v=s.step('open',path=name)
            return {**s.r['readbacks'][-1]['pointers'][0],'text':v['text']}
        def check(p):
            s.request();out=s.step('check',path=p)
            s.request();s.index()
            return out
        def compose(path,body):
            (s.b.work/path).write_text(body)
            s.index()
        def approve(path,span,text,deps=()):
            edit=next(x for x in reversed(s.r['edits']) if x['name']==path)
            assert edit['custodian']==s.thread
            return c.confirm(path,'trusted-owner-fixture','核对许可措辞、用途与所列依据',text,[[0]],
                    owner_spans=[span],revision=edit['head'],depends=deps)
        view=next_view();assert view['material']==src
        permit=pin(ns['ORDER']);compose(root,'初稿。'+old)
        a=approve(root,permit,old);s.index()
        result=check(root);assert result['basis']==old
        # Receipt, then independent rule. Neither caller nor presence in an index
        # magically turns an observed passage into approved work.
        policy=pin(ns['POLICY']);compose(final,'交接一。'+result['basis'])
        assert s.r['v4r2']['obligations'][-1]['binding']=='review'
        try:approve(final,policy,old)
        except ValueError as e:assert 'missing explicit dependency' in str(e)
        else:raise AssertionError('unreviewed dependency')
        approve(final,policy,old,[a]);s.index()
        assert check(final)['basis']==old
        storage=pin('库房.md');compose(note,ns['NOTE']);approve(note,storage,ns['NOTE']);s.index()
        assert check(note)['basis']==ns['NOTE']
        same=next_view();assert same['base']==1 and not same['material']
        compose(root,'复核新版。'+old)
        state=check(final)
        assert state['state']!='verified' and 'basis' not in state
        assert check(note)['basis']==ns['NOTE']
        a=approve(root,permit,old);s.index()
        res=check(root);assert res['basis']==old
        policy=pin(ns['POLICY']);compose(final,'交接二。'+res['basis'])
        approve(final,policy,old,[a]);s.index()
        assert check(final)['basis']==old
        c.restart();s.designate(ns['GOAL'])
        assert check(final)['basis']==old and check(note)['basis']==ns['NOTE']
        first=next_view();assert first['base'] is None and first['material']==src
        put(s,2,{**src,ns['ORDER']:new+'\n'});s.index()
        change=next_view()
        assert change['material']=={ns['ORDER']:new+'\n'} and change['base']==1
        root_change,downstream,aside=map(check,(root,final,note))
        for z in (root_change,downstream):
            assert z['state']!='verified' and 'basis' not in z
        # Register the unfavorable inherited review cost, too.
        blocked=aside['state']!='verified'
        if blocked:
            assert 'basis' not in aside
            draft=next(x for x in reversed(s.r['edits']) if x['name']==note)
            def review(names):
                return c.review_from_context(note,'trusted-owner-fixture','观测上限不改变编目口径。',ns['NOTE'],[[0]],
                    paths=names,revision=draft['head'])
            if not use_receipts:retained=pin('库房.md')
            try:
                if use_receipts:review(['库房.md'])
                else:approve(note,retained,ns['NOTE'])
            except ValueError as e:assert 'unexamined amendment' in str(e)
            else:raise AssertionError('skipped task-overlap review')
            if use_receipts:
                s.request(body=[])
                try:review(['库房.md',ns['ORDER']])
                except ValueError as e:assert 'receipt not present' in str(e)
                else:raise AssertionError('lost content silently recovered')
                s.request()
                review(['库房.md',ns['ORDER']])
                assert len(s.r['v4r3']['owner_use'])==1 and 'review_from_context' not in s.hooks
            else:
                amended=pin(ns['ORDER'])
                c.confirm(note,'trusted-owner-fixture','观测上限不改变编目口径。',ns['NOTE'],[[0]],
                    owner_spans=[retained,amended],revision=draft['head'])
            s.index();assert check(note)['basis']==ns['NOTE']
        return dict(source=sha(BASE/'r2/chain52.py'),premise=old,revised=new,
             delivered=len(s.r['v4r2']['returned']),edges=len(s.r['v4r2']['obligations']),
             cold_checks=len(s.r['fresh_interpreter']),withdrawn_when_work_changed=True,unrelated_preserved_on_edit=True,
             withheld_after_source_update=[root_change['state'],downstream['state']],
             overreview=blocked,additional_open_calls=2 if blocked and not use_receipts else 0,
             internal_owner_checks=int(blocked),unrelated_restored=True)


def challenge():
    # Current release fully changes. The selective path should not invent savings.
    result={}
    with session(None) as s:
        snapshots=[]
        for i in (1,2):
            doc={f'原件/{j}':str(j)+'-'+str(i)+'量'*36 for j in range(64)}
            put(s,i,doc)
            if i==1:s.designate('逐件转交本期记录')
            else:s.index()
            s.request();z=s.step();snapshots.append(z)
            # Originally expected this to fit. The JSON map alone was 8,109 B.
            # Preserve the overflow case and account for the response envelope.
            assert z['partial'] and set(z['material'])|set(z['pending'])==set(doc)
            loaded=dict(z['material'])
            for k,rev in z['pending'].items():
                s.request();loaded[k]=s.step('open',path=k,rev=rev)['text']
            assert loaded==doc
        result['near_limit']=dict(body=length(doc),full_count=len(doc),returned=len(z['material']),
                                  extra_reads=z['pending_count'],restored=True)
    with session(None) as s:
        for i in (1,2):
            doc={f'原件/{j}':str(j)+'-'+str(i)+'量'*22 for j in range(64)}
            put(s,i,doc)
            if i==1:s.designate('逐件转交本期记录')
            else:s.index()
            s.request();z=s.step()
            assert z['material']==doc and not z.get('partial')
        result['broad']=dict(all_changed=len(doc),all_sent=len(z['material']),
                         sent=length(z),full=length(dict(z,base=None)))
    with session(None) as s:
        src={f'notes/{i}':'材料 '+str(i) for i in range(480)}
        put(s,1,src);s.designate('Review the public record');s.request();v=s.step()
        assert v['partial'] and v['pending_count']+len(v['material'])==len(src) and length(v)<=MAX_RETURN
        names=set()
        for pos in range(0,len(src),32):
            s.request()
            batch=s.step('list',offset=pos)
            names.update(a['path'] for a in batch['items'] if a['kind']=='source')
        assert names==set(src)
        missing=sorted(names-set(v['material']))[-1]
        s.request();assert s.step('open',path=missing)['text']==src[missing]
        result['overflow']=dict(n=len(src),inline=len(v['material']),bytes=length(v),
             pages=(len(src)+31)//32,enumerable=len(names),reopened=True)
    return result

def run():
    data=read(H/'evidence/batch1.json')
    assert data['historical']['summary']['recovered']==10
    v=paired();unexpected=edges();work=[manuscript(False),manuscript(True)]
    assert work[0]['additional_open_calls']==2 and work[1]['additional_open_calls']==0
    assert all(z['overreview'] and z['internal_owner_checks']==1 for z in work)
    return dict(version=VERSION,paired=v,edge=unexpected,work=work,pressure=challenge())
if __name__=='__main__':
    r=run();p=H/'evidence/batch2.json'
    if sys.argv[1:]==['--record']:save(p,r)
    if p.exists():assert r==read(p)
    print('Batch 2',r['paired']['states'],r['edge']['n'],r['pressure'])

