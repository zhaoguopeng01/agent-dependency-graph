from pathlib import Path
import os,sys,json,subprocess,socketserver,shlex,queue,time,secrets,threading,re,hashlib,contextlib,sqlite3
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'lab')]
from isolated import check
from g52 import G52,fp,fmt
from vault52 import Vault52
from watch52 import FileWatch
MODEL='gpt-5.4-mini-2026-03-17'
clock=time.perf_counter_ns
def tracepoint(e):
    import traceback
    stack=traceback.extract_tb(e.__traceback__)
    return [[Path(s.filename).name,s.lineno] for s in stack[-5:]]
def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def hashb(b):return hashlib.sha256(b).hexdigest()
def digest(x):return hashb(js(x).encode())
def spec(name,desc,fields,req=None):
    return dict(type='function',name=name,description=desc,deferLoading=False,
            inputSchema=dict(type='object',properties=fields,required=list(fields) if req is None else req,additionalProperties=False))
def normal(s):
    s=re.sub(r'/private/tmp/g52_[a-zA-Z0-9_]+/isolated','/research/isolated',s)
    s=re.sub(r'(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b','<thread>',s)
    s=re.sub(r'\b(?:call|fc|msg)_[a-f0-9]{20,24}\b','<call>',s)
    s=re.sub(r'Wall time: [\d.]+ seconds','Wall time: <time> seconds',s)
    return s
def text_items(obj,role):
    return [c.get('text','') for x in obj['input'] if x.get('role')==role for c in x.get('content',[]) if isinstance(c,dict)]
def views(obj):return [s for s in text_items(obj,'developer') if s.startswith('G52/1 ')]
def outs(obj):
    return {x['call_id']:x['output'] for x in obj['input'] if x.get('type')=='function_call_output'}
def names(obj):return [x.get('name',x.get('type')) for x in obj.get('tools',[])]
def native(t):
    return t.get('name') in ('memories','g_evidence') or t.get('name','').startswith('memories.')
def shape(obj):
    inst=obj.get('instructions','')
    tools=obj.get('tools',[])
    rows=[]
    for i in obj['input']:
        rows.append(dict(type=i.get('type'),role=i.get('role'),name=i.get('name'),
                     call=i.get('call_id'),size=len(js(i).encode()),norm_hash=hashb(normal(js(i)).encode()),
                     parts=[dict(n=len(c.get('text','')),sha=hashb(normal(c.get('text','')).encode())) for c in (i.get('content') or []) if type(c) is dict]))
    return dict(fields=sorted(obj),transport_metadata_keys=sorted((obj.get('client_metadata') or {}).keys()),instructions=hashb(inst.encode()),instruction_size=len(inst),
                tools=names(obj),tool_hash=digest(tools),nonmemory_tool_hash=digest([t for t in tools if not native(t)]),
                model=obj.get('model'),reasoning=obj.get('reasoning'),items=rows,input_hash=digest(obj['input']),
                views=views(obj),output_ids=sorted(outs(obj)),user=[hashb(normal(s).encode()) for s in text_items(obj,'user')])
class Lab:
    @property
    def dynamic_names(self):return set(self.hooks)
    def tool(self,desc,fn):
        self.hooks[desc['name']]=(desc,fn)
    def dynamic(self,q):
        name=q['tool'];tid=q['threadId'];cid=q['callId'];args=q['arguments']
        check(name in self.dynamic_names and cid in self.calls,'unassigned tool')
        tool,expected,md,issued,concurrent=self.calls.pop(cid)
        check((name,args)==(tool,expected) and (tid in self.parents or tid in self.children),'routing mismatch')
        if md.get('thread_id'):check(tid==md['thread_id'],'wrong target thread')
        if md.get('turn_id'):check(q['turnId']==md['turn_id'],'wrong target turn')
        with self.lock:
            start=clock()
            if name=='submit_revision' and (concurrent!=1 or issued!=self.jobs.get('revision')):
                # An argument's revision is part of the answer, never a routing
                # key. A concurrent or stale packet cannot consume a fresh slot.
                ok,result=False,dict(status='not committed',reason='Submit one record in a separate call for the active release.')
                self.r.setdefault('uncommitted',[]).append(dict(call=cid,issued=issued,n=concurrent,now=self.jobs.get('revision')))
            else:ok,result=self.hooks[name][1](args,tid)
            self.r['dynamic'].append(dict(start=start,end=clock(),id=cid,thread=tid,turn=q['turnId'],
                                   issued=issued,concurrent=concurrent,
                                   tool=name,ok=ok,args=args,result=result))
            return ok,result
