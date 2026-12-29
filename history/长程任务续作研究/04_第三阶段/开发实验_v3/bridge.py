"""Project-only model adapters. No outside provider, system instruction or live tool access."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime,timezone
from hashlib import sha256
import time,sys,json,os,urllib.request,urllib.error,subprocess
ROOT=Path(__file__).resolve().parent
API=ROOT.parent.parent/'02_模型接口'
sys.path.insert(0,str(API))
import gpt_api
from isolated_client import BoundaryError
LM='qwen3.8:27b-mlx-bf16'
IDENT='65e5e1c72d2df9348221ea015e404af5bc777dd60596859c4466f0432eebc60a'
GM='gpt-6.2-sol'
CLIENT=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def utc():return datetime.now(timezone.utc).isoformat()
def fmt(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(x):return sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def put(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    v=fmt(x)+'\n'
    if p.exists():
        if p.read_text()!=v:raise ValueError('conflict with prior record: '+str(p))
        return
    tmp=p.with_name(p.name+f'.{os.getpid()}.pending')
    with tmp.open('x') as f:
        f.write(v);f.flush();os.fsync(f.fileno())
    os.link(tmp,p);tmp.unlink()
def local(endpoint,data=None,timeout=420):
    assert endpoint in ['tags','version','chat']
    req=urllib.request.Request('http://127.0.0.1:11434/api/'+endpoint,data=(fmt(data).encode() if data else None),headers={'Content-Type':'application/json'})
    with CLIENT.open(req,timeout=timeout) as response:return json.load(response)
def identity(model):
    if model=='Q':
        ids={r['name']:r['digest'] for r in local('tags',timeout=12)['models']}
        if ids.get(LM)!=IDENT:raise BoundaryError('local model digest changed')
        return dict(name=LM,digest=IDENT,server=local('version',timeout=12)['version'])
    if model!='G':raise ValueError('unknown model')
    return dict(name=GM,effort='medium',client=gpt_api.qualify()['sha256'])
def obj(**props):
    return dict(type='object',properties=props,required=list(props.keys()),additionalProperties=False)
def arr(x):return dict(type='array',items=x)
STR={'type':'string'}
def enum(*k):return dict(type='string',enum=list(k))
def request(model,prompt,scheme,cap=4096):
    if model=='Q':return dict(model=LM,messages=[dict(role='user',content=prompt)],stream=False,think=False,format=scheme,
        options={'num_ctx':49152,'temperature':0,'seed':27051,'num_predict':cap},keep_alive='10m')
    if model=='G':return gpt_api.payload(prompt,model=GM,effort='medium',schema=scheme)
    raise ValueError('unknown model')
def unwrap(model,z):
    if model=='Q':
        assert z['model']==LM and z['done'] and z['message']['role']=='assistant'
        return (z['message']['content'],dict(input=z['prompt_eval_count'],output=z['eval_count'],reason=0,cached=None,stop=z.get('done_reason')))
    a=z['audit'];u=z['usage']
    assert a['base_instructions']==a['developer_instructions']=='' and a['authentication']=='chatgpt'
    assert a['isolated_dynamic_tools'] and a['per_call_ephemeral'] and a['local_transport_verified']
    assert a['tools_requested']==a['inherited_sources']==0 and a['effort']=='medium' and z['model']==GM
    assert not set(a['agent_items'])-{'userMessage','agentMessage','reasoning'}
    assert a['binary_sha256']==read(API/'.audit/runtime.json')['sha256']
    assert z['choices'][0]['finish_reason']=='stop' and type(u['prompt_tokens'])==type(u['completion_tokens'])==int
    return (z['choices'][0]['message']['content'],dict(input=u['prompt_tokens'],output=u['completion_tokens'],
        reason=u['completion_tokens_details']['reasoning_tokens'],cached=u['prompt_tokens_details']['cached_tokens'],stop='stop'))
def infer(model,prompt,schema,folder,cap=4096):
    q=request(model,prompt,schema,cap)
    put(folder/'request.json',q)
    for try_no in (1,2):
        p=folder/f'try{try_no}'
        if (p/'answer.json').exists():
            d=read(p/'answer.json')
        elif (p/'transport.json').exists():continue
        elif (p/'start.json').exists():raise RuntimeError('unresolved call, check before resuming '+str(p))
        else:
            meta=identity(model)
            put(p/'start.json',dict(utc=utc(),identity=meta,sha256=sha(fmt(q))))
            t=time.monotonic()
            try:
                d=local('chat',q) if model=='Q' else gpt_api.complete(q)
            except (TimeoutError,ConnectionError,urllib.error.URLError,OSError,RuntimeError) as e:
                if isinstance(e,BoundaryError):raise
                put(p/'transport.json',dict(utc=utc(),error=type(e).__name__,message=str(e)[:155],wall=round(time.monotonic()-t,4)))
                if try_no==2:raise
                time.sleep(6)
                continue
            d={'utc':utc(),'wall':round(time.monotonic()-t,4),'raw':d}
            put(p/'answer.json',d)
        text,cost=unwrap(model,d['raw'])
        errors=[read(j) for j in sorted(folder.glob('try*/transport.json'))]
        cost.update(wall=round(d['wall']+sum(e['wall'] for e in errors),4),retries=len(errors),request_sha256=sha(fmt(q)),gross_characters=len(prompt))
        put(folder/'usage.json',cost)
        return text,cost
    raise RuntimeError('both transport attempts failed. inspect '+str(folder))
