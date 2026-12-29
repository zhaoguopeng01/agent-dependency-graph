"""Offline full replay: no call function is used. Checks every observation against its historical whitelist."""
from control import *
from handback import *
from verify_delivery import inspect
from collections import defaultdict
import statistics
def replay(m,c,k):
    folder=pathfor(m,c,k)
    z=read(folder/'final.json')
    f,common,start,pack=state(m,c,k)
    assert start==z['start']==read(folder/'state.json')
    assert not any(p.startswith(('assessment/','masked/','source/','qc/','runs/')) for p in f.files())
    arm,t=parts(k)
    costs=[];logs=[];sigs=[];reviews=0;sent=0;reason='';reply='';warning='';overs=[];cropped=0
    guard=Progress();closing=''
    for j in range(1,z['steps']+1):
        d=folder/f'step{j:03d}'
        q,visible,scheme=render(f,common,INSTRUCT[arm],logs,pack,sent,reviews>0,warning,guard,closing)
        before=sha(fmt(f.work));newpage=sent<len(pack)
        assert not (closing and newpage)
        if sent<len(pack):
            assert pack[sent] in q
            sent+=1
        expected=request(m,q,scheme,GEN)
        assert read(d/'request.json')==expected
        trials=list(d.glob('try*/answer.json'))
        assert len(trials)==1
        p=trials[0];a0=read(p);meta=read(p.parent/'start.json')
        assert meta['sha256']==sha(fmt(expected))
        assert meta['identity']['name']==(LM if m=='Q' else GM)
        if m=='Q':assert meta['identity']['digest']==IDENT and meta['identity']['server']=='0.40.23'
        raw,usage=unwrap(m,a0['raw']);cost=read(d/'usage.json')
        assert all(usage[x]==cost[x] for x in usage)
        assert cost['request_sha256']==meta['sha256']
        assert len(list(d.glob('try*/transport.json')))==cost['retries'] and cost['retries']<=1
        assert cost['input']>0 and cost['output']>0 and nbytes(q)<=MAX_BYTES
        costs.append(cost)
        if cost['stop']!='stop':overs.append((j,cost['stop']))
        if '本条显示不全' in q:cropped+=1
        bad=False
        try:a=close_unpack(raw) if closing else unpack(raw)
        except (ValueError,KeyError,TypeError):
            a=dict(writes=[],ops=[],status='work',reply='');bad=True
        obs=('JSON 输出不完整，尚未写入。请按约定完整输出。' if bad else savepages(f,f.apply(a)))
        if a['status']=='review':reviews+=1
        if reviews and a['status']=='review':obs+='\n已保存，下面是当前工作副本。'
        if not obs and a['status']=='work':obs='没有工具查询。可继续写文件或交付。'
        assert read(d/'action.json')==dict(action=a,observation=obs,visible_steps=visible,invalid=bad,work_hash=sha(fmt(f.work)),sent=sent)
        prior_packet=('\n上条随附材料\n'+pack[j-1] if j<=len(pack) else '')
        logs.append('\n操作 '+str(j)+' '+fmt(a['ops'])+'\n'+obs+'\n'+prior_packet)
        if bad:recover(f,logs)
        guard.update(a,obs,before,sha(fmt(f.work)),bad,newpage)
        assert read(d/'progress.json')==dict(**guard.history[-1],closing=closing)
        if a['reply']:reply=a['reply']
        sigs.append(sha(fmt([a['ops'],f.work,a['status'],sent,bad])))
        total=sum(x['input']+x['output'] for x in costs);elapsed=sum(x['wall'] for x in costs)
        if a['status']=='done' and sent==len(pack):
            reason='done' if elapsed<=MAX_TIME and total<=MAX_UNITS else 'over_budget'
            break
        if closing:
            reason='invalid_final' if bad else 'unable'
            break
        if total>=MAX_UNITS or elapsed>=MAX_TIME:reason='budget';break
        closing=guard.next(sent,len(pack),total,elapsed)
        repeated=1
        for prior in reversed(sigs[:-1]):
            if prior!=sigs[-1]:break
            repeated+=1
        warning=''
        if repeated>=3:warning='连续操作完全相同且工作副本未变。请换一种查阅方式、完成编辑或用 done 交付。'
        if repeated>=5 and not closing:reason='stalled';break
        if total>=MAX_UNITS*.86 or elapsed>=MAX_TIME*.86:warning+='本轮可用资源即将结束，请尽快保存并交付。'
    assert z['closing']==closing
    assert z['steps']==len(costs) and z['status']==reason and z['reply']==reply
    assert f.work==z['work'] and z['cost']['total']==total and z['cost']['wall']==elapsed and z['review_count']==reviews
    assert sent==len(pack)==z['pages_sent']
    if arm=='R':assert start['attached']==start['incoming']
    assert len(list(folder.glob('step*/try*/answer.json')))==z['steps']
    return dict(subject=m,case=c,key=k,state=start['inventory_hash'],parents=start['parents'],common=start['common'],attached=start['attached_sha'],
       sha256=sha((folder/'final.json').read_bytes()),steps=z['steps'],status=reason,
       tokens=total,max_input=max(x['input'] for x in costs),wall=round(elapsed,4),retried=z['cost']['retries'],cropped=cropped,
       generated_issue=overs,invalid=z['cost']['invalid'],delivered_paths=sorted(p for p in f.work if p.startswith('out/')))
def qc(n,stage):
    digest=sha(LOCK.read_bytes());lk=verify()
    log=[]
    for m in 'QG':
        plan=lk['schedule'][str(n)][m]
        take=2 if stage=='initial' else 10 if stage=='first' else 36
        per={}
        for code,k in plan[:take]:
            it=replay(m,code,k);log.append(it);per[(code,k)]=it
            if k=='I0':
                if it['status']!='done' or it['invalid']:
                    print('initial handoff needs manual audit',m,code,it['status'],it['invalid'])
                # Start outcomes are recorded exactly as returned, never repaired for later branches.
        for code in (f'S{n:02d}',f'T{n:02d}'):
            if take>=10:
                assert len({per[code,a+'1']['state'] for a in MAIN})==1
                assert len({per[code,a+'1']['common'] for a in MAIN})==1
            if take==36:
                assert len({per[code,a+'2']['state'] for a in [*DIAG,'F']})==1
                assert len({per[code,a+'2']['common'] for a in [*DIAG,'F']})==1
                assert per[code,'C2']['attached']==per[code,'D2']['attached']
    res=dict(batch=n,stage=stage,lock=digest,items=log,counts=dict(roles=len(log),status=dict(Counter(r['status'] for r in log)),
        max_input=max(r['max_input'] for r in log),cropped=sum(r['cropped'] for r in log),calls=sum(r['steps'] for r in log),
        invalid=sum(r['invalid'] for r in log),transport=sum(r['retried'] for r in log),generated_issue=sum(len(r['generated_issue']) for r in log)))
    put(QC/str(n)/(stage+'.json'),res);print(n,stage,fmt(res['counts']),flush=True)
    return res
if __name__=='__main__':
    assert sys.argv[2] in ('initial','first','post')
    qc(int(sys.argv[1]),sys.argv[2])
