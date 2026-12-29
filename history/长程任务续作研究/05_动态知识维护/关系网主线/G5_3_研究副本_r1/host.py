"""Offline integration. All native calls go through the unmodified G5.3 adapter.
No access to its private graph, no intervention in its approval gates.
"""
import json,sys
from pathlib import Path
from copy import deepcopy
from collections import defaultdict
from impact import Index,sha
ROOT=Path(__file__).resolve().parent
V4=ROOT.parents[1]/'论文实验线'/'离线接入_v4'
sys.path.insert(0,str(V4))
from graph.adapter import GraphAdapter

def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def require(ok,msg):
    if not ok:raise ValueError(msg)

class Review:
    def __init__(self,g):
        self.g=g
        self.docs={};self.work={};self.readlog=[];self.bindings={};self.task=None
        self.pending={};self.stage=0;self.ledger=[];self.records=[];self.entries={}
        self.history={};self.tape=[];self.retired=[]
    def start(self,n,files,task):
        self.g.publish(n,files,task)
        self.tape.extend(self.readlog);self.stage=n;self.task=task;self.readlog=[]
        if self.docs:
            updates={p:files.get(p,'') for p in self.docs.keys()|files.keys() if self.docs.get(p)!=files.get(p)}
            self.apply(self.docs,updates,self.bindings)
        self.docs=dict(files)
        self.history[n]={p:sha(t) for p,t in self.docs.items()}
        self.index=Index(self.docs)
        # Refresh advisory pointers at each publication. Original evidence stays
        # pinned in ledger; an old citation must never attest to a new version.
        for path,entry in self.entries.items():
            now=self.index.bind(self.work[path],set())
            for x in now['links']:
                x['source_sha']=sha(self.docs[x['path']])
                x['read_span']=False
                x['reindexed']=True
            self.bindings[path]=now
    def observe(self,path,text,*,lo=1,hi=None,stage=None,expected=None,via='ordinary'):
        # Non-current requests require an independently pinned hash. Neither
        # historical nor partial evidence is promoted to a current full read.
        origin=self.stage if stage is None else stage
        if origin!=self.stage:
            require(origin in self.history and path in self.history[origin] and self.history[origin][path]==expected,'missing historical pin')
            src=None
        else:
            src=self.docs.get(path,self.work.get(path))
            require(src is not None,'unknown read')
        if src is not None:
            lines=src.splitlines(keepends=True)
            hi=len(lines) if hi is None else hi
            require(0<lo<=hi<=len(lines) and ''.join(lines[lo-1:hi])==text,'read mismatch')
            expected=sha(src)
        elif (lo,hi)!=(1,None):raise ValueError('verify the historical body before slicing')
        else:require(expected==sha(text),'wrong historical body')
        self.readlog.append(dict(stage=origin,path=path,head=expected,span=sha(text),lo=lo,hi=hi,via=via))
        return text
    def public_read(self,read,path,*,stage=None,lo=1,hi=None):
        """Use the same Session.perform interface used by other methods.
        Check the complete historical body against its release digest before slicing.
        """
        args={'path':path}
        previous=stage is not None and stage!=self.stage
        if previous:args.update(stage=stage)
        else:
            args.update(lo=lo)
            if hi is not None:args.update(hi=hi)
        body=read('read',**args)
        self.observe(path,body,stage=stage,expected=self.history.get(stage,{}).get(path),
                    via='prior-public' if previous else 'range-public',
                    lo=1 if previous else lo,hi=None if previous else hi)
        self.records.append(dict(stage=stage if previous else self.stage,path=path,lo=lo,hi=hi,
            bytes=len(body.encode()),hash=sha(body),via='public-read'))
        if not previous:return body
        rows=body.splitlines(keepends=True)
        require(1<=lo<=(len(rows) if hi is None else hi)<=len(rows),'historical range')
        return ''.join(rows[lo-1:hi])
    def read(self,p):
        return self.observe(p,self.g.read(p))
    def pointers(self):
        rows=[];more=True
        while more:
            r=self.g.query('list',offset=len(rows))
            require(r['items'] or not r['more'],'stalled listing')
            rows.extend(r['items']);more=r['more']
        return {r['path']:r for r in rows if r['kind'] in ('source','draft')}
    def fetch(self,p,rev,lo=1,hi=None,via='automatic'):
        args=dict(path=p,rev=rev,first=lo)
        if hi is not None:args['last']=hi
        chunks=[]
        while True:
            packet=self.g.query('open',**args)
            chunks.append(packet['text'])
            nxt=packet.get('next_offset')
            if nxt is None:break
            require(nxt>args.get('offset',0),'stalled page')
            args['offset']=nxt
        result=self.observe(p,''.join(chunks),lo=lo,hi=hi,via=via)
        self.records.append(dict(stage=self.stage,path=p,rev=rev,lo=lo,hi=hi,
                                 pages=len(chunks),bytes=len(result.encode()),hash=sha(result),via=via))
        return result
    def seen(self):
        return {(i['path'],i['head']) for i in self.readlog if i['stage']==self.stage
                and i['head']==i['span'] and i['via']!='automatic'}
    def write(self,p,text):
        old=self.work.get(p)
        if old and old!=text:
            self.apply(self.work,{p:text},{k:v['work'] for k,v in self.entries.items() if k!=p})
        self.g.write(p,text)
        if p in self.pending and old!=text:
            self.retired.append(dict(path=p,head=sha(old),pending=self.pending.pop(p),resolved=False))
        
        primary=self.index.bind(text,self.seen())
        for edge in primary['links']:
            edge['read_span']=any(r['stage']==self.stage and r['path']==edge['path'] and
                    r['head']==sha(self.docs[edge['path']]) and r['lo']<=edge['line']<=(r['hi'] or 0)
                    and r['via']!='automatic' for r in self.readlog)
        # Only previously returned work, not unrelated drafts on disk.
        visible={k:v for k,v in self.work.items() if k!=p and (k,sha(v)) in self.seen()}
        # If a later order rewrites the same file, old links may seed a new
        # check. They never inherit confirmation or current-read status.
        prior=self.entries.get(p,{}).get('work',{}).get('links',[])
        hints={x['path'] for x in prior}
        visible.update({k:v for k,v in self.work.items() if k!=p and k in hints})
        secondary=Index(visible).bind(text,self.seen())
        for e in secondary['links']:
            e['prior_only']=not e['read']
            e['source_sha']=sha(visible[e['path']])
        for e in primary['links']:e['source_sha']=sha(self.docs[e['path']])
        self.bindings[p]=primary
        self.work[p]=text
        self.entries[p]=dict(work=secondary,source=primary,question=sha(self.task),stage=self.stage)
        self.ledger.append(dict(path=p,stage=self.stage,binding=self.entries[p]))
    def apply(self,old,updates,bindings):
        reasons=Index(old).notify(bindings,updates)
        for key,binding in bindings.items():
            for edge in binding['links']:
                item=edge['path']
                if item in updates and item in old and edge['source_sha']!=sha(old[item]):
                    reasons.setdefault(key,[]).append(dict(kind='stale-pointer',source=item,
                            trigger=item,line=edge['line'],new_line=0,why=['stale-pointer']))
        # Include upstream work-product hops as review hypotheses, never approvals.
        todo=list(reasons)
        while todo:
            parent=todo.pop()
            for child,v in self.entries.items():
                if child in reasons:continue
                links=[x for x in v['work']['links'] if x['path']==parent and
                       sha(self.work.get(parent,''))==x['source_sha']]
                if links:
                    reasons[child]=[dict(x,via=parent,why=['upstream-review']) for x in reasons[parent]]
                    todo.append(child)
        for target,items in reasons.items():
            self.pending.setdefault(target,[]).extend([dict(event=self.stage,target_sha=sha(self.work[target]),
                previous=sha(old[r['source']]),old_excerpt=next(iter(old[r['source']].splitlines()[r['line']-1:r['line']]),'') if r['kind']!='stale-pointer' else '',revision=sha(updates[r['trigger']]),**r) for r in items])
    def review(self):
        """Do not change the underlying changed flags. Fetch the exact location
        needed to check a candidate, widening to the complete body on ambiguity.
        No read or match is a semantic confirmation.
        """
        items=self.pointers()
        legacy={p for p,r in items.items() if r['kind']=='draft' and r['state']=='changed'}
        escalated=set();priority=set(self.pending);checks=defaultdict(list)
        todo=defaultdict(set)
        for name,changes in self.pending.items():
            for x in changes:
                p=x['trigger'];source=x['source']
                if x['target_sha']!=sha(self.work[name]) or p not in items or x['revision']!=sha(self.docs.get(p,self.work.get(p,''))):
                    escalated.add(name);continue
                todo[p].add((name,x.get('new_line',x['line']),x['kind']))
                if p!=source:
                    if source not in items or x['previous']!=sha(self.docs.get(source,self.work.get(source,''))):
                        escalated.add(name)
                    else:todo[source].add((name,x['line'],'context'))
        for p,targets in sorted(todo.items()):
            indices={line for _,line,_ in targets}
            public=self.docs.get(p,self.work.get(p,''))
            if not public.splitlines():
                escalated.update(name for name,_,_ in targets);continue
            rev=items[p]['rev']
            valid={i for i in indices if 1<=i<=len(public.splitlines())}
            partial={i:self.fetch(p,rev,i,i) for i in sorted(valid)}
            uncertain=(valid!=indices or len(indices)>1 or
                any(k=='possible-amendment' for _,_,k in targets))
            full=None
            if uncertain:
                full=self.fetch(p,rev) if len(public.splitlines())>1 or valid!=indices else partial[1]
            for name,line,why in sorted(targets):
                if line not in partial:escalated.add(name)
                checks[name].append(dict(path=p,line=line or None,rev=rev,kind=why,
                    exact_line_returned=line in partial,expanded=uncertain,
                    text=full if uncertain else partial[line]))
        previous={r['path'] for r in self.retired if not r['resolved']}
        return dict(native=sorted(legacy),first=sorted(priority),union=sorted(priority|legacy|previous),
            unresolved=sorted((legacy-priority)|escalated|previous),checks=dict(checks),reasons=deepcopy(self.pending),
            authorizations=0,records=deepcopy(self.records),source_reads=len(self.readlog),
            ledger_bytes=len(canonical(self.ledger).encode()))
    def close_stage(self):
        pin=self.g.end_stage()
        obs=dict(stage=self.stage,docs=self.docs,work=self.work,entries=getattr(self,'entries',{}),
                 ledger=self.ledger,pending=self.pending,pin=pin,records=self.records,readlog=self.readlog,history=self.history,tape=self.tape,retired=self.retired,bindings=self.bindings)
        payload=canonical(obs)
        self.g.close()
        return payload,sha(payload)
    @classmethod
    def resume(cls,path,data,pin):
        require(sha(data)==pin,'research manifest changed')
        saved=json.loads(data)
        g=GraphAdapter.resume(path,saved['pin'])
        obj=cls(g)
        for k in ('stage','docs','work','entries','ledger','pending','records','readlog','tape','retired','bindings'):setattr(obj,k,saved[k])
        obj.history={int(n):paths for n,paths in saved['history'].items()}
        return obj
