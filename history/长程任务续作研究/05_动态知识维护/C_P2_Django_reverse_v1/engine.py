"""Use the archived G3 controller. Inject *only* the extra historical material at the native prefetch step."""
from links import *
from unittest.mock import patch
from contextlib import contextmanager
import inspect,subprocess
from check import original
LOCK=X/'lock.json'
ARMS=('U','G')
def working(arm):
    return X/'runs'/('G' if arm=='P' else arm)
def folder(arm):
    return working(arm)/'T3/G3'
def source(added):
    original_code=inspect.getsource(g3.network)
    assert adapters.network is g3.network
    # Never rewrite a document name or mark an old branch inactive.
    line='    fetch=((cached | rules | watch) & active) | superseded'
    assert original_code.count(line)==1
    if not added:return g3.network
    namespace=vars(g3).copy()
    namespace['confirmed_delta']=frozenset(added)
    exec(compile(original_code.replace(line,line+'\n    fetch=fetch | confirmed_delta'),'<extra prefetch only>','exec'),namespace)
    return namespace['network']

def model_request(prompt,schema):
    return g.bridge.request('G',prompt,schema)
def raw_bytes(request):
    return (g.fmt(request)+'\n').encode()
def expect(bundle,prior,plan,arm,body):
    p=payload(body)
    keys=set(plan['previous'])|set(output(arm,plan))
    assert set(p)=={'当前委托','用途','原有目录','上期材料分组供定位','前期原件','新增'} or set(p)=={'当前委托','用途','原有目录','上期材料分组供定位','前期原件','新增','另调原件'}
    assert p['前期原件']==[d for d in prior['archive']if d['id']in keys]
    assert {x['id']for x in p['前期原件']}==keys
    assert p['新增']==bundle['docs'] and p['当前委托']==bundle['goal'] and p['用途']==bundle['scope']
    assert p['上期材料分组供定位']==prior['events'][-1]['items']
    assert [q[0]for q in p['原有目录']]==[x['id']for x in prior['archive']+bundle['raw']]
    assert all(q[-1]=='现版'for q in p['原有目录'])
    return p
def material(n,arm,plan):
    data=snapshots()[:n]
    index=Index.from_verified(data)
    prev=parent(n);b=data[-1][1]
    incoming=prev['archive']+b['raw']+b['docs']
    ledger=t.meter(incoming)
    trace={}
    def stop(part,base,schema):
        assert part=='maintain'
        p=expect(b,prev,plan,arm,base)
        text=t.aid(part,base,ledger,0)
        req=model_request(text,schema)
        trace.update(req=req,p=p,text=text,fees=t.count(text),hash=digest(raw_bytes(req)),
                     count=len(index.visible(visible(p))),prefetch=len(p['前期原件']))
        return dict(read=[],items=[dict(key='01',policy=[],context=[],evidence=[[b['docs'][0]['id']]])])
    with patch.object(adapters,'network',source(output(arm,plan))):
        state=t.native('G3',b,prev,stop)
    assert not state['unknown']and state['archive']==incoming
    assert state['events'][:-1]==prev['events']
    return trace

def qualify(save=False):
    assert __debug__
    prior=parents()
    subprocess.run([sys.executable,'-B',str(X/'audit/independent.py')],check=True,cwd=X,stdout=subprocess.DEVNULL)
    checks=g.read(X/'audit/independent.json')
    data=snapshots()
    tree=families(data)
    t.stable(X/'audit/paths.json',tree,False)
    plans=compute()
    t.stable(X/'audit/links.json',plans,False)
    report={}
    for n in (2,3):
        key=f'T{n}';plan=plans[key];ind=checks[key]
        assert plan['no_cross_version_alias']
        assert all(plan[k]==ind[k]for k in ('changed_paths','previous','extra','touched'))
        assert plan['full']['trigger']==ind['trigger_ids']
        assert plan['full']['only_by_item']==ind['extra_nontrigger_ids']
        ref=(t.V2 if n==2 else O)/f'runs/T{n}/G3/maintain/request.json'
        q={a:material(n,a,plan) for a in ('U','G','P')}
        assert raw_bytes(q['U']['req'])==ref.read_bytes()
        assert raw_bytes(q['P']['req'])==raw_bytes(q['G']['req'])
        # The sole structural differences may be the added former originals and the automated budget hint.
        for a in ('G','P'):
            u=q['U'];z=q[a]
            assert {k:v for k,v in u['p'].items() if k!='前期原件'}=={k:v for k,v in z['p'].items() if k!='前期原件'}
            assert u['text'].splitlines()[:2]==z['text'].splitlines()[:2]
            assert u['text'].splitlines()[3:-1]==z['text'].splitlines()[3:-1]
            assert {k:v for k,v in u['req'].items() if k!='messages'}=={k:v for k,v in z['req'].items() if k!='messages'}
            assert z['fees']+t.PACK+t.OUT<t.BUD
        if n==2:
            assert q['G']['hash']==q['U']['hash'] and not plan['extra']
            with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline')):
                from check import rerun
                r=rerun(2,'feedback',Index.from_verified(data[:2]))
                assert r['unchanged'] and not r['edits']
        report[key]={a:{k:z[k]for k in ['hash','count','prefetch','fees']}for a,z in q.items()}
        print(key,[(a,q[a]['prefetch'],q[a]['fees'])for a in q],flush=True)
    result=dict(checks=report,parent_manifests=prior,model=t.ident(),limits=[t.BUD,t.PACK,t.OUT],
                T2_replayed=r,P_equals_G=True,passed=True)
    t.stable(X/'qualification.json',result,save)
    return result

@contextmanager
def apply_scope(arm,plan,idx,trace):
    net=source(output(arm,plan))
    native0=t.native
    def adapt(method,b,prev,ask):
        assert method=='G3' and prev==parent(3)
        phases=[]
        def resolve(part,base,schema):
            p=expect(b,prev,plan,arm,base)
            seen={d['id']:d for d in visible(p)}
            if part=='reread':
                assert phases and phases[0]['part']=='maintain'
                asked=set(phases[0]['raw']['read'])
                assert p['另调原件']==[d for d in prev['archive']+b['raw']if d['id']in asked]
            choice=ask(part,base,schema)
            if part=='maintain' and choice['read']:
                phases.append(dict(part=part,raw=choice))
                return choice
            try:
                clean,info=idx.resolve(choice,list(seen.values()))
            except ValueError as exc:
                # Invalid shape or duplicate key. Respect original invalid-selection handling.
                if not choice['items'] or len({x['key'] for x in choice['items']})!=len(choice['items']):
                    clean=choice
                    info=dict(may_compile=False,error=str(exc),edits=[],blocks=[])
                else:raise
            phases.append(dict(part=part,raw=choice,modified=clean,check=info))
            return clean
        st=native0(method,b,prev,resolve)
        trace.append(phases)
        assert st['events'][:-1]==prev['events']
        assert set(st['prefetch'])==set(plan['previous'])|set(output(arm,plan))
        assert not st['events'][-1]['replaced']
        if not phases[-1]['check']['may_compile']:assert st['fallback'] and t.cost(st['packet'])>t.PACK
        if not st['fallback']:
            assert set(t.measure(st['packet'])['ids'])<=set(phases[-1]['check']['seen'])
        return st
    def revise(method,b,prev,log,new):
        cursor=iter(log)
        def respond(part,base,schema):
            phase,z=next(cursor)
            assert part==phase
            return copy.deepcopy(new if phase==log[-1][0] else z)
        st=adapt(method,b,prev,respond)
        assert next(cursor,None)is None
        return st
    with patch.object(adapters,'network',net),patch.object(t,'native',adapt),patch.object(t,'revise',revise):
        yield
