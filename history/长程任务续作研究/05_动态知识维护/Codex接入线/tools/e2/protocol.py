"""E2 local stdio adapter. Derived from the archived G5.2 offline lab host
(sha256 31f5d6ac7ceec1d892fe7df9ff57bd97569ad834432432d2321e4b431e4f02c5).
Only the native thread, SSE framing and RPC utilities are used. No live driver.
"""
from host import Lab,check,clock,js,MODEL,digest,normal
import json,sys,time,threading,queue,secrets,subprocess,re

def call(name,args,namespace=None):
    z=dict(type='function_call',id='fc_'+secrets.token_hex(10),call_id='call_'+secrets.token_hex(12),name=name,arguments=js(args))
    if namespace:z['namespace']=namespace
    return z
def say(t='done'):
    return dict(type='message',id='msg_'+secrets.token_hex(12),role='assistant',content=[dict(type='output_text',text=t)])
def wire(items,usage=None,rid=None):
    rid=rid or 'resp_'+secrets.token_hex(16)
    before=[dict(type='response.created',response=dict(id=rid,status='in_progress'))]
    body=[dict(type='response.output_item.done',output_index=j,item=z) for j,z in enumerate(items)]
    after=[dict(type='response.completed',response=dict(id=rid,status='completed',output=items,
          usage=usage or dict(input_tokens=0,output_tokens=0,total_tokens=0)))]
    return 'text/event-stream',''.join('event: '+x['type']+'\ndata: '+js(x)+'\n\n' for x in before+body+after).encode()
class Rpc:
    def __init__(self,lab):
        self.lab=lab;b=lab.b
        self.p=subprocess.Popen(b.args+[str(b.exe),'app-server','--listen','stdio://'],**b.kw,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        self.n=0;self.q=queue.Queue();self.err=[];self.pending=[];self.events=[];self.threads=[]
        self.tail=None
        def rd():
            for line in self.p.stdout:
                try:self.q.put(json.loads(line))
                except ValueError:pass
            self.q.put(None)
        def errors():
            for line in self.p.stderr:self.err.append(line.decode(errors='replace')[:360])
        for f in [rd,errors]:
            t=threading.Thread(target=f,daemon=True);t.start();self.threads.append(t)
    def send(self,x):self.p.stdin.write((js(x)+'\n').encode());self.p.stdin.flush()
    def wait(self,match,seconds=35):
        until=time.monotonic()+seconds
        for i,v in enumerate(self.pending):
            if match(v):return self.pending.pop(i)
        while True:
            remaining=until-time.monotonic()
            if remaining<=0:raise TimeoutError('RPC operation')
            try:v=self.q.get(timeout=remaining)
            except queue.Empty:raise TimeoutError('RPC response') from None
            check(v is not None,'app-server exited')
            m=v.get('method');q=v.get('params',{})
            if m and 'id' in v:
                check(m=='item/tool/call','unexpected permission or interaction '+m)
                z=self.lab.dynamic(q)
                self.send(dict(id=v['id'],result=dict(success=z[0],contentItems=[dict(type='inputText',text=js(z[1]))])))
                continue
            if m in ('thread/started','turn/started','turn/completed','item/started','item/completed','error','model/rerouted'):
                record=q.get('item',q.get('turn',{}));self.events.append(v)
                self.lab.r['rpc'].append(dict(ns=clock(),method=m,thread=q.get('threadId',q.get('thread',{}).get('id')),
                     turn=q.get('turnId',q.get('turn',{}).get('id')),kind=record.get('type'),id=record.get('id'),
                     status=record.get('status'),exit=record.get('exitCode'),call=record.get('callId')))
                if m=='error':
                    self.lab.r['error_code']=q.get('error',{}).get('codexErrorInfo')
                    if self.lab.debug:print('RPC ERROR',normal(js(q)).replace(self.lab.route,'/<fixture>')[:260],flush=True)
                    raise RuntimeError('RPC error')
                check(m!='model/rerouted','model rerouted')
                if (m=='turn/completed' and record.get('status')=='completed' and self.lab.operator
                    and q.get('threadId') in self.lab.children):
                    target=(q['threadId'],record['id'])
                    check(target in self.lab.answers,'missing child answer')
                    self.lab.operator.finish(*target,self.lab.answers[target])
            if match(v):return v
            if m in ('thread/started','turn/completed') or 'id' in v:self.pending.append(v)
    def ask(self,m,params):
        self.n+=1;self.send(dict(id=self.n,method=m,params=params))
        v=self.wait(lambda x:x.get('id')==self.n and not x.get('method'))
        if self.lab.debug and 'error' in v:print('rpc rejected',normal(str(v['error']))[:420])
        check('result' in v,'RPC failed '+m)
        return v['result']
    def close(self):
        if self.p.poll() is None:
            try:self.p.stdin.close()
            except BrokenPipeError:pass
            try:self.p.wait(timeout=6)
            except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=4)
        for t in self.threads:t.join(timeout=2)
        seen=[s for s in self.err if 'ERROR' in s]
        plain=[re.sub(r'\x1b\[[\d;]*m','',s).strip() for s in seen]
        benign=[x for x in plain if x.endswith('codex_memories_write::phase2: Phase 2 no changes')]
        self.lab.r['exits'].append(dict(code=self.p.returncode,stderr_lines=len(self.err),error_lines=len(seen),no_change_messages=len(benign)))
        seen=[s for s in plain if s not in benign]
        for s in seen:
            text=normal(s).replace(self.lab.route,'<route>').replace(self.lab.ticket,'<ticket>')
            if '/Users/' not in text and 'sk-' not in text: print('diagnostic',text[:270],flush=True)
        if seen:print("Client error category",re.sub(r"[^A-Za-z:_]","",seen[0].split("ERROR",1)[1].split(" ",2)[1])[:72],file=sys.stderr)
        check(not seen,"unexpected client error")

class Server(Lab):
    def config(self,*,enabled=True,agents=False,options='',other='',consolidation=MODEL):
        self.agents=agents
        mem='true' if enabled else 'false'
        extra='multi_agent_v2 = true\nmulti_agent_v2_dynamic_tools = true' if agents else ''
        (self.b.home/'config.toml').write_text(f'''model_provider="fixture"
model="{MODEL}"
model_reasoning_effort="medium"
model_reasoning_summary="none"
web_search="disabled"
cli_auth_credentials_store="file"
check_for_update_on_startup=false
approval_policy="never"
{options}
[analytics]
enabled=false
[shell_environment_policy]
exclude=["CODEX_LAB_*"]
[features]
memories={mem}
goals=false
multi_agent_v2=false
view_image=false
send_message_to_user_async=false
shell_snapshot=false
{extra}
[memories]
version="{self.version}"
use_memories=true
generate_memories=false
dedicated_tools=true
dual_write=false
min_rollout_idle_hours=1
consolidation_model="{consolidation}"
[model_providers.fixture]
name="fixture"
base_url="http://127.0.0.1:{self.server.server_port}{self.route}"
wire_api="responses"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
[agents]
enabled=false
[tools.experimental_request_user_input]
enabled=false
''')
    def start(self):
        check(self.rpc is None,'active server')
        self.rpc=Rpc(self)
        init=self.rpc.ask('initialize',dict(clientInfo=dict(name='offline_e2',title='isolated',version='5'),capabilities=dict(experimentalApi=True)))
        check(str(self.b.home) in str(init),'wrong home')
        self.r['server']=dict(initialized=True,private_home_confirmed=True)
        self.rpc.send(dict(method='initialized'))
    def open(self,*,resume=None):
        params=dict(cwd=str(self.b.work),approvalPolicy='never',modelProvider='fixture',model=MODEL)
        if resume:
            t=self.rpc.ask('thread/resume',dict(**params,threadId=resume))
        else:
            t=self.rpc.ask('thread/start',dict(**params,ephemeral=False,dynamicTools=[x[0] for x in self.hooks.values()]))
        self.thread=t['thread']['id']
        check(not resume or self.thread==resume,'wrong resume')
        self.parents.add(self.thread)
        self.r['persistent'].append(dict(thread=self.thread,resume=bool(resume),ephemeral=t['thread'].get('ephemeral'),
             model=t.get('model'),approval=t.get('approvalPolicy'),sandbox=t.get('sandbox',{}).get('type')))
        check(not t['thread'].get('ephemeral'),'ephemeral')
        return self.thread
    def memory(self):
        out=self.rpc.ask('thread/memory/read',dict(threadId=self.thread))
        self.r['mem_rpc'].append(dict(fields=sorted(out),thread=self.thread,sha=digest(out),null=all(x is None for x in out.values())))
        if self.debug:print('memory',normal(js(out))[:170],flush=True)
        return out
    def submit(self,text):
        if self.operator is not None:self.operator.task(text,self.thread)
        result=self.rpc.ask('turn/start',dict(threadId=self.thread,input=[dict(type='text',text=text)],effort='medium',
                    sandboxPolicy=dict(type='externalSandbox',networkAccess='restricted'),approvalPolicy='never'))
        with self.lock:
            check(self.turn in (None,result['turn']['id']),'RPC turn mismatch')
            self.turn=result['turn']['id']
        return self.turn
    def done(self,tid=None,turn=None,seconds=45):
        z=self.rpc.wait(lambda v:v.get('method')=='turn/completed' and v['params'].get('threadId')==(tid or self.thread)
           and (not turn or v['params']['turn']['id']==turn),seconds=seconds)
        check(z['params']['turn']['status']=='completed','unsuccessful turn')
        return z
    def act(self,text,seconds=45):
        r=self.done(turn=self.submit(text),seconds=seconds)
        if self.operator is not None:self.operator.finish(self.thread,self.turn,self.answers.get((self.thread,self.turn),''))
        return r
    def stop(self):
        if self.rpc is None:return
        rpc=self.rpc;self.rpc=None;rpc.close()
        if self.debug and self.r['failures']:print('stopped, errors',len(rpc.err),flush=True)
        check(not (self.b.home/'auth.json').exists() and rpc.p.returncode==0,'client identity or unexpected exit')
