"""Replay the frozen host's actual dispatch path without an app or model.
Only request receipt envelopes and the scripted order of calls are simulated.
"""
import sys,os,tempfile,threading
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
from contextlib import contextmanager
from fixtures53 import *
import runtime53,runtime52
from business import Operations,HANDOFF
from host import Lab,js,clock,shape,digest
from channel import put
from context53 import length

class Session:
    tool=Lab.tool
    dynamic_names=Lab.dynamic_names
    dynamic=Lab.dynamic
    def __init__(self,root,track='tag',modern=True,*,archive=True,assign=True,adapter=None):
        self.b=SimpleNamespace(top=root,work=root/'work',d=root,home=root/'home')
        self.b.work.mkdir();self.b.home.mkdir()
        self.d=True;self.operator=None
        self.requests=[];self.jobs={};self.r=dict(dynamic=[],scans=[],edits=[],requests=[],cold=[])
        self.parents={'reader'};self.children=set();self.hooks={};self.lock=threading.RLock()
        self.thread='reader';self.turn='one';self.calls={};self.output=[];self.track=track
        self.events=[];self.seq=0
        self.op=Operations(self,track) if track else None
        if modern:runtime53.attach(self,'public-operations',None,adapter=adapter)
        else:runtime52.attach(self,'public-operations')
        if track:
            if archive:
                put(self,0,self.op.old)
                self.operator.task(HANDOFF,self.thread)
                self.index()
                self.operator.finish(self.thread,self.turn,'Logged the public handover.')
                self.turn='two'
            self.operator.track=track
            self.operator.expected_policy={k:fp(v) for k,v in self.op.old.items()}
            self.op.advance()
            if assign:self.designate()
    def designate(self,question=None):
        q=question if question else prompt(self.track)
        if self.track:
            self.op.designate(self.thread,q)
            self.operator.bind_consumer(self.thread,q)
        self.operator.task(q,self.thread)
        self.index()
    def index(self):
        self.last_index=self.operator.index(self.thread,None,[])
        return self.last_index
    def request(self,*,body=None,modify=None,compact=False,done=True,alternate=None):
        # A fabricated envelope is an assumption of *local* visibility only.
        # Use real Lab shapes and dynamic dispatch. No network/LLM exists here.
        m=dict(turn_id=self.turn,thread_id=self.thread,request_kind='turn',compact=compact)
        if alternate:m.update(alternate)
        o=dict(instructions='offline',tools=[v[0] for v in self.hooks.values()],
               input=deepcopy(self.output if body is None else body))
        if modify:modify(o)
        row=dict(start=clock(),metadata=m,request=shape(o))
        if done:row['done']=clock()
        self.requests.append((o,m));self.r['requests'].append(row)
        return row
    def call(self,name,args,*,perform=True,successful=True,record=True):
        self.seq+=1
        label='test_'+str(self.seq)
        md=dict(thread_id=self.thread,turn_id=self.turn)
        a=deepcopy(args)
        if self.r['requests']:
            self.r['requests'][-1].setdefault('actions',[]).append(dict(type='function_call',name=name,call_id=label))
        self.calls[label]=(name,a,md,self.jobs.get('revision'),1)
        ok,out=self.dynamic(dict(tool=name,threadId=self.thread,turnId=self.turn,callId=label,arguments=a))
        if successful is not None:assert ok is successful,(name,a,self.jobs.get('revision'),out)
        x=dict(type='function_call',name=name,call_id=label,arguments=js(a))
        y=dict(type='function_call_output',call_id=label,output=js(out))
        if perform:self.output.extend([x,y])
        if record:self.events.append(dict(tool=name,phase=self.r['dynamic'][-1]['issued'],args=a,body=deepcopy(out),
                    bytes=length(out),wire=length(x)+length(y)))
        return out
    def step(self,op='next',**kwargs):
        return self.call('g_evidence',{'op':op,**kwargs})
    def advance(self,submission):
        z=self.call('submit_revision',submission)
        if self.op.open is not None:self.index()
        return z
    def restore(self):
        self.operator.restart()
        self.designate()
    def close(self):
        self.operator.close()

@contextmanager
def session(*args,**kw):
    with tempfile.TemporaryDirectory(prefix='g52_',dir='/private/tmp') as name:
        s=Session(Path(name).resolve(),*args,**kw)
        try:yield s
        finally:s.close()
def old(name='runA1'):
    return next(x for x in history() if x['name']==name)['raw']
def merge(response,previous=None):
    assert not response.get('partial')
    if response['base'] is None:
        data={}
    else:
        assert previous is not None and previous[0]==response['base']
        data=dict(previous[1])
    for k in response.get('removed',[]):del data[k]
    data.update(response['material'])
    assert all(k not in data for k in response.get('absent',[]))
    return response['revision'],data

