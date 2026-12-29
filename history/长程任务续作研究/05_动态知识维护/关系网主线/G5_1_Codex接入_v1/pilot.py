"""Deterministic transport fixture. No model, login, user config or benchmark."""
import sys, json, time, secrets, queue, threading, subprocess, hashlib, traceback, re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parent))
from isolate import box,check,HERE,write,sha
def now():return time.monotonic_ns()
def digest(data):return hashlib.sha256(data).hexdigest()
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
class RPC:
    def __init__(self,b,log):
        self.p=subprocess.Popen(b.args+[str(b.exe),'app-server','--listen','stdio://'],**b.kw,
                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        self.n=0;self.q=queue.Queue();self.err=[];self.log=log
        def reader():
            for line in self.p.stdout:
                try:self.q.put(json.loads(line))
                except ValueError:pass
            self.q.put(None)
        def errors():
            for ln in self.p.stderr:self.err.append(ln.decode(errors='replace').strip()[:480])
        for fn in [reader,errors]:threading.Thread(target=fn,daemon=True).start()
    def send(self,x):self.p.stdin.write((compact(x)+'\n').encode());self.p.stdin.flush()
    def wait(self,match,seconds=20):
        end=time.monotonic()+seconds
        while True:
            v=self.q.get(timeout=max(.02,end-time.monotonic()))
            check(v is not None,('exit',self.p.poll()))
            m=v.get('method');params=v.get('params',{})
            if m and 'id' in v:raise ValueError('unexpected server request '+m)
            if m in ('turn/started','turn/completed','item/started','item/completed','hook/started','hook/completed','error','model/rerouted'):
                p=params.get('turn',params.get('item',params.get('run',{})))
                self.log.append(dict(t=now(),method=m,tid=params.get('turnId',params.get('turn',{}).get('id')),
                                kind=p.get('type'),status=p.get('status'),exit=p.get('exitCode')))
                if m=='error':print(str(params)[:400])
            if match(v):return v
    def request(self,method,params):
        self.n+=1;self.send(dict(id=self.n,method=method,params=params))
        reply=self.wait(lambda x:x.get('id')==self.n)
        check('result' in reply,(method,str(reply.get('error'))[:500]))
        return reply['result']
    def close(self):
        self.p.stdin.close()
        try:self.p.wait(timeout=4)
        except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=3)
def event(x):return 'event: '+x['type']+'\ndata: '+compact(x)+'\n\n'
def sse(i,cmd,tool):
    rid='r_'+str(i)
    if cmd is not None:
        args=dict(cmd=cmd,login=False,yield_time_ms=1000) if tool=='exec_command' else dict(command=cmd,login=False)
        item=dict(type='function_call',id='fc_'+str(i),call_id='c_'+str(i),name=tool,arguments=compact(args))
    else:item=dict(type='message',id='m_end',role='assistant',content=[dict(type='output_text',text='fixture-finished')])
    return ''.join(event(x) for x in [
       dict(type='response.created',response=dict(id=rid,status='in_progress')),
       dict(type='response.output_item.done',output_index=0,item=item),
       dict(type='response.completed',response=dict(id=rid,status='completed',output=[item],
              usage=dict(input_tokens=0,output_tokens=0,total_tokens=0)))]).encode()
class Listener(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):self.send_error(404)
    def do_POST(self):
        at=now()
        n=int(self.headers.get('Content-Length','0'))
        if not (0<n<5000000 and self.path in self.server.routes and not self.headers.get('Authorization')):
            self.server.rejected+=1;self.send_error(403);return
        raw=self.rfile.read(n)
        try:
            obj=json.loads(raw)
            typ,data=self.server.routes[self.path](at,obj,raw)
        except Exception as exc:
            self.server.failures.append(type(exc).__name__+': '+str(exc)[:300])
            self.send_error(422);return
        self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)))
        self.send_header('Connection','close');self.end_headers();self.wfile.write(data)

class Case:
    def __init__(self):
        self.cmds=['/bin/cat TASK_QUEUE.md']
        self.marker='G51_'+secrets.token_hex(12)
    def prepare(self,b,i):
        if i==0:(b.work/'TASK_QUEUE.md').write_text('ready-one\n')
    def evaluate(self,b,i,output):
        return self.marker,{}
def execute(case,active,port,srv,b):
    base='http://127.0.0.1:'+str(port)
    hook_path='/observe/'+secrets.token_hex(24)
    api_path='/'+secrets.token_hex(22)+'/v1'
    rec={'arm':'D-probe' if active else 'A','rpc':[],'requests':[],'hooks':[],'commands':case.cmds,
         'auth':False,'isolation':b.qualify(),'started':now(),'source':{f:sha(HERE/f) for f in ['pilot.py','isolate.py']}}
    (b.home/'config.toml').write_text(f'''model_provider="fixture"
model="gpt-5.4"
cli_auth_credentials_store="file"
check_for_update_on_startup=false
approval_policy="never"
[analytics]
enabled=false
[features]
hooks=true
shell_snapshot=false
[model_providers.fixture]
name="fixture"
base_url="{base}{api_path}"
wire_api="responses"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
''')
    if active:
        cmd="/usr/bin/curl -q -fsS --max-time 5 --noproxy '*' -H 'Content-Type: application/json' --data-binary @- "+base+hook_path
        hook=dict(type='command',command=cmd,timeout=8)
        write(b.home/'hooks.json',{'hooks':{'PostToolUse':[dict(matcher='Bash',hooks=[hook])]}})
    def watch(at,obj,raw):
        i=len(rec['hooks'])
        check(i<len(case.cmds) and obj.get('hook_event_name')=='PostToolUse','unexpected event')
        detail=obj.get('tool_input',{})
        check(detail.get('command',detail.get('cmd'))==case.cmds[i],('wrong command',list(detail)))
        output=obj['tool_response']
        row={'index':i,'t':at,'type':obj.get('tool_name'),'tool_id':obj.get('tool_use_id'),'observed':str(output)[-450:]}
        rec['hooks'].append(row)
        marker,record=case.evaluate(b,i,str(output))
        row.update(returned=marker,record=record,done=now())
        body={'hookSpecificOutput':{'hookEventName':'PostToolUse','additionalContext':marker}} if marker else {}
        return 'application/json',compact(body).encode()
    def respond(at,obj,raw):
        i=len(rec['requests'])
        check(i<=len(case.cmds),'extra model request')
        tools=[x.get('name') for x in obj['tools']]
        tool=next((x for x in ['exec_command','shell_command'] if x in tools),None)
        check(tool,('tool list',tools[:18]))
        items=obj['input']
        # Collect only our controlled trace fields. Discard system instructions immediately.
        occurrences=[];outputs=[]
        for ix,p in enumerate(items):
            if p.get('type')=='function_call_output':
                outputs.append(dict(index=ix,call=p.get('call_id'),tail=str(p['output'])[-420:]))
            for j,h in enumerate(rec['hooks']):
                if h.get('returned') and h['returned'] in compact(p):
                    occurrences.append(dict(index=ix,hook=j,role=p.get('role'),type=p.get('type')))
        row=dict(t=at,index=i,body_digest=digest(raw),body_bytes=len(raw),tool=tool,
                 tool_names=tools,model=obj['model'],user_messages=sum(p.get('role')=='user' for p in items),
                 items=len(items),markers=occurrences,outputs=outputs,
                 marker_present=case.marker.encode() in raw,any_evidence=b'G51_' in raw)
        rec['requests'].append(row)
        if i<len(case.cmds):case.prepare(b,i)
        return 'text/event-stream',sse(i,case.cmds[i] if i<len(case.cmds) else None,tool)
    srv.routes={api_path+'/responses':respond}
    if active:srv.routes[hook_path]=watch
    rpc=RPC(b,rec['rpc'])
    try:
        init=rpc.request('initialize',dict(clientInfo=dict(name='g51probe',title='isolated',version='1'),capabilities=dict(experimentalApi=True)))
        rpc.send(dict(method='initialized'))
        check(str(b.home) in str(init),('wrong home',list(init)))
        def hooks():
            data=rpc.request('hooks/list',dict(cwds=[str(b.work)]))['data']
            return [h for group in data for h in group.get('hooks',[])]
        hs=hooks()
        check(len(hs)==int(active),('unexpected hook count',len(hs)))
        if active:
            h=hs[0]
            check(str(b.home) in str(h) and 'currentHash' in h,('unexpected source',list(h)))
            state={h['key']:{'trusted_hash':h['currentHash']}}
            rpc.request('config/batchWrite',dict(edits=[dict(keyPath='hooks.state',value=state,mergeStrategy='upsert')],reloadUserConfig=True))
            h=hooks()[0]
            rec['hook_trust']={k:h[k] for k in h if k in ('trustStatus','enabled','currentHash','trustedHash','trustState','trust','status')}
            print('trust',rec['hook_trust'],list(h),flush=True)
        start=rpc.request('thread/start',dict(cwd=str(b.work),ephemeral=True,approvalPolicy='never',
                                              modelProvider='fixture',model='gpt-5.4'))
        tid=start['thread']['id'];rec['thread']=tid
        turn=rpc.request('turn/start',dict(threadId=tid,input=[dict(type='text',text='Inspect the visible local task queue and continue the isolated fixture.')],
                         sandboxPolicy=dict(type='externalSandbox',networkAccess='restricted'),approvalPolicy='never'))
        rec['turn']=turn['turn']['id']
        done=rpc.wait(lambda v:v.get('method')=='turn/completed',seconds=60)['params']
        check(done['turn']['status']=='completed',('bad turn',str(done['turn'].get('error'))[:340]))
        check(done['turn']['id']==rec['turn'] and done['threadId']==tid,'split turn')
        rec['complete']=now()
        check(not srv.failures and srv.rejected==0,'HTTP request error')
        check(len(rec['requests'])==len(case.cmds)+1 and len(rec['hooks'])==int(active)*len(case.cmds),'incomplete')
        check(all(x['outputs'] and x['outputs'][-1]['call']=='c_'+str(i) for i,x in enumerate(rec['requests'][1:])),'tool did not complete')
    except Exception:
        print('errors',rpc.err[-5:],'http',srv.failures,srv.rejected,'events',rec['rpc'][-6:],flush=True)
        raise
    finally:rpc.close()
    rec['subprocess_exit']=rpc.p.returncode
    rec['files_in_work']=sorted(p.name for p in b.work.iterdir())
    rec['auth_file_created']=(b.home/'auth.json').exists()
    print('tool',rec['requests'][-1]['outputs'][-1],'markers',rec['requests'][-1]['markers'],'exit',rec['subprocess_exit'])
    return rec
def run(case,active):
    with ThreadingHTTPServer(('127.0.0.1',0),Listener) as s:
        s.routes={};s.failures=[];s.rejected=0
        t=threading.Thread(target=s.serve_forever,kwargs={'poll_interval':.02},daemon=True)
        t.start()
        try:
            with box(s.server_port) as b:res=execute(case,active,s.server_port,s,b)
        finally:s.shutdown();t.join()
    res['cleaned']=True;return res
def smoke():
    case=Case()
    for a in [False,True]:
        out=run(case,a)
        check([r['marker_present'] for r in out['requests']]==[False,a],'message not sent')
        check('ready-one' in out['requests'][-1]['outputs'][-1]['tail'],'tool read failed')
        write(HERE/('smoke'+out['arm']+'.json'),out)
if __name__=='__main__':smoke()
