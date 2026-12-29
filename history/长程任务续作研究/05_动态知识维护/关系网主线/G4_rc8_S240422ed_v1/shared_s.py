"""Shared, replayable, bounded Codex subscription transport for a single experiment."""
from pathlib import Path
import hashlib, json, sys, threading, time
from collections import defaultdict
P=Path(__file__).resolve().parent
G=P.parent
D=G.parent
sys.path[:0]=[str(G/'G4_rc8_v1'),str(D/'B_第三批_执行_v1')]
import trial3 as tr
from codec8 import fmt,sha,pack,unpack,tokens
from maintain8 import UseNet,Archive,CommitLog,WATCH,assess
from bridge import obj,arr,STR,enum,read,put,utc
WINDOW=475000
TOTAL=128000
OPEN=16384
ONE=4096
ARMS=('R','H','G')
def pin(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def fp(d):return sha(fmt(d))
def check(f,value,live):
    if live:put(f,value)
    if read(f)!=json.loads(fmt(value)):raise ValueError('replay disagrees: '+str(f))
def tag(t):return 'T'+str(t)
def stage(t):return P/'runs'/tag(t)
def files(t,m):return stage(t)/m/'files'
def table(t,m):return read(stage(t)/m/'result.json')
def sources(t):
    assert 1<=t<=6
    docs=[]
    for i in range(1,t+1):
        d=read(P/'archive'/(tag(i)+'.json'))
        start=docs[-1]['utc'] if docs else ''
        assert all(start<r['utc'] and r['utc'][:10]<=d['through'] for r in d['arrival'])
        docs+=d['arrival']
    assert len(docs)==len({r['id'] for r in docs})==len({r['utc'] for r in docs})
    assert docs==sorted(docs,key=lambda x:x['utc'])
    return docs,[r['id'] for r in d['arrival']],d['through']
def history(t,m):
    branch={}
    for i in range(1,t):
        p=files(i,m);r=table(i,m)
        assert r['arm']==m and r['stage']==i
        found={f.name:f.read_text() for f in p.glob('*.md')}
        assert {k:sha(v) for k,v in found.items()}==r['delivered']
        branch[tag(i)]=found
    return branch
def recent(branch):
    return next(((k,v) for k,v in reversed(list(branch.items())) if v),('',{}))
def write_bytes(p,b,live):
    if live and not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as w:w.write(b)
    assert p.read_bytes()==b,p
serial=threading.Lock()
mutex={}
class Bill:
    """Reuse only byte-identical requests for the same role, phase and observable tool state."""
    def __init__(self,t,live):
        self.t=t;self.live=live;self.logs=[]
    @property
    def used(self):return sum(c['input']+c['output'] for c in self.logs)
    @property
    def left(self):return TOTAL-self.used
    def query(self,role,prompt,form,visibility):
        request=tr.bridge.request('G',prompt,form)
        identity=tr.bridge.sha(tr.bridge.fmt(request))
        key=fp([self.t,role,identity,visibility])
        dest=stage(self.t)/'calls'/key
        with serial:lock=mutex.setdefault(key,threading.Lock())
        with lock:
            if self.live and not (dest/'usage.json').exists():
                check(dest/'visibility.json',dict(role=role,visible=visibility,request=identity),True)
                if not (dest/'request.json').exists():print(tag(self.t),'Sol',role,key[:9],tokens(prompt),utc(),flush=True)
                tr.isolated(prompt,form,dest,False)
            check(dest/'visibility.json',dict(role=role,visible=visibility,request=identity),False)
            s,u=tr.isolated(prompt,form,dest,True)
            assert u['window']==WINDOW and u['request_sha256']==identity and u['input']>=tokens(prompt)*.85
            try:answer=json.loads(s)
            except ValueError:answer=None
            size=tokens(tr.bridge.fmt(answer) if answer is not None else s)
            self.logs.append(dict(role=role,key=key,structured=size,**u))
            if self.used>TOTAL:return None,'over_total'
            if size>ONE:return None,'over_output'
            if not isinstance(answer,dict):return None,'unreadable'
            return answer,''
    def can(self,prompt):
        # estimate before sending and apply the real supplier count afterwards
        return tokens(prompt)+550<self.left

