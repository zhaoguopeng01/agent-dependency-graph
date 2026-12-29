"""Paired live T3 experiment. The writer receives the original G3 packet and nothing else."""
from engine import *
import shutil,time
from concurrent.futures import ThreadPoolExecutor
def pins():
    assert __debug__
    paths=['protocol.md','engine.py','links.py','execute.py','qualification.json','audit/independent.py',
        'audit/independent.json','audit/paths.json','audit/links.json','audit/scope.md']
    return dict(files={p:t.sha(X/p)for p in paths},parent_check=parents(),
        state=t.sha(t.V2/'runs/T2/G3/result.json'),identity=t.sha(I/'equivalence.py'),source=t.sha(O/'inputs/T3.json'),
        grade=t.sha(O/'hidden/grade.md'),review=t.sha(O/'review.md'),model=t.ident(),limits=[t.BUD,t.PACK,t.OUT])
def freeze():
    assert not LOCK.exists()and not (X/'runs').exists()
    gate=g.read(X/'qualification.json')
    assert gate['passed'] and gate['P_equals_G'] and gate['parent_manifests']==parents()
    assert gate['checks']['T3']['U']['hash']!=gate['checks']['T3']['G']['hash']
    g.put(LOCK,dict(utc=g.utc(),pins=pins()))
    print('LOCK',t.sha(LOCK))
def verify_usage(home):
    fees={}
    for f in sorted(home.glob('*/usage.json')):
        usage=g.read(f);req=g.read(f.parent/'request.json')
        raw,=f.parent.glob('try*/answer.json')
        info=g.read(raw)['raw']['audit']
        assert info['authentication']=='chatgpt' and info['binary_sha256']==t.ident()['client']
        assert info['per_call_ephemeral']and info['isolated_dynamic_tools']and not info['tools_requested']
        assert not info['inherited_sources'] and info['agent_items'].count('userMessage')==1
        assert info['base_instructions']==info['developer_instructions']==''
        assert info['local_transport_verified'] and info['effort']==t.ident()['effort']
        assert usage['window']==475000 and t.h(req)==usage['request_sha256']
        assert usage['thread'] not in fees
        fees[usage['thread']]=f.parent.name
    assert not list(home.rglob('unresolved.json'))
    return fees

class StopHere(Exception):pass
def drive(arm,phase):
    assert __debug__ and arm in ('U','P','G')and phase in ('select','inspect','read','verify')
    assert arm!='P' or phase in ('inspect','verify')
    assert pins()==g.read(LOCK)['pins']
    repo=folder(arm)
    run=phase in ('select','read')
    if phase=='select':assert not repo.exists()
    if phase=='read':
        assert (X/'gate.json').is_file()
        if (repo/'result.json').exists():
            assert g.read(repo/'result.json')['issue'] and not (repo/'reader').exists()
            return
        assert not (repo/'reader').exists()
        gate=g.read(X/'gate.json')
        assert gate['passed'] and gate['pins']=={a:t.sha(folder(a)/'selection.json')for a in ARMS}
    preview=phase in ('select','inspect')
    plan=compute()['T3']
    idx=Index.from_verified(snapshots())
    ref=g.read(X/'qualification.json')['checks']['T3'][arm]
    trace=[];steps=[];orig_call=v.call;terminal={}
    def enforce(where,prompt,schema,live,bills):
        part=where.name
        assert live==run and where.parent==repo
        req=model_request(prompt,schema)
        assert req['model']==t.ident()['name'] and req['reasoning_effort']==t.ident()['effort']
        assert len(req['messages'])==1 and req['messages'][0]==dict(role='user',content=prompt)
        if part=='maintain':
            assert not steps and digest(raw_bytes(req))==ref['hash'] and t.count(prompt)==ref['fees']
        else:assert steps and part not in steps
        if part=='reader':
            assert schema==v.WRITE and prompt.startswith(v.WRITER+'\n')
            packet=json.loads(prompt[len(v.WRITER)+1:])
            assert packet['goal']==g.read(O/'assignment.json') and packet['scope']=='内部'
            assert prompt==v.WRITER+'\n'+g.fmt(packet)
            sizes=t.measure(packet)
            assert sizes['tokens']<=t.PACK and trace[-1][-1]['check']['may_compile']
            assert set(sizes['ids'])<=set(trace[-1][-1]['check']['seen'])
            db={d['id']:d for _,b,_,_ in snapshots()for d in b['raw']+b['docs']}
            assert len(sizes['ids'])==len(set(sizes['ids'])) and all(d==db[d['id']]for d in packet['docs'])
            terminal.update(packet=packet,measure=sizes,reader_sha=t.h(req),estimate=t.count(prompt),
                 remaining=t.BUD-t.cap(bills),stages=steps[:],maintenance=t.cap(bills),trace=trace,issue='')
            t.stable(repo/'selection.json',terminal,phase=='select')
            if preview:raise StopHere
            if phase=='read' and arm=='G' and gate['same_packet']:
                assert raw_bytes(req)==(folder('U')/'reader/request.json').read_bytes()
                shutil.copytree(folder('U')/'reader',repo/'reader')
        if phase=='read' and part!='reader':
            assert (where/'usage.json').exists()
        if (where/'usage.json').exists() or not live:
            original(repo,part,prompt,schema)
        if part!='reader' and phase!='select':assert (where/'usage.json').exists()
        steps.append(part)
        return orig_call(where,prompt,schema,live,bills)
    if run:g.install()
    with patch.object(t,'RUN',working(arm)),patch.object(t,'LOCK',LOCK),apply_scope(arm,plan,idx,trace),patch.object(v,'call',enforce):
        try:res=t.step(3,'G3',run)
        except StopHere:
            assert preview
            verify_usage(repo)
            print('held for gate',arm,terminal['maintenance'],terminal['measure']['tokens'],terminal['estimate'],flush=True)
            return terminal
    if res['answer']is None:
        assert res['issue'] and not (repo/'reader').exists()
        terminal=dict(issue=res['issue'],stages=steps,maintenance=res['total'],trace=trace,packet=None,measure=res['final'])
        t.stable(repo/'selection.json',terminal,phase=='select')
    else:
        assert not preview and res['state']['packet']==terminal['packet']
        assert res['prev_hash']==t.h(parent(3)) and res['parent']==g.read(LOCK)['pins']['state']
        assert res['total']==t.cap(res['bills'])
        assert not res['state']['unknown'] and not res['state']['fallback']
    assert len(verify_usage(repo))==len(res['bills'])
    print('finished',arm,phase,res['issue']or 'submitted',res['total'],res['body_tokens'],flush=True)
    return terminal if preview else res

def gate(save=False):
    z={a:drive(a,'inspect') for a in ('U','G','P')}
    assert z['G']==z['P']
    allthreads=[]
    for a in ARMS:
        home=folder(a)
        for name in z[a]['stages']:
            step=home/name;bill=g.read(step/'usage.json')
            allthreads.append(bill['thread'])
        assert z[a]['maintenance']==sum(t.cap([g.read(home/f'{k}/usage.json')])for k in z[a]['stages'])
        if not z[a]['issue']:assert z[a]['estimate']<z[a]['remaining']
    assert len(allthreads)==len(set(allthreads))
    same=bool(z['G']['packet'])and z['U']['packet']==z['G']['packet']
    out=dict(passed=True,lock=t.sha(LOCK),shared_P_G=True,same_packet=same,
       pins={a:t.sha(folder(a)/'selection.json')for a in ARMS},summary={a:{k:z[a].get(k)for k in ['stages','maintenance','estimate','remaining','measure','issue']}for a in ARMS})
    t.stable(X/'gate.json',out,save)
    print(out['summary'])
def run_both(phase):
    assert phase in ('select','read')
    def launch(a):
        subprocess.run([sys.executable,'-B','-u',str(X/'execute.py'),'one',a,phase],cwd=X,check=True)
    parallel=phase=='select'or not g.read(X/'gate.json')['same_packet']
    with ThreadPoolExecutor(max_workers=2 if parallel else 1)as pool:list(pool.map(launch,ARMS))
if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    op=sys.argv[1]
    if op=='freeze':freeze()
    elif op=='gate':gate(True)
    elif op=='one':drive(sys.argv[2],sys.argv[3])
    elif op in ('select','read'):run_both(op)
    else:raise ValueError(op)
