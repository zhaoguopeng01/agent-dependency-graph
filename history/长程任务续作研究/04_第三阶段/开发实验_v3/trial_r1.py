"""Frozen single-handoff runner. No grading code. Participants see an in-memory copy, no filesystem tools."""
from office import *
from recovery import recover
from collections import Counter
from functools import lru_cache
from software import repo
from enroll import order
ORDINARY='请独立复核本次交付，检查现行要求、文件之间是否一致，以及可能误改的内容，确认可用后再交付。'
METHOD='接手时用简短工作笔记记下旧成果要求谁在什么条件下做什么、依据在哪、哪些文件在执行它。查看后来的材料是否影响这些条件。把仍有效、需更改、需要确认的动作落实到交付里，最后按接手人的用法检查。只提交用户要求的成果。'
INSTRUCT={'I':'','F':'','M':METHOD,'B':ORDINARY,'R':ORDINARY,'Bp':ORDINARY,'Mp':METHOD,'C':ORDINARY,'D':METHOD,
           'X':'请从可用原件独立梳理本轮应交付的成果，再对照原交付核实旧稿中仍有用的要求，作必要修订并检查。'}
# Total resource limits are independent of the number of files.
PAGE=26000; MAX_BYTES=42000; MAX_TIME=1800; MAX_UNITS=420000; GEN=4096
MAIN='FBMR'
DIAG=('Bp','Mp','C','D','X')
OUT=ROOT/'runs'
def nbytes(s):return len(s.encode())
def pieces(text,size):
    b=text.encode();o=[]
    while len(b)>size:
        cut=b.rfind(b'\n',0,size+1)
        if cut<size*0.68:cut=size
        else:cut=min(cut+1,size)
        while cut and b[cut]&192==128:cut-=1
        assert cut>0
        o.append(b[:cut].decode());b=b[cut:]
    if b:o.append(b.decode())
    return o
def savepages(f,text):
    if nbytes(text)<=PAGE:return text
    idx=len(f.pages)+1
    f.pages.extend(pieces(text,PAGE-180))
    return f'以下为第 {idx} 页，共到第 {len(f.pages)} 页。用 page 页码查看其余内容。\n'+f.pages[idx-1]
def pathfor(m,code,key):return OUT/m/code/key
def parts(key):return key[:-1],int(key[-1])
def previous(key):
    arm,t=parts(key)
    if t==0:return []
    if arm in DIAG:return ['I0','F1']
    assert arm in MAIN and 1<=t<=3
    return ['I0']+[arm+str(j) for j in range(1,t)]
@lru_cache(maxsize=2)
def archive(key):
    x=next(t for t in order() if t['key']==key)
    return repo(x) if x['domain']=='S' else {}
def state(m,code,key):
    a=read(ROOT/'cases'/f'{code}.json')
    arm,t=parts(key)
    old=a['initial'];sources={};receipts=[];oldcalls=[]
    for layer in a['intake'][:t+1]:
        assert not (set(layer)&set(sources))
        sources.update(layer)
    sources.update(archive(a['key']))
    sources['team/工作约定.md']=a['rule']
    for sub in previous(key):
        parent=pathfor(m,code,sub)
        before=old
        p=read(parent/'final.json')
        assert p['start']['work_hash']==sha(fmt(before))
        assert (p['code'],p['key'],p['model'])==(code,sub,m)
        old=p['work']
        origin=f'history/{sub[-1]}/'
        sources.update({origin+path:text for path,text in old.items()})
        sources[origin+'委托.md']=a['prompts'][int(sub[-1])]
        sources[origin+'交班.md']=p['reply']
        oldcalls.append(sha((parent/'final.json').read_bytes()))
        # Only the subject's own working records, never study labels, costs, other methods or judgments.
        for j in range(1,p['steps']+1):
            page=parent/f'step{j:03d}'
            op=read(page/'action.json')
            sources[origin+f'操作{j:03d}.txt']=fmt(op['action'])+'\n'+op['observation']
            sources[origin+f'可见上下文{j:03d}.txt']=read(page/'request.json')['messages'][0]['content']
    if t:receipts=list(a['intake'][t])
    # The starting catalogue is accessible, not a delivery delta.
    desk=Office(sources,old,receipts,chars=1_000_000_000)
    attached=[]
    if arm=='R':attached=receipts
    if arm in ('C','D'):
        attached=read(ROOT/'assessment'/f'{code}_supplement.json')
        assert all(k in sources and k.startswith(('mirror/','agenda/')) for k in attached)
    packets=''.join('--- '+k+' ---\n'+sources[k]+'\n' for k in attached)
    groups=pieces(packets,PAGE)
    rev=Counter(p.split('/')[0] for p in desk.files())
    roots='、'.join(name+'/ '+str(count)+'份' for name,count in sorted(rev.items()))
    index='；'.join(receipts) if receipts else ('建档资料见相应目录，尚无后续收件。' if not t else '本期没有新增收件。')
    handoff=sources.get(f'history/{t-1}/交班.md','')
    common=(GUIDE+'\nstatus 为 done 时直接结束。工作笔记若需保留可写在 notes/，不要写入给用户的文件。未提交前可随时使用工具。\n'
            +'当班委托\n'+a['prompts'][t]+'\n团队约定\n'+a['rule']+'\n可用目录\n'+roots+
            '\n本人历史在 history/（如有）。本期收件清单\n'+index+'\n'+('上一班留言\n'+handoff[:950]+'\n' if handoff else ''))
    info=dict(work_hash=sha(fmt(old)),parents=oldcalls,inventory_hash=sha(fmt(sorted((p,sha(v)) for p,v in desk.files().items()))),
              common=sha(common),incoming=receipts,attached=attached,attached_sha=sha(packets),size=len(sources)+len(old),pages=len(groups),
              request=a['prompts'][t])
    return desk,common,info,groups
def prompt(f,common,method,log,pack,i,review,warning):
    # Keep instructions, selected packet or newest tool response, and current work. Older observations can be reopened.
    chunk=''
    if i<len(pack):
        chunk='\n随收件附上的原件正文 '+str(i+1)+'/'+str(len(pack))+'\n'+pack[i]
        if i+1<len(pack):
            chunk+='\n后续正文将自动送达。可以更新笔记或工作文件。等收完再交付，本页之后仍继续接收。'
    header=common+chunk+'\n'+method+'\n'
    if review:header+='\n已保存草稿，可查看并修改。请在完成时以 done 提交。'
    if warning:header+='\n'+warning
    work=show(f.work)
    if nbytes(work)>8500:
        slim=show({k:v for k,v in f.work.items() if k.startswith('out/')})
        work=(slim if nbytes(slim)<=8200 else f.listing('out/'))+'\n较长文件或笔记请用 read 读取。'+f.listing('notes/')
    tail='\n当前工作副本\n'+work+'\n请选择下一步。已有足够材料可直接写文件并以 done 交付。还需要工具时用 work，ops 写简短查询，勿重复枚举。'
    left=MAX_BYTES-nbytes(header+tail)-190
    if left<0:
        tail='\n工作文件清单，可用 read 取回正文\n'+f.listing('out/')+'\n'+f.listing('notes/')+'\n请选择下一步。已有足够材料可直接写文件并以 done 交付。还需要工具时用 work，ops 写简短查询，勿重复枚举。'
        left=MAX_BYTES-nbytes(header+tail)-190
    assert left>=0
    saved='';seen=[]
    for idx in range(len(log)-1,-1,-1):
        line=log[idx]
        if nbytes(line)<=left:
            saved=line+saved;left-=nbytes(line);seen.append(idx+1)
        elif idx==len(log)-1 and not chunk and left>500:
            # Effective page width chosen to avoid cropping the latest observation.
            part=pieces(line,left-150)[0]
            saved=part+'\n本条显示不全，可再次读取对应文件或指定页。'+saved;left=0
    if len(seen)<len(log):saved='部分较早操作已折叠，可重新查原件、读取工作文件或指定页。\n'+saved
    text=header+saved+tail
    assert nbytes(text)<=MAX_BYTES
    return text,seen
def session(m,code,key):
    folder=pathfor(m,code,key)
    if (folder/'final.json').exists():return read(folder/'final.json')
    arm,t=parts(key);desk,common,info,pack=state(m,code,key)
    put(folder/'state.json',info)
    costs=[];logs=[];sigs=[];reviews=0;sent=0;reason='';reply='';warning=''
    while True:
        j=len(costs)+1
        dest=folder/f'step{j:03d}'
        q,visible=prompt(desk,common,INSTRUCT[arm],logs,pack,sent,reviews>0,warning)
        if sent<len(pack):
            assert pack[sent] in q
            sent+=1
        raw,c=infer(m,q,SCHEMA,dest,GEN)
        costs.append(c);bad=False
        if m=='Q' and c['input']>=49152-GEN:raise RuntimeError('context headroom failed')
        try:a=unpack(raw)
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
        if a['reply']:reply=a['reply']
        sigs.append(sha(fmt([a['ops'],desk.work,a['status'],sent,bad])))
        total=sum(x['input']+x['output'] for x in costs)
        elapsed=sum(x['wall'] for x in costs)
        if a['status']=='done' and sent==len(pack):
            reason='done' if elapsed<=MAX_TIME and total<=MAX_UNITS else 'over_budget'
            break
        if total>=MAX_UNITS or elapsed>=MAX_TIME:reason='budget';break
        # Repeated identical tool requests without any state change. Allow two recovery turns after a warning.
        repeated=1
        for oldsig in reversed(sigs[:-1]):
            if oldsig!=sigs[-1]:break
            repeated+=1
        warning=''
        if repeated>=3:
            warning='连续操作完全相同且工作副本未变。请换一种查阅方式、完成编辑或用 done 交付。'
        if repeated>=5:reason='stalled';break
        if total>=MAX_UNITS*.86 or elapsed>=MAX_TIME*.86:warning+='本轮可用资源即将结束，请尽快保存并交付。'
    metric={k:sum((c[k] or 0) for c in costs) for k in ['input','output','cached','reason','wall','retries']}
    metric.update(total=total,invalid=sum(read(folder/f'step{i:03d}/action.json')['invalid'] for i in range(1,j+1)))
    data=dict(model=m,code=code,key=key,status=reason,start=info,steps=len(costs),cost=metric,work=desk.work,reply=reply,finished=utc(),pages_sent=sent,review_count=reviews)
    put(folder/'final.json',data)
    for p,v in desk.work.items():
        # Only a copy of the deliverables, never create paths under model control.
        assert validpath(p)
    print(utc(),m,code,key,reason,len(costs),total,round(elapsed,1),flush=True)
    return data
