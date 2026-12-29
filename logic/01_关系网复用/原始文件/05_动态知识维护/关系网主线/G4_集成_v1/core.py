"""G4-rc1. One project per network. 'off' retains the old G3 handoff verbatim."""
from copy import deepcopy
from collections import defaultdict
import hashlib
import json


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


class Network:
    def __init__(self, project, mode='off'):
        if mode not in ('off','A','AB') or not project:
            raise ValueError('unapproved configuration')
        self.project, self.mode = project, mode
        self.archive, self.events, self.trace = {}, [], []
        self.legacy = {}
        self.fields, self.links = {}, defaultdict(dict)
        self.waiting, self.resolved, self.seen = set(), set(), set()
        self._open = False

    def load_g3(self, result):
        """Import an entire G3 snapshot. Verify parent prefix, not chronological filename."""
        state = result['state']
        if self._open or result['prev_hash'] != digest(self.export_g3()):
            raise ValueError('wrong state parent')
        ids = {x['id']: x for x in state['archive']}
        if (len(ids) != len(state['archive']) or state['archive'][:len(self.archive)] != list(self.archive.values())
            or state['events'][:-1] != self.events or len(state['events']) != len(self.events)+1):
            raise ValueError('inconsistent history')
        for item in state['events'][-1]['items']:
            refs = item['context']+item['policy']+sum(item['evidence'],[])
            if set(refs) - ids.keys():
                raise ValueError('dangling handoff reference')
        self.archive = deepcopy(ids)
        self.events = deepcopy(state['events'])
        self.legacy = {k:deepcopy(v) for k,v in state.items() if k not in ('archive','events')}
        self.trace.append(dict(event='G3/T'+str(result['stage']), parent=result['prev_hash'],
                         state=digest(state),issue=result['issue'],answer=digest(result['answer'])))
        if digest(self.export_g3()) != digest(state):
            raise ValueError('lossy import')

    def export_g3(self):
        if not self.events:
            return None
        return deepcopy(dict(archive=list(self.archive.values()), events=self.events, **self.legacy))

    def begin(self,source,time):
        if self.mode=='off' or self._open:
            raise RuntimeError('feature disabled or uncommitted event')
        self._event, self._time = source,time
        self._edits, self._born, self._cites, self._closed = {}, [], [], []
        self._newlinks=[]
        self._open=True

    def _editing(self):
        if not self._open:
            raise RuntimeError('begin required')

    def record(self,key):
        row=self._edits.get(key) if self._open else None
        return deepcopy(row if row is not None else self.fields.get(key))

    def get(self,key,default=None):
        r=self.record(key)
        return r['value'] if r and r['status']=='valid' else default

    @staticmethod
    def changed(a,b):
        return [f for f in ('scope','sources','status','value') if (a or {}).get(f)!=b[f]]

    def put(self,key,value,sources,status='valid',scope=None):
        self._editing()
        if not isinstance(key,tuple) or len(key)!=2 or not all(isinstance(x,str) for x in key):
            raise ValueError(key)
        if value is None and status=='valid':
            status='revoked'
        if status not in ('valid','pending','revoked','future'):
            raise ValueError(status)
        if isinstance(sources,str) or (status=='valid' and not sources):
            raise ValueError('missing or malformed support')
        new=dict(value=deepcopy(value),sources=sorted(set(sources)),status=status,scope=deepcopy(scope),
                 time=self._time,event=self._event)
        old=self.fields.get(key)
        diff=self.changed(old,new)
        if diff:
            self._edits[key]=new
        else:
            self._edits.pop(key,None)
        return bool(set(diff)-{'sources'})

    def cite(self,obj,source,target):
        self._editing()
        edge=(obj,source,target)
        if edge in self.resolved or edge in self.waiting:return
        self._cites.append(edge)
        if (obj,target) in self.seen:
            self.resolved.add(edge)
            self._closed.append(edge)
        else:
            self.waiting.add(edge)

    def arrive(self,obj,source):
        self._editing()
        if (obj,source) not in self.seen:
            self.seen.add((obj,source))
            self._born.append((obj,source))
        for edge in sorted(e for e in self.waiting if e[0]==obj and e[2]==source):
            self.resolved.add(edge)
            self._closed.append(edge)
            self.waiting.remove(edge)

    def commit(self):
        self._editing()
        delta=[]
        for key,row in self._edits.items():
            old=self.fields.get(key)
            delta.append(dict(key=key,before=old,after=row,changes=self.changed(old,row)))
        self.fields.update(self._edits)
        self.trace.append(dict(event=self._event,time=self._time,patch=deepcopy(delta),sources=self._born,
                               references=self._cites,resolved=self._closed,links=self._newlinks))
        self._open=False
        return deepcopy(delta)

    def abort(self):
        self._editing()
        self.seen.difference_update(self._born)
        self.resolved.difference_update(self._closed)
        self.waiting.update(self._closed)
        self.waiting.difference_update(self._cites)
        for p,c,mask,_ in reversed(self._newlinks):
            if mask is None:self.links[p].pop(c,None)
            else:self.links[p][c]=mask
        self._open=False

    def at(self,key,through):
        if not 0<=through<=len(self.trace):
            raise IndexError(through)
        for row in reversed(self.trace[:through]):
            for d in row.get('patch',()):
                if d['key']==key:return deepcopy(d['after'])
        return None

    def read_for(self,key,scope=None):
        """A justified value requires a matching use. get() is the internal projection."""
        rec=self.record(key)
        if not rec or rec['status']!='valid' or (rec['scope'] is not None and rec['scope']!=scope):
            return None
        return rec

    def stage_group(self,key,row,seen,excluded=()):
        """Check availability only. Never turn a structural pass into semantic permission."""
        if self.mode=='off':raise RuntimeError('disabled')
        allowed=set(seen).intersection(self.archive)-set(excluded)-set(row['context'])
        proof=[dict(group=list(group),missing=sorted(set(group)-allowed)) for group in row['evidence']]
        missing=sorted(set(row['policy'])-allowed)
        use=next((r['group'] for r in proof if r['group'] and not r['missing']),None)
        refs=set(row['policy']+row['context']+sum(row['evidence'],[]))
        state=dict(groups=proof,missing_policy=missing,context=row['context'],
                   selected=use,complete=not missing and bool(use))
        self.put(key,state,refs.intersection(self.archive),status='pending',scope='locate-only')
        return state

    def hydrate(self,result):
        self.load_g3(result)
        event=self.events[-1]
        seen=set(event['arrivals'])|set(self.legacy['reread'])
        self.begin('index/T'+str(result['stage']),result['stage'])
        for i,row in enumerate(event['items']):
            key=(str(result['stage'])+'/'+row['key'],str(i))
            self.stage_group(key,row,seen,event['replaced'])
        return self.commit()

    def link(self,parent,child,watch=('value','scope','status')):
        self._editing()
        if self.mode!='AB' or not watch or set(watch)-{'sources','value','scope','status'}:
            raise ValueError('invalid subscription')
        mask=tuple(sorted(set(watch)))
        prior=self.links[parent].get(child)
        if prior!=mask:
            self._newlinks.append((parent,child,prior,mask))
            self.links[parent][child]=mask

    def children(self,parent,force=False):
        self._editing()
        if self.mode!='AB':
            raise ValueError('propagation is off')
        diff=set(self.changed(self.fields.get(parent),self._edits[parent])) if parent in self._edits else set()
        return [k for k,mask in self.links.get(parent,{}).items() if force or diff.intersection(mask)]

    def links_at(self,through):
        """Restore committed dependencies and their exact watched fields."""
        if not 0<=through<=len(self.trace):
            raise IndexError(through)
        edges={}
        for row in self.trace[:through]:
            for p,c,before,after in row.get('links',()):
                children=edges.setdefault(tuple(p),{})
                if children.get(tuple(c))!=(None if before is None else tuple(before)):
                    raise ValueError('broken dependency log')
                children[tuple(c)]=tuple(after)
        return edges
