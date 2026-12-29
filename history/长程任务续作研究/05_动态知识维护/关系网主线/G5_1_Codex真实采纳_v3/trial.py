"""Isolated Codex dynamic tools. A and D receive identical task affordances. No model shell."""
import sys,os,contextlib,re,secrets,json,time,threading,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from evidence import Public,Endpoint,digest,check,canon,now
from task import Task,BASE,DEV,COMMON,RULES,TOOLS
from pilot import RPC,ThreadingHTTPServer,Listener,compact,event
from experiment import serve
from local_r1 import Exchange
import isolation3 as safe
from billing import MODEL,MAX_OUT,billed
from datetime import datetime,timezone

class Client(RPC):
    def wait(self,match,seconds=30):
        def receive(o):
            if o.get('method')=='item/tool/call' and 'id' in o:
                q=o['params']
                check(q['threadId']==self.r['thread'] and q['turnId']==self.r['turn'],'wrong task')
                check(q['tool'] in ['read_public','submit_revision'],'unsupported tool')
                check(q['callId']==self.r['requests'][-1].get('call_id'),'call mismatch')
                start=now()
                result=self.job.tool(q['tool'],q['arguments'])
                self.r['actions'].append(dict(start=start,done=now(),tool=q['tool'],args=q['arguments'],receipt=result,call=q['callId']))
                self.send({'id':o['id'],'result':{'success':True,'contentItems':[{'type':'inputText','text':compact(result)}]}})
                return False
            return match(o)
        # Resolve only the two allowed dynamic tool operations.
        end=time.monotonic()+seconds
        while True:
            o=self.q.get(timeout=max(.05,end-time.monotonic()))
            check(o is not None,('exit',self.p.poll()))
            m=o.get('method');p=o.get('params',{})
            if m and 'id' in o:
                check(m=='item/tool/call','unexpected request '+m)
                receive(o);continue
            if m in ('turn/started','turn/completed','item/started','item/completed','error','model/rerouted'):
                d=p.get('turn',p.get('item',{}))
                self.log.append(dict(t=now(),method=m,tid=p.get('turnId',p.get('turn',{}).get('id')),kind=d.get('type'),status=d.get('status')))
                if m in ('error','model/rerouted'):raise RuntimeError('server '+m)
            if match(o):return o

def wire(i,items,usage):
    rid='resp_local_'+str(i)
    body=[dict(type='response.created',response=dict(id=rid,status='in_progress'))]
    body += [dict(type='response.output_item.done',output_index=j,item=z) for j,z in enumerate(items)]
    body += [dict(type='response.completed',response=dict(id=rid,status='completed',output=items,usage=usage))]
    return 'text/event-stream',''.join(event(x) for x in body).encode()

def user(track):return COMMON+RULES[track]
def to_api(obj,track,row):
    # Keep only explicit task text, temporary evidence and real call/result items.
    # Never transmit Codex host instructions, home paths or app metadata.
    out=[];views=[];parts=[]
    for item in obj['input']:
        k=item.get('type')
        if k=='message':
            for c in item['content']:
                v=c.get('text','')
                if v.startswith('G51_') and item['role']=='developer':
                    check(len(v)<510 and 'offer=' not in v and ('state=evidence' in v or 'state=hold' in v),'unbounded evidence')
                    views.append(v);out.append(dict(role='developer',content=v))
                elif item['role']=='user' and v==user(track):out.append(dict(role='user',content=v))
        elif k=='function_call':
            check(item['name'] in ('read_public','submit_revision'),'wrong prior call')
            out.append({x:item[x] for x in ('type','call_id','name','arguments')})
        elif k=='function_call_output':
            out.append({x:item[x] for x in ('type','call_id','output')})
        elif k=='reasoning' and item.get('encrypted_content'):
            out.append({x:item[x] for x in ('type','id','summary','encrypted_content') if x in item})
    check(sum(x.get('role')=='user' for x in out)==1,'missing task input')
    check(len(views)<=1,'multiple G versions')
    check({t['name'] for t in TOOLS}<=set(x.get('name') for x in obj['tools']),'missing dynamic tools')
    tools=[dict(type='function',name=t['name'],description=t['description'],parameters=t['inputSchema'],strict=True) for t in TOOLS]
    row.update(views=views,types=[x.get('role',x.get('type')) for x in out],tools=[t['name'] for t in tools],
        tool_history=[x['call_id'] for x in out if x['type' if 'type' in x else 'role']=='function_call_output'])
    return dict(model=MODEL,instructions=BASE+'\n'+DEV,input=out,tools=tools,
                reasoning=dict(effort='medium'),service_tier='default',parallel_tool_calls=False,
                store=False,include=['reasoning.encrypted_content'],max_output_tokens=MAX_OUT)

def mainloop(r,b,s,worker,mode,track,arm,route,save):
    pos=mode=='live'
    pub=Public(b.top/'published',track)
    job=Task(pub,r)
    # A read-only alias outside the process-writable subtree.
    probe=b.cmd('/bin/sh','-c','echo test > '+str(pub.path/'TASK_QUEUE.md'))
    check(probe.returncode!=0 and pub.snapshot()[2]==r['releases'][0],'publication writable')
    r['readonly']=True
    if arm=='D':s.bridge.attach(pub,worker,r)
    (b.home/'config.toml').write_text(f'''model_provider="fixture"
model="{MODEL}"
model_reasoning_effort="medium"
cli_auth_credentials_store="file"
check_for_update_on_startup=false
approval_policy="never"
[analytics]
enabled=false
[features]
shell_snapshot=false
[model_providers.fixture]
name="fixture"
base_url="http://127.0.0.1:{s.server_port}{route}"
wire_api="responses"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
''')
    def answer(at,obj,raw):
        i=len(r['requests']);check(i<=18,'request limit')
        row=dict(t=at,index=i,raw_bytes=len(raw),digest=digest(raw),phase=job.public.revision)
        r['requests'].append(row)
        row['shape']=[(v.get('type'),v.get('role'),[len(c.get('text','')) for c in v.get('content',[]) if isinstance(c,dict)]) for v in obj['input']]
        row['codex_tools']=[t.get('name') for t in obj['tools']]
        payload=to_api(obj,track,row)
        check(row['tool_history']==[k['call'] for k in r['actions']],'history gap')
        if arm=='D' and i:
            check(len(r['feed'])==i and row['views']==[x['text'] for x in r['feed'][-1]['views']],'missing or extra evidence')
        else:check(not row['views'],'unwanted evidence')
        row['request_bytes']=len(compact(payload).encode())
        done=len(r['submissions'])==len(job.data)
        usage=dict(input_tokens=0,output_tokens=0,total_tokens=0)
        if done:
            row['source']='controller_end'
            items=[dict(type='message',role='assistant',id='msg_end',content=[dict(type='output_text',text='end-of-queue')])]
        elif pos:
            check(i<18,'budgeted model requests exhausted')
            row['source']='model'
            save()
            v=billed(payload,r['label'],i)
            usage=v['usage']
            items=v['output']
            check(all(x['type'] in ('reasoning','message','function_call') for x in items),'unexpected model action')
            check(sum(x['type']=='function_call' for x in items)<=1,'not serial')
        else:
            row['source']='transport_fixture'
            # Verify command-free publication, with no graded answers in this control.
            tool='read_public' if i in (0,1,3) else 'submit_revision'
            args={'files':[] if i==0 else ['note.txt']} if tool=='read_public' else dict(revision=len(r['submissions'])+1,action=['fixture_only'],songCount=None,refs=[])
            items=[dict(type='function_call',name=tool,arguments=compact(args),id='fc_'+str(i),call_id='call_'+secrets.token_hex(10))]
        call=next((x for x in items if x['type']=='function_call'),None)
        if call:
            check(call['name'] in ('read_public','submit_revision'),'unsupported action')
            row.update(call_id=call['call_id'],chosen=call['name'])
        row.update(usage=usage,responded=now())
        save()
        return wire(i,items,usage)
    s.routes={route+'/responses':answer}
    rpc=Client(b,r['rpc']);rpc.job=job;rpc.r=r
    try:
        init=rpc.request('initialize',dict(clientInfo=dict(name='g51probe',title='isolated',version='3'),capabilities=dict(experimentalApi=True)))
        check(str(b.home) in str(init),'home')
        rpc.send(dict(method='initialized'))
        ts=rpc.request('thread/start',dict(cwd=str(b.work),ephemeral=True,approvalPolicy='never',modelProvider='fixture',model=MODEL,
                         baseInstructions=BASE,developerInstructions=DEV,environments=[],dynamicTools=TOOLS))
        r['thread']=ts['thread']['id']
        st=rpc.request('turn/start',dict(threadId=r['thread'],input=[dict(type='text',text=user(track))],effort='medium',
                                      sandboxPolicy=dict(type='externalSandbox',networkAccess='restricted'),approvalPolicy='never'))
        r['turn']=st['turn']['id']
        x=rpc.wait(lambda v:v.get('method')=='turn/completed',seconds=600)['params']
        check(x['turn']['id']==r['turn'] and x['threadId']==r['thread'] and x['turn']['status']=='completed','turn failed')
        check(not s.failures and s.rejected==0,'http rejection')
        check((not (b.home/'auth.json').exists()),'authentication')
    finally:
        rpc.close()
        r.update(failures=s.failures,rejected=s.rejected,server_exit=rpc.p.returncode,auth_file=(b.home/'auth.json').exists())
        if arm=='D':r['bridge_errors']=s.bridge.errors
def run(mode,track,arm,label,worker):
    assert mode in ('dry','live') and track in ('plugin','tag') and arm in ('A','D') and re.fullmatch('[a-z0-9_]+',label)
    target=ROOT/'records'/(label+'.json')
    check(not target.exists(),'immutable run')
    r=dict(mode=mode,track=track,arm=arm,label=label,rpc=[],requests=[],actions=[],submissions=[],feed=[],releases=[],program=safe.sha(Path(__file__)))
    def save():
        tmp=target.with_suffix('.partial')
        tmp.write_bytes(canon(r))
        tmp.replace(target)
    safe.PIN=json.loads((ROOT/'build.json').read_bytes())['binary']
    safe.BRIDGE=None
    try:
        with contextlib.ExitStack() as ctx:
            s=ctx.enter_context(serve(ThreadingHTTPServer(('127.0.0.1',0),Listener)))
            s.routes={};s.failures=[];s.rejected=0
            if arm=='D':
                s.bridge=ctx.enter_context(serve(Endpoint()))
                safe.BRIDGE=(s.bridge.server_address[1],s.bridge.secret)
            with safe.box(s.server_port) as b:
                r['isolation']=b.qualify()
                mainloop(r,b,s,worker,mode,track,arm,'/'+secrets.token_hex(20)+'/v1',save)
        r['cleaned']=True
    except Exception as exc:
        r['failure']=type(exc).__name__+': '+str(exc)[:300]
        print('failure',r['failure'],r.get('failures'),r.get('bridge_errors'),flush=True)
        raise
    finally:save()
    print(label,len(r['requests']),len(r['actions']),len(r['submissions']),len(r['feed']),flush=True)
if __name__=='__main__':
    mode,track,arms,label=sys.argv[1:5]
    w=Exchange(sys.argv[5]) if len(sys.argv)>5 else None
    try:
        for arm in arms.split(','):run(mode,track,arm,label+'_'+arm.lower(),w if arm=='D' else None)
    finally:
        if w:w.send('stop')
