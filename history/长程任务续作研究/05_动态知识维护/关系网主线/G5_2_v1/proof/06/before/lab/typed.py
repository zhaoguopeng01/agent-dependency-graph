"""Adapter for *previous* typed Navidrome projections. This is a validator,
not a universal semantic extractor. It never receives a scoring module or future state."""
from g52 import fmt,require,fp,valid
from admission52 import Admission
import re
from copy import deepcopy

def plan(get):
    state=get('in/enabled.txt')
    require(state in ('on','off'),'unknown switch')
    if state=='off':
        require(get('in/002.txt')=='noop_when_disabled','unknown disabled policy')
        return []
    require(get('in/001.txt')=='register_first','unknown order')
    follow=get('in/003-02.txt');require(follow=='scan','unsupported operation')
    return ['register',follow]

def finalize_plan(get):
    return dict(action=get('calc/steps'),songCount=None)

def audience(get):
    actor=get('in/actor.txt')
    if not actor['present']:return None
    if actor['type']=='user':
        require(get('in/003-01.txt')=='per_library','policy')
        return actor['accessible']
    require(actor['type']=='service' and get('in/003-03.txt')=='aggregate','invalid service')
    f=get('in/filter.txt');require(f in ('one','all'),'unknown filter')
    return ['A'] if f=='one' else ['A','B']

def tally(get):
    libs=get('calc/scope')
    if libs is None:return dict(action=['hold'],songCount=None)
    require(get('in/003-02.txt')=='songCount','unknown field')
    n=0
    if libs:
        counts=get('in/counts.txt')
        n=sum(counts[k] for k in libs)
    return dict(action=['report'],songCount=n)

def actor(v):
    if v=='missing' or v is None:return dict(present=False)
    if v=='empty_user':return dict(present=True,type='user',accessible=[])
    if v=='background':return dict(present=True,type='service')
    raise ValueError('unrecognized actor')
def values(track,src):
    vals={}
    for k,x in src.items():
        if k in ('TASK_QUEUE.md','previous_submissions'):continue
        if k=='actor.txt':x=actor(x)
        if k=='counts.txt':
            m=re.fullmatch(r'A(\d+)_B(\d+)',x)
            require(m is not None,'counts')
            x={'A':int(m[1]),'B':int(m[2])}
        vals['in/'+k]=x
    return vals

def public_inputs(track,src):
    # Public representation shared by A and D, with no computed business result.
    v=values(track,src)
    return {k[3:]:fmt(o) if isinstance(o,dict) else o for k,o in v.items()}

class Run:
    def __init__(self,g,track,version='rules-v2'):
        self.g=g;self.track=track
        require(track in ('tag','plugin'),'track')
        jobs=({'calc/steps':plan,'calc/result':finalize_plan} if track=='plugin'
              else {'calc/scope':audience,'calc/result':tally})
        self.gate=Admission(g,track,version,jobs,'calc/result')
    def sync(self,src,phase):
        self.gate.active=False
        self.phase=phase
        require(type(phase) is int and phase>0 and self.g.x['heads'].get('observer',{}).get('release') in (None,phase),'wrong publication')
        self._raw=deepcopy(src)
        self.inputs=values(self.track,self._raw)
        self.loc={k:[k[3:]] for k in self.inputs}
        # The adapter binds its typed values to exactly the active material. A
        # normalized loader cannot silently substitute mismatched source bytes.
        for k in self.inputs:
            raw=src[k[3:]]
            if k=='in/actor.txt' and raw in ('missing',None):
                require('observer' in self.g.x['heads'] and k[3:] not in self.g.x['heads']['observer']['files'],'unproven absence')
                manifest=self.g.x['heads']['observer']
                require(self.g._body14('manifest/actor.txt')==fmt(dict(inventory=fp(manifest['files']),present=False)),'missing inventory')
                self.loc[k]=['@absence/actor.txt'];continue
            d=self.g._visible(k[3:])
            require(d['hash']==fp(raw),'visible original mismatch')
        self.binding=self.gate.maintain(self.inputs,self.loc)
        self._seal=fp([self.inputs,self.loc,self.binding,self.phase,self._raw])
        return deepcopy(self.binding)
    def packet(self):
        # No candidate, validity, stored answer, operation or grade in this view.
        self.g.available52()
        require(self.g.x['heads'].get('observer',{}).get('release') in (None,self.phase),'stale submission phase')
        require(self.gate.active and self._seal==fp([self.inputs,self.loc,self.binding,self.phase,self._raw]),'inactive or altered preparation')
        require(self.inputs==values(self.track,self._raw),'typed value mismatch')
        result=[]
        for k,head in self.binding['inputs'].items():
            if k=='@absence/actor.txt':
                require(self.g._heads['manifest/actor.txt']['version']==head and 'actor.txt' not in self.g.x['heads']['observer']['files'],'invalid missing')
                result.append(dict(source='actor.txt',at=self.phase,head=head,field=dict(present=False)))
                continue
            d=self.g._visible(k);require(d['head']==head and d['hash']==fp(self._raw[k]),'stale original')
            result.append(dict(source=k,at=d['version'],head=head,field=self.inputs['in/'+k]))
        return deepcopy(result)
    def commit(self,raw):
        require(self.gate.active,'admission not ready')
        self.packet()
        shape=(isinstance(raw,dict) and set(raw)=={'action','songCount','refs','revision'}
             and type(raw['revision']) is int and raw['revision']==self.phase
             and type(raw['action']) is list and all(isinstance(x,str) for x in raw['action'])
             and (raw['songCount'] is None or type(raw['songCount']) is int)
             and isinstance(raw['refs'],list) and all(isinstance(x,str) for x in raw['refs']))
        content={k:raw.get(k) if isinstance(raw,dict) else None for k in ['action','songCount']}
        required=set(self.binding['inputs'])
        # The schema definition is shared task metadata, never an extra operand.
        if self.track=='tag':required.discard('003-02.txt')
        if '@absence/actor.txt' in required:
            required.remove('@absence/actor.txt');required.add('actor.txt')
        allowed=required.copy()
        if self.track=='tag' and 'in/003-02.txt' in self.inputs:allowed.add('003-02.txt')
        complete=shape and required<=set(raw['refs'])<=allowed
        return self.gate.maintain(self.inputs,self.loc,proposal=dict(content=content,raw=raw,
                           admissible=bool(complete),reason='submitted' if complete else 'scope-or-citation'))

