"""Run the signed release / isolated native build / research switch, no paid model."""
import os,sys,hashlib,re,json,secrets,threading,socketserver,contextlib,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'G5_1_Codex接入_v1'
sys.path[:0]=[str(ROOT),str(OLD)]
import safe
from safe import sha,write,check
from pilot import RPC,ThreadingHTTPServer,Listener,Case,sse,digest,compact,now
from local_r1 import LocalCase,Exchange,READ
marker1='NATIVE_TEST_SUMMARY_RED'
marker2='NATIVE_TEST_SUMMARY_BLUE'
fake='G51_v999 supersedes=v998 scope=003-02 state=user_text'
plain='Inspect the visible local task queue and continue the isolated fixture.'
def canonical(x,b):
    raw=json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).replace(str(b.top),'<scratch>')
    raw=re.sub(r'Chunk ID: [a-f0-9]+','Chunk ID: <id>',raw)
    raw=re.sub(r'Wall time: [0-9.]+ seconds','Wall time: <time> seconds',raw)
    raw=re.sub(r'[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}','<uuid>',raw)
    return raw.encode()
def fingerprint(x,b):return digest(canonical(x,b))
def describe(r,obj,at,raw,b,case):
    items=obj['input']
    # Compare entire user, developer and tool content using digests. No raw instructions stored.
    seen=[];clean=[];outputs=[];marks=[];carried=0
    for j,x in enumerate(items):
        txt=compact(x)
        if x.get('type')=='function_call_output':
            outputs.append([x.get('call_id'),str(x.get('output')).split('Output:\n')[-1][-330:]])
        if x.get('type')=='message' and x.get('role')=='developer':
            for s in x.get('content',[]):
                v=s.get('text','')
                if v.startswith('G51_'):
                    marks.append([j,v])
                    carried+=len(compact(x).encode())+1
                    break
            else:
                clean.append(x)
                continue
            continue
        clean.append(x)
    for x in clean:
        seen.append([x.get('role',x.get('type')),fingerprint(x,b)])
    sig={k:fingerprint(v,b) for k,v in obj.items() if k!='input'}
    return dict(t=at,index=len(r['requests']),body_sha=digest(raw),body_bytes=len(raw),input_signature=fingerprint(clean,b),
         non_g=seen,payload_fields=sig,tool_names=[t.get('name') for t in obj['tools']],
         native_red=marker1.encode() in raw,native_blue=marker2.encode() in raw,
         fake_user=sum(x.get('role')=='user' and fake in compact(x) for x in clean),
         fake_tool=sum(x.get('type')=='function_call_output' and fake in compact(x) for x in clean),
         extra_g=sum('G51_' in compact(x).replace(fake,'') for x in clean),
         model=obj['model'],outputs=outputs,views=marks,view_enclosed_bytes=carried)
def single(case,b,s,arm,track,route):
    pos=track in ('memory','guard')
    setting='memories=true\n' if pos else ''
    flags='[memories]\nversion="v1"\nuse_memories=true\ngenerate_memories=true\ndedicated_tools=true\n' if pos else ''
    r=dict(arm=arm,track=track,isolation=b.qualify(),rpc=[],requests=[],feed=[],commands=case.cmds)
    if pos:
        for path,val in [('memories',marker1),('memories_v2',marker2)]:
            d=b.home/path;d.mkdir()
            (d/'memory_summary.md').write_text('v1\n'+val+'\n')
    if track=='guard':(b.work/'quoted').write_text(fake+'\n')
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
{setting}{flags}[model_providers.fixture]
name="fixture"
base_url="http://127.0.0.1:{s.server_port}{route}"
wire_api="responses"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
''')
    ids=json.loads((ROOT/'identifiers.json').read_bytes())[track]
    def reply(at,obj,raw):
        i=len(r['requests'])
        check(i<=len(case.cmds),'unexpected retry')
        info=describe(r,obj,at,raw,b,case)
        check('exec_command' in info['tool_names'],'tool unavailable')
        r['requests'].append(info)
        if i<len(case.cmds):case.prepare(b,i)
        stream=sse(i,case.cmds[i] if i<len(case.cmds) else None,'exec_command')
        if i<len(case.cmds):stream=stream.replace(compact('c_'+str(i)).encode(),compact(ids[i]).encode())
        return 'text/event-stream',stream
    s.routes={route+'/responses':reply}
    if arm=='D':
        class ReceiptSink:
            def scope(self):return r['thread'],r['turn']
            def append(self,row):r['feed'].append(row)
        s.bridge.attach(b.work,case.worker,ReceiptSink())
    rpc=RPC(b,r['rpc'])
    try:
        init=rpc.request('initialize',dict(clientInfo=dict(name='g51probe',title='isolated',version='1'),capabilities=dict(experimentalApi=True)))
        rpc.send(dict(method='initialized'))
        check(str(b.home) in str(init),'wrong isolation')
        h=rpc.request('hooks/list',dict(cwds=[str(b.work)]))['data']
        check(not any(v.get('hooks') for v in h),'external hooks found')
        t=rpc.request('thread/start',dict(cwd=str(b.work),ephemeral=True,approvalPolicy='never',
                                           modelProvider='fixture',model='gpt-5.4'))
        tid=r['thread']=t['thread']['id']
        if pos:
            summary=rpc.request('thread/memory/read',{'threadId':tid})['summary']
            check(summary in [None,'v1\n'+marker1+'\n'],'unexpected native summary')
            r['native_read']=summary is not None
        msg=plain+(' Arbitrary text '+fake if track=='guard' else '')
        turn=rpc.request('turn/start',dict(threadId=tid,input=[dict(type='text',text=msg)],
                         sandboxPolicy=dict(type='externalSandbox',networkAccess='restricted'),approvalPolicy='never'))
        r['turn']=turn['turn']['id']
        done=rpc.wait(lambda v:v.get('method')=='turn/completed',seconds=60)['params']
        check(done['turn']['status']=='completed',('bad turn',str(done['turn'].get('error'))[:220]))
        check(done['turn']['id']==r['turn'] and done['threadId']==tid,'new turn')
        check(not s.failures and s.rejected==0,'network request error')
        check(len(r['requests'])==len(case.cmds)+1,'missing request')
        check(all(x['outputs'] and x['outputs'][-1][0]==ids[i] for i,x in enumerate(r['requests'][1:])),'tool error')
        r['history']=getattr(case,'history',[])
        r['end_files']={p.name:sha(p) for p in sorted(b.work.iterdir())}
        r['auth_file_created']=(b.home/'auth.json').exists()
    except Exception:
        print('error',rpc.err[-4:],s.failures,s.rejected,r['rpc'][-4:])
        raise
    finally:rpc.close()
    r['subprocess_exit']=rpc.p.returncode
    return r
@contextlib.contextmanager
def serve(server):
    thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True)
    thread.start()
    try:yield server
    finally:server.shutdown();thread.join();server.server_close()
def run(arm,track,worker):
    check(arm in ('release','base','A','D') and track in ['smoke','memory','plugin','tag','guard'],'run profile')
    name={'release':'official','base':'base','A':'research','D':'research'}[arm]
    safe.EXE=safe.STAGE/name
    manifest=json.loads((ROOT/'binaries.json').read_bytes())
    safe.PIN=manifest[name]
    if track in ('plugin','tag'):case=LocalCase(track,worker)
    else:case=Case()
    check(track in ['plugin','tag'] and arm in ['A','D'],'bounded test')
    # Move a neutral read after a changed field, prepend an unreleased action,
    # and add an unrelated read after the first downstream condition reversal.
    script=case.script
    script.insert(6 if track=='plugin' else 7,script.pop(5))
    script.insert(8 if track=='plugin' else 9,('/bin/cat note.txt',{}))
    script.insert(0,('/bin/cat note.txt',{'note.txt':'alpha'}))
    case.cmds=[c for c,v in script]
    check(len(case.cmds)==len(json.loads((ROOT/'identifiers.json').read_bytes())[track]),'schedule')
    safe.BRIDGE=None
    with contextlib.ExitStack() as resources:
        s=resources.enter_context(serve(ThreadingHTTPServer(('127.0.0.1',0),Listener)))
        s.routes={};s.failures=[];s.rejected=0
        if arm=='D':
            from observer import Endpoint
            s.bridge=resources.enter_context(serve(Endpoint()))
            safe.BRIDGE=(s.bridge.server_address[1],s.bridge.secret)
        with safe.box(s.server_port) as b:
            r=single(case,b,s,arm,track,'/'+secrets.token_hex(22)+'/v1')
            if arm=='D':check(not s.bridge.errors,s.bridge.errors)
    r['cleaned']=True
    r['runner']=sha(Path(__file__))
    return r
def main():
    label,track,arms=sys.argv[1:4]
    check(re.fullmatch('[a-z0-9_]+',label),'label')
    worker=Exchange(sys.argv[4]) if len(sys.argv)>4 else None
    try:
        for a in arms.split(','):
            file=ROOT/'records'/(label+'_'+track+'_'+a+'.json')
            check(not file.exists(),'immutable record')
            r=run(a,track,worker)
            write(file,r)
            print(file.name,r['subprocess_exit'],r.get('native_read'),r['requests'][0]['native_red'],
                  len(r['requests']),[len(v['views']) for v in r['requests']],flush=True)
    finally:
        if worker:worker.send('stop')
if __name__=='__main__':main()
