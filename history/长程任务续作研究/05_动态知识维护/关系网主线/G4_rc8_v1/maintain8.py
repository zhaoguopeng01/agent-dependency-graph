"""Use-specific projections on G4 AB. Not a new graph store. No readers of evaluation data."""
from codec8 import ROOT,sha,fmt,pack,unpack
from copy import deepcopy
from collections import defaultdict,Counter
from pathlib import Path
import sys
sys.path.insert(0,str(ROOT.parent/'G4_集成_v1'))
from core import Network
sys.path.insert(0,str(ROOT.parent/'G4_rc5_v1'))
from directed5 import fuse

WATCH=('scope','sources','status','value')
PREFIX='use:'
def usekey(k):return (k[0],PREFIX+k[1])
def view(row):
    return [row[k] for k in ('value','status','scope','sources')] if row else None

class Archive:
    """Version-specific IDs. Fresh title/body index independent of the graph."""
    def __init__(self):
        self.docs={};self.alias={};self.duplicates={};self.origin={};self.by_key=defaultdict(list)
        self.clock='';self.reads=Counter()
    def receive(self,sid,at,title,body,keys=(),origin=None):
        doc=dict(at=at,title=title,body=body,version=sha(fmt([title,body])))
        if sid in self.alias:
            if self.duplicates[sid]!=(origin or sid,at,doc['version']):raise ValueError('cannot overwrite an alias')
            return False
        if sid in self.docs:
            if self.docs[sid]!=doc:raise ValueError('cannot overwrite a version')
            return False
        if at<self.clock:raise ValueError('sort by first visible time')
        self.clock=at
        ident=(origin or sid,doc['version'])
        if ident in self.origin:
            self.alias[sid]=self.origin[ident];self.duplicates[sid]=(ident[0],at,ident[1]);return False
        self.origin[ident]=sid;self.docs[sid]=doc
        for key in set(keys):self.by_key[key].append(sid)
        return True
    def find(self,keys,through):
        return sorted({i for k in keys for i in self.by_key.get(k,()) if self.docs[i]['at']<=through})
    def clip(self,sid,at,lines):
        doc=self.docs[sid]
        if doc['at']>at:raise ValueError('future source')
        text=doc['body'].splitlines()
        if any(not 1<=n<=len(text) for n in lines):raise ValueError('bad anchor')
        self.reads['clips']+=1
        return [doc['at'],doc['version'],doc['title'],[[i,text[i-1]] for i in sorted(set(lines))]]

class UseNet(Network):
    """Attach decision and permission to the same atomic patch, including citation-only updates."""
    def __init__(self,project,archive,policy):
        super().__init__(project,'AB')
        self.bank=archive;self.policy=policy;self.cost=Counter()
    def begin(self,source,time):
        if self.trace and time<self.trace[-1]['time']:raise ValueError('out-of-order visibility')
        return super().begin(source,time)
    def commit(self):
        try:
            for k,r in list(self._edits.items()):
                if any(self.bank.docs[s]['at']>self._time for s in r['sources']):raise ValueError('future')
                if k[1].startswith(PREFIX):raise ValueError('reserved')
                child=usekey(k)
                self.link(k,child,WATCH)
                if child not in self.children(k):continue
                action,permit=self.policy(k,r)
                self.put(child,action,r['sources'],status=permit,scope=k[1])
            delta=super().commit()
        except Exception:
            if self._open:self.abort()
            raise
        self.cost.update(base=sum(not d['key'][1].startswith(PREFIX) for d in delta),
                         views=sum(d['key'][1].startswith(PREFIX) for d in delta))
        return delta
    def card(self,k,through=None):
        get=self.record if through is None else lambda key:self.at(key,through)
        row=get(k);op=get(usekey(k))
        if row is None:
            if op:raise ValueError('orphan use')
            return None
        if op['sources']!=row['sources'] or op['scope']!=k[1]:raise ValueError('wrong support')
        return view(row)+[op['value'],op['status']]
    def branch(self,project):
        g=deepcopy(self);g.project=project;return g

def assess(now,scope,claims,groups):
    """Single use. Explicit delegated ranks only, independent complete support groups.
    Claim IDs are version-specific. A group is a list of IDs. No chaining by similarity."""
    eligible=[];future=[];past=[]
    for c in claims:
        if c['seen']>now or c['scope']!=scope or c.get('rank') is None:continue
        if now<c['from']:future.append(c['id'])
        elif c.get('until') and now>=c['until']:past.append(c['id'])
        else:eligible.append(c)
    current={c['id']:c for c in eligible}
    if not current:
        return None,'future' if future else ('revoked' if past else 'pending'),sorted(future or past)
    supported=[]
    for group in groups:
        if not group:raise ValueError('empty proof')
        items=[current[x] for x in group if x in current]
        if len(items)!=len(group):continue
        if len(set(c['origin'] for c in items))!=len(group):continue
        if len({fmt(c['decision']) for c in items})!=1:continue
        if fuse([c.get('signal','on') for c in items],'all')!='on':continue
        supported.append((min(c['rank'] for c in items),sorted(group),items[0]['decision']))
    if supported:
        rank=max(g[0] for g in supported)
        options=[g for g in supported if g[0]==rank]
        veto=[c for c in eligible if c['rank']>=rank and c.get('signal')=='conflict']
        if not veto and len({fmt(g[2]) for g in options})==1:
            _,ids,decision=min(options,key=lambda x:(len(x[1]),x[1]))
            return decision,'valid',ids
    return None,'pending',sorted(current)

class CommitLog:
    """Read actual file bytes before recording adoption. Entries never assert new authority."""
    def __init__(self):self.files={};self.history=[]
    def accept(self,branch,at,packet,folder,expected,ok=True):
        unpack(packet)
        actual={k:(folder/k).read_bytes() for k in expected if (folder/k).is_file()}
        prior=self.files.get(branch,{})
        valid=ok and actual==expected
        import hashlib
        hashes={k:hashlib.sha256(v).hexdigest() for k,v in actual.items()}
        self.history.append(dict(branch=branch,at=at,input=packet['sha'],files=hashes,
                          changes=sorted(k for k in set(actual)|set(prior) if prior.get(k)!=hashes.get(k)),
                          accepted=valid,missing=sorted(expected.keys()-actual.keys())))
        if valid:self.files[branch]=hashes
        return valid
