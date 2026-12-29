"""Core execution and receipts only. No grader files, labels or later texts as inputs."""
from shared_s import *
from state_s import Desk,resolver,bind,evidence_packet,extraction,M_SCHEMA
from writer_s import Session
from concurrent.futures import ThreadPoolExecutor
import secrets,resource
def gates(t):
    return P/'conditions'/('B'+str((t+1)//2))
def config(t):return read(gates(t).with_suffix('.json'))
def lockname(t):return gates(t).with_suffix('.lock.json')
def resources(folder):
    return {str(f.relative_to(folder)):pin(f) for f in sorted(folder.rglob('*')) if f.is_file() and f.name!='.DS_Store' and not '__pycache__' in f.parts and not f.name.endswith('.pending')}
def hashes(paths):
    return {str(f.relative_to(P)):pin(f) for f in paths}
def codefiles():
    return [P/f for f in ['shared_s.py','split.py','library_s.py','preflight.py','state_s.py','retrieval_s.py','writer_s.py','experiment_s.py','protocol.md','qa/precheck.py','qa/test_library.py','qa/independent_state.py','qa/preflight.json']]
def lock_inputs(t):
    batch=(t+1)//2
    assert batch in (1,2,3)
    a=batch*2-1;b=a+1
    rules=[gates(t).with_suffix(s) for s in ['.json','.md']]
    rubrics=[P/'judge'/who/(tag(n)+'.md') for who in ['one','two'] for n in [a,b]]
    fileset=codefiles()+rules+rubrics+[P/'archive/brief.json']+[P/f'archive/T{n}.json' for n in range(1,b+1)]
    if batch>1:fileset.extend([stage(a-1)/'quality_pass.json',P/'judge'/f'B{batch-1}/decision.json'])
    origins=[G/'G4_rc8_v1/SHA256SUMS',G/'G4_rc8_v1/maintain8.py',G/'G4_rc8_v1/codec8.py',G/'G4_集成_v1/core.py',G/'G4_rc7_v1/impact7.py',G/'G4_rc5_v1/directed5.py',G/'G4_rc8_环境补查_v1/SHA256SUMS',G/'登记快照_v9.json',G/'G4_rc8_设计稿_v1/03_实验与验收.md',
          D/'B_第三批_执行_v1/trial3.py',D/'B_第三批_执行_v1/connect.py',D.parent/'04_第三阶段/开发实验_v3/bridge.py',D.parent/'02_模型接口/gpt_api.py',D.parent/'02_模型接口/isolated_client.py']
    return dict(batch=batch,bounds=[a,b],inputs=hashes(fileset),origin={str(f.relative_to(D.parent)):pin(f) for f in origins},subject=tr.identity(),budget=[OPEN,ONE,TOTAL],parallel=2)
def confirm(t):
    assert __debug__ and 1<=t<=6
    for j in range(1,t+1,2):
        assert read(lockname(j))['snapshot']==lock_inputs(j)
    for j in range(1,t):
        d=read(stage(j)/'quality_pass.json')
        assert d['stage']==j and d['ok'] and d['lock']==pin(lockname(j))
        assert all(pin(stage(j)/k)==v for k,v in d['sealed'].items())
        if j%2==0:
            gate=read(P/'judge'/f'B{j//2}/decision.json')
            assert gate['ok'] and gate['stages']==[j-1,j] and all(pin(P/k)==v for k,v in gate['files'].items())
def preregister(t):
    assert t in (1,3,5) and not stage(t).exists() and not lockname(t).exists()
    criteria=config(t)
    assert criteria['from']==t and criteria['to']==t+1
    assert criteria['mode'] in ('full','focused')
    if t>1:
        assert read(P/'judge'/f'B{t//2}/decision.json')['ok']
        assert all(pin(f)==read(lockname(1))['snapshot']['inputs'][str(f.relative_to(P))] for f in codefiles())
    put(lockname(t),dict(utc=utc(),snapshot=lock_inputs(t),conditions=criteria))
    confirm(t);print('conditions frozen',t,pin(lockname(t)))
def handover(t,m,live):
    b=stage(t)/m;start=time.monotonic();cpu=time.thread_time()
    def save(k,v):check(b/k,v,live)
    q=config(t);raw,new,day=sources(t);h=history(t,m)
    z=Desk(t,raw,new,day,h,read(P/'archive/brief.json')['task'])
    past=read(stage(t-1)/m/'state.json') if t>1 else {}
    old=pin(stage(t-1)/m/'result.json') if t>1 else ''
    save('start.json',dict(t=t,m=m,prior=old,prior_state=fp(past),previous=fp(h),desk=z.visible,lock=pin(lockname(t)),
                          versions={i:fp(r) for i,r in z.db.items()},new=new,day=day))
    bill=Bill(t,live);net=None;ineligible='';alerts={};evidence={};memo=[]
    if m=='R':
        state={};op,chosen=z.direct()
    else:
        prompt,evidence=extraction(z,past.get('table',{}),q)
        assert bill.can(prompt)
        visible=fp([z.visible,past.get('table',{}),evidence])
        resp,ineligible=bill.query('extract',prompt,M_SCHEMA,visible)
        access=evidence['older']|evidence['current']
        if not resp:resp=dict(changes=[])
        state,alerts,net=resolver(z,m,past,resp,access)
        op,chosen=evidence_packet(z,state,alerts,net)
    assert tokens(op)<=OPEN
    session=Session(z,op,q)
    initial='' if ineligible else session.make(bill.left)
    packet=dict(t=t,task=z.words,locked=pin(lockname(t)),desk=z.visible,previous=fp(h),through=day,active=op if initial else '',
                shown=chosen if initial else {},extraction=evidence,review=alerts,opening=initial,initial_tokens=tokens(op) if initial else 0,initial_message=tokens(initial))
    save('handoff.json',packet)
    save('pre_state.json',state)
    return dict(z=z,session=session,packet=packet,net=net,start=start,pre_cpu=time.thread_time()-cpu,
                m=m,b=b,bill=bill,state=state,old=old,issue=ineligible,phase1=time.monotonic()-start)
def write_run(r,live):
    start=time.monotonic();cpu=time.thread_time()
    z,s,v,m,b,charges,state=(r[k] for k in ['z','session','packet','m','b','bill','state'])
    def save(k,val):check(b/k,val,live)
    status=r['issue'];submitted={};changes=[]
    if not status:
        assert v['opening']==s.make(charges.left)
        status,submitted=s.run(charges)
    save('steps.json',dict(log=s.log,draft=s.draft,status=status))
    for name,text in submitted.items():write_bytes(b/'files'/name,text.encode('utf8'),live)
    assert sorted(f.name for f in (b/'files').glob('*.md'))==sorted(submitted)
    # Re-read actual file bytes before registering dependencies or delivery.
    actual={name:(b/'files'/name).read_text() for name in submitted}
    reg=CommitLog()
    if z.history:
        reg.files[m]={k:sha(s) for k,s in recent(z.history)[1].items()}
    ok=reg.accept(m,z.epoch,pack(dict(content=v['active'])),b/'files',
                    {k:w.encode() for k,w in submitted.items()},status=='submitted')
    assert ok==(status=='submitted') and actual==submitted
    if not ok:assert not actual
    bind(r['net'],state,z,actual)
    save('state.json',state)
    record=dict(arm=m,stage=z.t,lock=v['locked'],input=pin(b/'start.json'),packet=pin(b/'handoff.json'),state=pin(b/'state.json'),
        before=pin(b/'pre_state.json'),steps=pin(b/'steps.json'),parent=r['old'],status=status,
        delivered={k:sha(t) for k,t in actual.items()},receipts=reg.history,spend=charges.used,model=charges.logs)
    save('result.json',record)
    if live and not (b/'time.json').exists():
        put(b/'time.json',dict(utc=utc(),pre_elapsed=round(r['phase1'],4),write_elapsed=round(time.monotonic()-start,4),
                      parent_cpu=round(r['pre_cpu']+time.thread_time()-cpu,5),
                      peak_process_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    assert (b/'time.json').exists()
    print(tag(z.t),m,status,charges.used,v['initial_tokens'],len(charges.logs),'turns',flush=True)
    return record
def order(t):return ('RHG','HGR','GRH','RGH','GHR','HRG')[t-1]
def execute(t,live):
    confirm(t)
    if live:
        assert not (stage(t)/'quality_pass.json').exists()
        tr.install()
    arms=order(t);begin=time.monotonic()
    with ThreadPoolExecutor(2 if live else 1) as pool:
        designs=list(pool.map(lambda m:handover(t,m,live),arms))
        # All three immutable initial packets are present before any successor writes.
        check(stage(t)/'handoffs.json',{m:pin(stage(t)/m/'handoff.json') for m in arms},live)
        results=list(pool.map(lambda r:write_run(r,live),designs))
    if live and not (stage(t)/'run_time.json').exists():
        put(stage(t)/'run_time.json',dict(utc=utc(),elapsed=round(time.monotonic()-begin,4)))
    return results
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    op=sys.argv[1];t=int(sys.argv[2])
    if op=='freeze':preregister(t)
    else:
        assert op in ('live','replay')
        execute(t,op=='live')

