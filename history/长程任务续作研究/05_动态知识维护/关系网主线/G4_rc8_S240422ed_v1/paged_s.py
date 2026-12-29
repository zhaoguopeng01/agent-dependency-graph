"""Condition revision for batches 2/3. Does not edit the original transport, methods or limits."""
from experiment_s import *
from state_s import CLAIM,M_TEXT,compressed,aliases,deepcopy
from retrieval_s import names,refs
from collections import defaultdict
PAGED=obj(changes=arr(CLAIM),more={'type':'boolean'})
PAGE_GUIDE="""
交接系统支持把一次提取拆为数个短页。单次仍限4096词元，每页优先控制在约 1500 词元（通常 6 至 10 条简明登记，非条数要求）。只选会影响当前委托的变化。无需为边缘话题建立台账，不要把原件各行转抄。可在保留适用范围的前提下用简洁的名称与数据。若关键事项较多，先交前一部分并设 more=true，下一轮会把已交键和适用范围传回。完成时 more=false。每页各 key 唯一，不重复前页已交键。多页最后合并后才验前提，可跨页依赖。旧稿和旧表可能不齐，先看实际工作截止日。补空档时直接给当前有效的变化，不生成或改写过往交付。"""
def span(t,hist):
    last,_=recent(hist)
    first=int(last[1:])+1 if last else 1
    return list(range(first,t))
def cover(t,docs,new,day,hist,task):
    primary=Desk(t,docs,new,day,hist,task)
    uncovered=span(t,hist)
    if not uncovered:return primary,primary,[]
    dates=[read(P/'archive'/f'T{j}.json')['through'] for j in uncovered]
    if uncovered[0]==1:start=''
    else:start=read(P/'archive'/f'T{uncovered[0]-1}.json')['through']
    gap=[r['id'] for r in docs if start<r['utc'][:10]<=dates[-1]]
    area=Desk(t,docs,gap+new,day,hist,task)
    area.s=primary.s
    area.index=primary.index+'\n另附最近一次实际交稿后未交期的历史目录。截止 '+dates[-1]+'。\n'+'\n'.join(
        '['+k+'] '+area.db[k]['utc'][:16]+' '+area.db[k]['title'] for k in gap)
    return primary,area,gap
def evidence(area,st,settings):
    # Accumulated, unsubmitted workload is included, not a backdated second submission.
    ledger=st.get('table',{})
    backlog=set(area.new);order=area.ranking()
    sources_used=set().union(*(set(r['pins']) for r in ledger.values()))
    added=[k for k in area.new if k not in order and (area.cites[k]&sources_used or any(aliases(r)&area.ids[k] for r in ledger.values()))]
    primary=list(dict.fromkeys([k for k in order if k in backlog]+added))
    if not primary:primary=area.new
    old=list(dict.fromkeys([k for k in order if k in area.old]+[k for k in sorted(area.old) if k in area.links or k in sources_used]))
    # This budget is for automatic selection only. There is no access restriction.
    pick=area.assemble(primary+old,{},settings['seed_volume'])
    new={k:v for k,v in pick.items() if k in backlog}
    before={k:v for k,v in pick.items() if k in area.old}
    return dict(current=new,older=before)
def seed_prompt(area,state,backing):
    old=state.get('table',{})
    return (M_TEXT+PAGE_GUIDE+'\n持续职责\n'+area.words+'\n截至 '+area.day+' UTC 日末。\n'
        +'本组最近实交\n'+area.work(7000)+'\n此前登记 [事项,状态,范围,事实,用途,出处]\n'
        +fmt([compressed(old[k]) for k in sorted(old)])+'\n本次全部目录，带有空档时请一并覆盖\n'
        +area.index+'\n自动定位的旧原件或节选\n'+area.render(backing['older'])
        +'\n本期及有空档时的待处理原件或节选\n'+area.render(backing['current']))
def paginate(area,state,bill,settings,backing):
    base=seed_prompt(area,state,backing)
    registered=[];pages=[];incomplete=False;issue=''
    while True:
        sent=[[v['key'],v['scope']] for v in registered]
        tail='\n本次已交的键和范围\n'+fmt(sent)
        warning='本轮后没有足够余量追加维护页，优先交最必要变更。' if bill.left<2*(tokens(base+tail)+4200)+settings['reserve'] else ''
        prompt=base+tail+'\n'+warning
        if not bill.can(prompt) or (pages and bill.left-tokens(prompt)-4500<settings['reserve']):
            incomplete=True
            if not pages:issue='insufficient_for_next'
            break
        key=fp([area.visible,state.get('table',{}),backing,sent])
        r,issue=bill.query('extract',prompt,PAGED,key)
        if issue:
            # A page outside the protocol makes this method-timepoint fail as before.
            return {'changes':[]},issue,pages,True
        new=r['changes'];pages.append(dict(count=len(new),more=r['more'],response=fp(r)))
        registered.extend(new)
        if not r['more']:break
        if not new:incomplete=True;break
    return dict(changes=registered),issue,pages,incomplete
def handover2(t,m,live):
    b=stage(t)/m;start=time.monotonic();cpu=time.thread_time()
    def save(k,v):check(b/k,v,live)
    q=config(t);raw,new,day=sources(t);h=history(t,m)
    z,scope,gap=cover(t,raw,new,day,h,read(P/'archive/brief.json')['task'])
    past=read(stage(t-1)/m/'state.json')
    old=pin(stage(t-1)/m/'result.json')
    save('start.json',dict(t=t,m=m,prior=old,prior_state=fp(past),previous=fp(h),desk=z.visible,lock=pin(lockname(t)),
                          versions={i:fp(r) for i,r in z.db.items()},new=new,day=day,gap=gap,scope=scope.visible))
    bill=Bill(t,live);net=None;issue='';alerts={};backing={};pages=[];partial=False
    if m=='R':
        state={};op,chosen=scope.direct()
    else:
        backing=evidence(scope,past,q)
        resp,issue,pages,partial=paginate(scope,past,bill,q,backing)
        access=backing['older']|backing['current']
        state,alerts,net=resolver(z,m,past,resp,access)
        op,chosen=evidence_packet(scope,state,alerts,net)
        if partial and not issue:
            # The notice is part of the packet and consumes its budget.
            msg='登记分页未完成，未列事项需查。\n'
            scope.index=msg+scope.index
            op,chosen=evidence_packet(scope,state,alerts,net)
    assert tokens(op)<=OPEN
    session=Session(z,op,q)
    initial='' if issue else session.make(bill.left)
    packet=dict(t=t,task=z.words,locked=pin(lockname(t)),desk=z.visible,previous=fp(h),through=day,active=op if initial else '',
                shown=chosen if initial else {},extraction=backing,review=alerts,opening=initial,initial_tokens=tokens(op) if initial else 0,
                initial_message=tokens(initial),gap=gap,pages=pages,incomplete=partial)
    save('handoff.json',packet)
    save('pre_state.json',state)
    return dict(z=z,session=session,packet=packet,net=net,start=start,pre_cpu=time.thread_time()-cpu,
                m=m,b=b,bill=bill,state=state,old=old,issue=issue,phase1=time.monotonic()-start)
def checked(t):
    confirm(t)
    for j in range(3,t+1,2):
        details=config(j)
        assert details['adapter']==hashes([P/s for s in ['paged_s.py','qa/page_test.py','qa/pagination.json','monitor2_s.py']])
        assert details['seed_volume']<=OPEN and 0<details['reserve']<TOTAL//2
def deliver(t,live):
    assert t in (3,4,5,6)
    checked(t)
    if live:
        assert not (stage(t)/'quality_pass.json').exists()
        tr.install()
    arms=order(t);begin=time.monotonic()
    with ThreadPoolExecutor(2 if live else 1) as pool:
        batch=list(pool.map(lambda m:handover2(t,m,live),arms))
        check(stage(t)/'handoffs.json',{m:pin(stage(t)/m/'handoff.json') for m in arms},live)
        results=list(pool.map(lambda r:write_run(r,live),batch))
    if live and not (stage(t)/'run_time.json').exists():
        put(stage(t)/'run_time.json',dict(utc=utc(),elapsed=round(time.monotonic()-begin,4)))
    return results
if __name__=='__main__':
    op=sys.argv[1];t=int(sys.argv[2])
    if op=='freeze':preregister(t);checked(t)
    elif op in ('live','replay'):deliver(t,op=='live')
    else:raise ValueError(op)

