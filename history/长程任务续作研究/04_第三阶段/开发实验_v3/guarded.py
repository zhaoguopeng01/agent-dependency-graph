"""Neutral workflow supplement. Do not change method, file access, receipts or budget."""
from handback import *
def session(m,code,key):
    folder=pathfor(m,code,key)
    if (folder/'final.json').exists():return read(folder/'final.json')
    arm,t=parts(key);desk,common,info,pack=state(m,code,key)
    put(folder/'state.json',info)
    costs=[];logs=[];sigs=[];reviews=0;sent=0;reason='';reply='';warning=''
    guard=Progress();closing=''
    while True:
        j=len(costs)+1
        dest=folder/f'step{j:03d}'
        q,visible,scheme=render(desk,common,INSTRUCT[arm],logs,pack,sent,reviews>0,warning,guard,closing)
        before=sha(fmt(desk.work));newpage=sent<len(pack)
        assert not (closing and newpage)
        if sent<len(pack):
            assert pack[sent] in q
            sent+=1
        raw,c=infer(m,q,scheme,dest,GEN)
        costs.append(c);bad=False
        if m=='Q' and c['input']>=49152-GEN:raise RuntimeError('context headroom failed')
        try:a=close_unpack(raw) if closing else unpack(raw)
        except (ValueError,KeyError,TypeError):
            a=dict(writes=[],ops=[],status='work',reply='');bad=True
        obs=('JSON 输出不完整，尚未写入。请按约定完整输出。' if bad else savepages(desk,desk.apply(a)))
        if a['status']=='review':reviews+=1
        if reviews and a['status']=='review':obs+='\n已保存，下面是当前工作副本。'
        if not obs and a['status']=='work':obs='没有工具查询。可继续写文件或交付。'
        put(dest/'action.json',dict(action=a,observation=obs,visible_steps=visible,invalid=bad,work_hash=sha(fmt(desk.work)),sent=sent))
        prior_packet=('\n上条随附材料\n'+pack[j-1] if j<=len(pack) else '')
        logs.append('\n操作 '+str(j)+' '+fmt(a['ops'])+'\n'+obs+'\n'+prior_packet)
        if bad:recover(desk,logs)
        guard.update(a,obs,before,sha(fmt(desk.work)),bad,newpage)
        put(dest/'progress.json',dict(**guard.history[-1],closing=closing))
        if a['reply']:reply=a['reply']
        sigs.append(sha(fmt([a['ops'],desk.work,a['status'],sent,bad])))
        total=sum(x['input']+x['output'] for x in costs)
        elapsed=sum(x['wall'] for x in costs)
        if a['status']=='done' and sent==len(pack):
            reason='done' if elapsed<=MAX_TIME and total<=MAX_UNITS else 'over_budget'
            break
        if closing:
            reason='invalid_final' if bad else 'unable'
            break
        if total>=MAX_UNITS or elapsed>=MAX_TIME:
            reason='budget'
            break
        closing=guard.next(sent,len(pack),total,elapsed)
        # Repeated identical tool requests without any state change. Allow two recovery turns after a warning.
        repeated=1
        for oldsig in reversed(sigs[:-1]):
            if oldsig!=sigs[-1]:break
            repeated+=1
        warning=''
        if repeated>=3:
            warning='连续操作完全相同且工作副本未变。请换一种查阅方式、完成编辑或用 done 交付。'
        if repeated>=5 and not closing:reason='stalled';break
        if total>=MAX_UNITS*.86 or elapsed>=MAX_TIME*.86:warning+='本轮可用资源即将结束，请尽快保存并交付。'
    metric={k:sum((c[k] or 0) for c in costs) for k in ['input','output','cached','reason','wall','retries']}
    metric.update(total=total,invalid=sum(read(folder/f'step{i:03d}/action.json')['invalid'] for i in range(1,j+1)))
    data=dict(model=m,code=code,key=key,status=reason,start=info,steps=len(costs),cost=metric,work=desk.work,reply=reply,finished=utc(),pages_sent=sent,review_count=reviews,closing=closing)
    put(folder/'final.json',data)
    for p,v in desk.work.items():
        # Only a copy of the deliverables, never create paths under model control.
        assert validpath(p)
    print(utc(),m,code,key,reason,len(costs),total,round(elapsed,1),flush=True)
    return data
