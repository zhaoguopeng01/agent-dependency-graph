"""Independent read-only B3 harness audit. Prints one JSON record, never issues RPCs.

Usage: python3 -B harness_v2.py T3 [--partial]
Strict mode requires all H/W stages through T2. Partial mode audits only billed
requests so far, and labels any unsealed work. No answer or review is evaluated.
"""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import argparse
import json
import random
import re

HOME = Path(__file__).resolve().parent
QC, RUN = HOME / 'qc', HOME / 'runs'
PIN = '90b4d286b64132d75497ac0e53a22d2891b51b31fa12027dcc16866ef1059ac2'
CLIENT = dict(name='gpt-6.2-sol', effort='medium',
              client='f3b518c061782d785e42b413eaa3da9ad9410c8df3e0821d30b7522dede22ad5')
CLI = 'codex-cli 0.180.0-alpha.2'
CONTEXT, BUDGET, CHARS, SEC = 475000, 420000, 245000, 1800
ORDER = dict(zip(('T'+str(i) for i in range(1,7)), 'FSLR SLRF LRFS RFSL LSFR FRLS'.split()))
SEARCH = set('topic refs events news thread pr issue event search files ls tree find grep outline read open cat bytes log history commit show diff'.split())
COST = ('input','output','cached','reason','retries')
STATUS = ('done','budget','empty')

def check(test, label):
    if not test:
        raise ValueError(str(label))

def sha(b):
    return sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()

def fmt(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'))

def file_hash(path):
    return sha(path.read_bytes())

def get(path):
    return json.loads(path.read_bytes())

def final_meta(path):
    # Drop both delivery and notes before decoding; hash the opaque file for linkage.
    raw = path.read_bytes()
    head, sep, _ = raw.partition(b',"delivery":')
    check(sep, path)
    return json.loads(head+b'}'),sha(raw)

def envelope(path):
    # Discard choices (including actual model reply) before deserializing.
    raw = path.read_bytes()
    a, b = raw.index(b'"choices":'), raw.rindex(b'"usage":')
    check(a<b and raw[a:b].endswith(b'"finish_reason":"stop"}],'),path)
    return json.loads(raw[:a]+raw[b:])

def attest(a, label):
    constants = dict(client=CLI,binary_sha256=CLIENT['client'],effort=CLIENT['effort'],
                     authentication='chatgpt',per_call_ephemeral=True,isolated_dynamic_tools=True,
                     base_instructions='',developer_instructions='',inherited_sources=0,
                     tools_requested=0,local_transport_verified=True,backend_internal_instructions_verified=False)
    check(all(a.get(k)==v for k,v in constants.items()),label)
    items=a['agent_items']
    check(items.count('userMessage')==1 and items.count('agentMessage')>=1 and
          items[0]=='userMessage' and
          set(items)<={'userMessage','agentMessage','reasoning'},label)
    if items.count('agentMessage')>1:
        check(isinstance(label,Path), label)
        frame=get(label/'answer.json')
        check(len(frame['public_usage'])==1 and len(frame['raw']['choices'])==1,label)
        sole=frame['raw']['choices'][0]
        check(sole['index']==0 and sole['finish_reason']=='stop' and sole['message']['role']=='assistant',label)
        check(json.loads(sole['message']['content'])==get(label.parent/'action.json'),label)
        MULTI.append(dict(path=str(label.relative_to(HOME)),events=items,answer_sha256=file_hash(label/'answer.json'),
                          actions=1,receipts=1,first_phase_known=False))
    return items.count('reasoning')

MULTI=[]

def setup():
    lock = HOME/'protocol.json'
    check(file_hash(lock)==PIN,'protocol pin')
    info = get(lock)
    s = info['settings']
    check(s['client']==CLIENT and s['native_default_agent'] is False and
          s['native_transport']=='Codex CLI app-server --stdio' and s['tools']=='custom Python' and
          s['history']==ORDER and (s['tokens'],s['chars'],s['seconds'],s['parallel'],s['timeout'])==
          (BUDGET,CHARS,SEC,2,600),'pinned settings')
    pins=s['protocol']
    for name in ('trial3.py','desk3.py','shelf3.py','connect.py','qc/preflight.json'):
        check(file_hash(HOME/name)==pins[str((HOME/name).relative_to(HOME.parents[1]))],name)
    p=get(QC/'preflight.json')
    check(p['identity']==CLIENT and p['context']==[CONTEXT],'preflight')
    attest(p['audit'],'preflight')
    rng=random.Random(int(info['seed']))
    work={}
    for t,seq in ORDER.items():
        names=list(seq+'N')
        rng.shuffle(names)
        work[t]=names
    tasks={}
    for role,n in (('H','委托.md'),('W','下一步工作.md')):
        tasks[role],=[h for k,h in pins.items() if k.endswith('/'+n)]
    return tasks,work

def payload(step, start, task, log, cost):
    # Only compare request framing, lengths and hashes. Do not print the source,
    # prompt, commands or any substantive text.
    data=(step/'request.json').read_bytes()
    req=json.loads(data)
    fp=sha(data.removesuffix(b'\n'))
    check(set(req)=={'model','messages','reasoning_effort','response_format'} and
          req['model']==CLIENT['name'] and req['reasoning_effort']==CLIENT['effort'],step)
    msg,=req['messages']
    check(set(msg)=={'role','content'} and msg['role']=='user',step)
    role=start['role']
    asked=req['response_format']
    fields=['ops','handoff','notes'] if role=='H' else ['ops','order']
    props={k:({'type':'array','items':{'type':'string'}} if k=='ops' else {'type':'string'}) for k in fields}
    schema=dict(type='object',properties=props,required=fields,additionalProperties=False)
    check(asked==dict(type='json_schema',json_schema=dict(name='deliverable',strict=True,schema=schema)),step)
    vis=get(step/'visibility.json')
    prompt=msg['content']
    check(len(prompt)==vis['chars']<=CHARS and sha(prompt)==vis['thread_input'],step)
    opening=prompt[:vis['opening']]
    check(sha(opening)==start['opening'] and sha(opening[-1-start['source_len']:-1])==start['source_hash'],step)
    common,mark,_=opening.partition('\n当前档案截止 '+start['date']+'。')
    check(mark and sha(common)==task,step)
    end=f"\n本次工作累计使用 {cost['total']} 词元。"
    if cost['total']>0.72*BUDGET or cost['wall']>0.74*SEC:
        end+="接近总预算，请尽快提交。"
    end+="请继续查档或提交完整"+("交接。" if role=='H' else "工单。")
    room=CHARS-len(opening)-len(end)-2000
    n=len(log)
    while n and log[n-1]['chars']<=room:
        room-=log[n-1]['chars']
        n-=1
    check(vis['folded']==n and (not log or n<len(log)),step)
    label=''
    if n:
        pages=set().union(*(o['shown']|o['queued'] for o in log[:n]))
        label=(f"\n已折叠早期 {n} 批查档。可用 more 页码 重新取回涉及的页（{min(pages)} 至 {max(pages)}）。\n"
               if pages else "\n已折叠早期空指令。\n")
    off=len(opening)
    check(prompt[off:off+len(label)]==label,step)
    off+=len(label)
    for o in log[n:]:
        check(sha(prompt[off:off+o['chars']])==o['sha'],step)
        off+=o['chars']
    check(prompt[off:]==end,step)
    return fp,vis

def receipt(step, fp, vis, threads, ids, counts):
    used=get(step/'usage.json')
    tries=sorted(step.glob('try*'))
    check([p.name for p in tries] in (['try1'],['try1','try2']),step)
    seconds=0
    for tr in tries:
        s=get(tr/'start.json')
        check(s['identity']==CLIENT and s['sha256']==fp and not (tr/'unresolved.json').exists(),tr)
        if tr!=tries[-1]:
            failure=get(tr/'transport.json')
            check(not failure['events'] and not (tr/'answer.json').exists(),tr)
            seconds+=failure['wall']
    check(not (tr/'transport.json').exists(),tr)
    frame=envelope(tr/'answer.json')
    rpc=frame['raw']
    check(rpc['model']==CLIENT['name'] and rpc['id'] not in ids and rpc['object']=='chat.completion',tr)
    ids.add(rpc['id'])
    counts['reasoning_events']+=attest(rpc['audit'],tr)
    usage=rpc['usage']
    events=frame['public_usage']
    check(len(events)==used['events']>=1 and all(v['window']==CONTEXT for v in events),tr)
    thread=used['thread']
    check(re.fullmatch('[a-f0-9]{64}',thread) and all(v['thread']==thread for v in events)
          and thread!=sha('') and thread not in threads,tr)
    threads.add(thread)
    last=events[-1]['last']
    check(last==events[-1]['total'] and last['totalTokens']==last['inputTokens']+last['outputTokens']
          ==usage['total_tokens'] and 0<=last['cachedInputTokens']<=last['inputTokens']
          and 0<=last['reasoningOutputTokens']<=last['outputTokens'],tr)
    check(used['input']==usage['prompt_tokens']==last['inputTokens'] and
          used['output']==usage['completion_tokens']==last['outputTokens'] and
          used['reason']==usage['completion_tokens_details']['reasoning_tokens']==last['reasoningOutputTokens'] and
          used['cached']==usage['prompt_tokens_details']['cached_tokens']==last['cachedInputTokens'],tr)
    check(used['window']==CONTEXT and used['chars']==vis['chars'] and used['request_sha256']==fp and
          used['stop']=='stop' and used['retries']==len(tries)-1 and
          used['wall']==round(seconds+frame['wall'],4),step)
    counts['usage_events']+=len(events)
    counts['cache_write_tokens']+=last.get('cacheWriteInputTokens',0)
    return used

def batch(path, auto=False):
    data=get(path)
    shown=set(data['shown'])
    queued=set(data['queued'])
    check(not (shown & queued),path)
    if auto:
        check(data['ops']==['topic'] and shown and not queued,path)
    body="\n查档请求 "+fmt(data['ops'])+"\n"+data['text']+"\n"
    ops=Counter()
    more=set()
    for raw in data['ops']:
        args=raw.lower().split()
        op=args[0] if args else ''
        if op=='more':
            more.update(int(x) for x in args[1:] if x.isascii() and x.isdigit() and len(x)<=8)
        ops[op if op in SEARCH|{'more','calc','stats','memory','help'} else 'other']+=1
    return dict(auto=auto,shown=shown,queued=queued,sha=sha(body),chars=len(body),ops=ops,more=more)

def session(path, tag, role, m, schedule, task, history, threads, ids, partial):
    start=get(path/'start.json')
    key=tag+role+m
    check((start['tag'],start['role'],start['method'],start['date'],start['protocol'])==
          (tag,role,m,schedule['shelf']['through'],PIN),path)
    prior=([history[t+'H'+m] for t in ORDER if t<tag] if role=='H' else
           ([] if m=='N' else [history[tag+'H'+m]]))
    check(start['previous']==[ref[1] for ref in prior],path)
    has_source=any(ref[0]=='done' for ref in prior)
    if not has_source:
        empty=('首次建档，无旧稿。' if not prior else '前期缺稿，以下为最近有效稿（如有）。\n') if role=='H' else '本期无可用交接。'
        check(start['source_hash']==sha(empty) and start['source_len']==len(empty),path)
    check((path/'opening.json').exists()==(role=='H' and m=='R') or
          (partial and not (path/'step001/usage.json').exists()),path)
    log=[batch(path/'opening.json', True)] if (path/'opening.json').exists() else []
    cnt=Counter()
    cost={k:0 for k in COST}
    cost.update(total=0,wall=0)
    queued,ever=set(),set()
    biggest=0
    final=path/'final.json'
    finished=final.is_file()
    check(finished or partial,path)
    paths=sorted(path.glob('step*'))
    nsteps=0
    for j,step in enumerate(paths,1):
        check(step.name==f'step{j:03}' and cost['total']<BUDGET and cost['wall']<SEC,step)
        if not (step/'usage.json').is_file():
            check(partial and not finished and j==len(paths) and not any(step.glob('try*/unresolved.json')),step)
            break
        fp,vis=payload(step,start,task,log,cost)
        used=receipt(step,fp,vis,threads,ids,cnt)
        nsteps+=1
        for k in COST:
            cost[k]+=used[k]
        cost.update(total=cost['input']+cost['output'],wall=round(cost['wall']+used['wall'],4))
        cnt['prompt_chars']+=vis['chars']
        cnt['peak_chars']=max(cnt['peak_chars'],vis['chars'])
        cnt['peak_input']=max(cnt['peak_input'],used['input'])
        if has_source:
            cnt['auto_prior_chars' if role=='H' else 'auto_current_handoff_chars']+=start['source_len']
        cut=vis['folded']
        if cut:
            cnt['requests_with_folds']+=1
            cnt['requests_newly_folding']+=int(cut>biggest)
            biggest=max(cut,biggest)
        visible=set()
        for ob in log[cut:]:
            visible.update(ob['shown'])
            cnt['auto_topic_chars' if ob['auto'] else 'self_lookup_chars']+=ob['chars']
            if ob['auto']:
                cnt['auto_topic_sends']+=1
        # Charge delivered pages only when they actually appear in the following prompt.
        if log:
            latest=log[-1]
            if not latest['auto']:
                delivered=latest['shown'] & latest['more']
                cnt['more_folded_received']+=len(delivered & latest['absent'])
                cnt['more_already_visible_received']+=len(delivered & latest['present'])
                cnt['more_queued_first_received']+=len((delivered & queued)-ever)
            queued.update(latest['queued'])
        ever.update(visible)
        if (step/'observation.json').exists():
            ob=batch(step/'observation.json')
            ops=ob['ops']
            cnt['self_lookup_rounds']+=1
            cnt['archive_ops']+=sum(ops[k] for k in SEARCH)
            cnt['asked_topic']+=ops['topic']
            cnt['asked_memory']+=ops['memory']
            cnt['asked_more']+=ops['more']
            cnt['calculator_ops']+=ops['calc']+ops['stats']
            cnt['other_ops']+=ops['other']+ops['help']
            ob['absent']=ever-visible
            ob['present']=visible
            cnt['more_folded_requested']+=len(ob['more'] & ob['absent'])
            log.append(ob)
        elif j<len(paths):
            raise ValueError(str(step))
    status='in_progress'
    if finished:
        f,digest=final_meta(final)
        check(f['steps']==nsteps and nsteps and f['cost']==cost and f['status'] in STATUS and all(
            f[k]==start[k] for k in ('tag','role','method','date','previous','started')),final)
        status=f['status']
        if cost['total']>BUDGET or cost['wall']>SEC:
            check(status=='budget',final)
        history[key]=(status,digest)
    cnt.update(requests=nsteps,folded_batches=biggest,sessions_finished=int(finished))
    if has_source:
        cnt['attached_source_chars_once']=start['source_len']
    if log and log[0]['auto'] and nsteps:
        cnt['auto_topic_chars_once']=log[0]['chars']
    cnt.update({k:v for k,v in cost.items() if k!='wall'})
    cnt['wall_1e4s']=round(cost['wall']*10000)
    return status,cnt

def merged(rows):
    result=Counter()
    for _,_,c in rows:
        for k,v in c.items():
            if k.startswith('peak_'):
                result[k]=max(result[k],v)
            else:
                result[k]+=v
    x=dict(sorted(result.items()))
    x['wall_seconds_sum']=x.pop('wall_1e4s',0)/10000
    x['peak_input_pct_context']=round(100*x.get('peak_input',0)/CONTEXT,3)
    for k in ('requests','requests_with_folds','requests_newly_folding','folded_batches',
              'more_folded_requested','more_folded_received','auto_topic_chars','auto_prior_chars',
              'auto_current_handoff_chars','archive_ops','asked_topic','retries'):
        x.setdefault(k,0)
    return x

def audit(until,partial=False):
    MULTI.clear()
    tasks,order=setup()
    threads,ids,history=set(),set(),{}
    pending=[]
    rows=[]
    stages={}
    for tag in ORDER:
        if tag>until:
            break
        for role in 'HW':
            stage=tag+'.'+role
            sc=QC/(stage+'.start.json')
            seal=QC/(stage+'.done.json')
            closed=seal.exists()
            if not closed:
                check(partial,stage+' not sealed')
                pending.append(stage)
            if not sc.is_file():
                check(not closed and not (RUN/tag/role).exists(),stage)
                continue
            sched=get(sc)
            methods=list(ORDER[tag]) if role=='H' else order[tag]
            check(sched['protocol']==PIN and sched['order']==methods and sched['shelf']['tag']==tag,sc)
            found={x.name for x in (RUN/tag/role).glob('*') if x.is_dir()}
            check(found<=set(methods) and (not closed or found==set(methods)),stage)
            if role=='W':
                check(sched['prev']==file_hash(QC/(tag+'.H.done.json')),sc)
            for method in methods:
                path=RUN/tag/role/method
                if not (path/'start.json').exists():
                    check(not closed,path)
                    continue
                status,counters=session(path,tag,role,method,sched,tasks[role],history,threads,ids,not closed)
                rows.append((tag+role+method,status,counters))
            if closed:
                stamp=get(seal)
                check(stamp['protocol']==PIN and stamp['schedule']==file_hash(sc) and
                      stamp['tag']==tag and stamp['role']==role and
                      stamp['finals']=={m:history[tag+role+m][1] for m in methods},seal)
        stages[tag]=merged([r for r in rows if r[0][:2]==tag])
    total=merged(rows)
    check(total['requests']==len(threads)==len(ids),'reused session')
    roles={code:merged([r for r in rows if r[0][2:]==code]) for code in sorted({r[0][2:] for r in rows})}
    hdr='path,status,requests,input,output,cached,max_input_tokens,active_archive_ops,asked_topic,source_chars_once,auto_topic_chars_once,prompts_folded,more_folded_received'
    fields='requests input output cached peak_input archive_ops asked_topic attached_source_chars_once auto_topic_chars_once requests_with_folds more_folded_received'.split()
    table=[[k,status]+[c[field] for field in fields] for k,status,c in rows]
    return dict(through=until,audit_version=2,multi_message=MULTI.copy(),complete=not pending,unsealed_stages=pending,protocol_sha256=PIN,
        script_sha256=file_hash(Path(__file__)),identity=CLIENT,cli=CLI,
        harness=dict(transport='official Codex CLI app-server --stdio',inference='one ephemeral thread per request',
                     agent_loop='project Python',native_default_agent=False,observable_native_tool_events=0,
                     backend_instructions_verified=False,task_prompt_hashes=tasks,context_tokens=CONTEXT,
                     per_prompt_chars=CHARS,per_session_tokens=BUDGET,per_session_seconds=SEC,
                     distinct_thread_hashes=len(threads),distinct_receipt_ids=len(ids),reused_thread_hashes=0,
                     checks='client audit, pinned prompt, input hash, single user, output schema, item allowlist, usage last=total, previous file hashes'),
        totals=total,by_time=stages,by_path=roles,session_fields=hdr.split(','),sessions=table,
        interpretation=dict(
            boundary='客户端标记及公开事件可核，未验证服务端内部设置。任务哈希只检查委托与输入装配，不能排除模型自行偏题。未读取评语或评判答卷。',
            memory='auto_prior 为 H 自动附带的最近交接与笔记，auto_current_handoff 为 W 当期收到的交接。两者均含来源标识，逐请求累计。无稿标记不计。',
            retrieval='archive_ops 为主动档案命令数，包括 asked_topic，不含自动投放、more、memory 和计算。self_lookup_chars 含自发命令与结果的重复输入。',
            folding='requests_with_folds 统计含任何折叠的提示，requests_newly_folding 统计首次移出新批次的提示。more_folded 按命令轮次和页号去重，仅计曾展示后当前不可见的页，不将排队首次查看或重新检索当作折叠后取回。',
            R='R 首轮自动附主线说明与讨论目录，可能减少发现成本，也会占用输入。其他路线可自取相同原文。未单独随机化自动投放，不能归因为框架或记忆方法的因果效应。',
            limit=('存在客户端按字符折叠，不等于模型词元上限触发。' if total['requests_with_folds']
                   else '未发生查档折叠，不能归因为折叠损失。'),
            cost='总词元含缓存和推理，二者不重复相加。wall_seconds_sum 为累计请求耗时。传输失败可能产生未报告词元。'))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('through',choices=ORDER)
    parser.add_argument('--partial',action='store_true')
    opt=parser.parse_args()
    print(fmt(audit(opt.through,opt.partial)))
