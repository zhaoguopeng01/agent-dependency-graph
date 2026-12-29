"""A bounded pointer to an exact, still visible public snapshot.

An index, approval, stored message, partial read or a model-supplied id is not
evidence of present context. A missing link rolls back to a self-contained view.
No persistence of the shortcut. All authority remains in the graph.
"""
from dataclasses import dataclass,replace
from collections import Counter
from copy import deepcopy
import json
from g53 import material,fp,require
from host import js,digest,clock

MAX_RETURN=8192        # output bytes for this optional route, not a file-count cap
MAX_LINKS=128          # cold reset at this many simultaneously necessary replies
def length(x):return len(js(x).encode('utf-8'))

@dataclass(frozen=True)
class Link:
    position:int
    start:int
    revision:int
    target:str
    kind:str
    payload:str
    args:str
    call:str
@dataclass(frozen=True)
class Base:
    revision:int
    target:str
    versions:dict
    chain:tuple

def snapshot(c):
    """All active public material, no use of computed roots to preselect an answer."""
    g=c.g; g.available52()
    m=g.x['heads']['observer']
    require(m['release']==c.version and m['files']==c.pins,'unpublished')
    result={}
    for name,code in sorted(m['files'].items()):
        s=g._visible(name)
        require(s['file_digest']==code,'source drift')
        result[name]=s['head']
    require(set(result)=={p for p,v in g.x['sources'].items() if v['active']},'unreleased item')
    return result

def scope(c,who):
    if not (who==c.lab.thread and who in c.lab.parents and who not in c.children
            and who in c.inflight and c.tasks.get(who) and c.lab.turn):return
    if c.track and c.missions.get(who)!=(c.track,c.tasks[who]):return
    return fp([c.scope,who,c.lab.turn,c.tasks[who],c.track,c.expected_policy,c.assignment,
               c.run.gate.contract if c.run else None])

class Window:
    def __init__(self):
        self.anchor=None
        self.proposed=None
    def clear(self):
        self.anchor=self.proposed=None
    def _check(self,c,who,stamp,base,request,record,*,owner=False):
        if not base or not stamp or base.target!=stamp or base.revision>c.version or len(base.chain)>=MAX_LINKS:return False
        if not request:return False
        if owner:
            if c.issuing is not None:return False
        elif not c.issuing or c.issuing[:3]!=(len(c.lab.requests),who,c.lab.turn):return False
        if c.track and not c.run:return False
        o,m=request
        if not (m.get('thread_id')==who and m.get('turn_id')==c.lab.turn and m.get('compact') is False
                and m.get('request_kind')=='turn' and not m.get('turn_trigger') and record.get('done')
                and m==record.get('metadata') and record.get('request',{}).get('input_hash')==digest(o['input'])):
            return False
        entries={};occurrences=Counter();calls={};invocations=Counter()
        for i,v in enumerate(o['input']):
            if v.get('type')=='function_call':
                k=v['call_id'];invocations[k]+=1
                calls[k]=(i,v)
            if v.get('type')=='function_call_output':
                k=v['call_id'];occurrences[k]+=1
                entries[k]=(i,v.get('output'))
        marker=-1
        for link in base.chain:
            if link.position>=len(c.r['dynamic']) or not 0<link.start<len(c.lab.requests):return False
            origin=c.r['requests'][link.start-1]
            if not origin.get('done') or origin['metadata']!=m:return False
            matching=[a for a in origin['actions'] if a.get('call_id')==link.call]
            if len(matching)!=1 or matching[0].get('type')!='function_call' or matching[0].get('name')!=link.kind:return False
            event=c.r['dynamic'][link.position]
            cid=event['id']
            if not (link.target==stamp and event['ok'] is True and event['thread']==who
                    and event['turn']==c.lab.turn and event['issued']==link.revision
                    and event['tool']==link.kind and cid==link.call and occurrences[cid]==invocations[cid]==1):return False
            pos,text=entries[cid]
            where,call=calls[cid]
            if pos<=marker or where>=pos or type(text) is not str or call.get('name')!=link.kind:return False
            if fp(json.loads(call.get('arguments','')))!=fp(event['args']):return False
            marker=pos
            r=event['result']
            # Both the trusted dynamic receipt AND its serialized body must still be present.
            if fp(event['args'])!=link.args or fp(r)!=link.payload:return False
            if link.kind not in ('g_evidence','read_public'):return False
            if text!=js(r):return False
        return bool(base.chain)
    def for_review(self,c,who,paths):
        """Return exact positions from a retained current, complete display, not approval.
        A trusted review can avoid reissuing open commands. It still revalidates
        every selected position with the unchanged owner_check in G5.2.
        """
        base=self.proposed or self.anchor
        require(base and base.revision==c.version and base.versions==snapshot(c),'no complete current view')
        require(c.lab.requests and len(c.lab.requests)==len(c.r['requests']),'no receipt')
        require(type(paths) is list and paths and all(type(k) is str for k in paths)
             and len(set(paths))==len(paths) and set(paths)<=set(base.versions),'out of scope review')
        try:ok=self._check(c,who,scope(c,who),base,c.lab.requests[-1],c.r['requests'][-1],owner=True)
        except (TypeError,KeyError,IndexError,ValueError,AttributeError,RecursionError):ok=False
        require(ok,'full receipt not present')
        present={}
        for link in base.chain:
            r=c.r['dynamic'][link.position]['result']
            for k in r.get('removed',()):present.pop(k,None)
            present.update(r['material'])
        require(set(present)==set(base.versions),'incomplete reconstructed inventory')
        refs=[]
        for path in paths:
            s=c.g._visible(path)
            require(fp(present[path])==s['hash'],'not current')
            refs.append(dict(path=path,head=s['head'],version=s['version'],lo=1,hi=len(s['lines']),text=present[path]))
        return refs
    def visible(self,c,who):
        stamp=scope(c,who)
        require(stamp,'not a current consumer')
        if len(c.lab.requests)==len(c.r['requests']) and c.lab.requests:
            base=self.proposed or self.anchor
            try:
                if self._check(c,who,stamp,base,c.lab.requests[-1],c.r['requests'][-1]):
                    self.anchor=base;self.proposed=None
                    return base
            except (TypeError,KeyError,IndexError,ValueError,AttributeError,RecursionError):pass
        self.clear()
        return None
    def register(self,c,who,versions,payload,*,args=None,base=None):
        stamp=scope(c,who)
        if not stamp or not c.issuing or c.issuing[:3]!=(len(c.lab.requests),who,c.lab.turn) or (c.track and not c.run):return
        kind='read_public' if args is None else 'g_evidence'
        link=Link(len(c.r['dynamic']),len(c.lab.requests),c.version,stamp,kind,fp(payload),fp(args),c.issuing[3])
        chain=(base.chain if base else ())+(link,)
        self.proposed=Base(c.version,stamp,dict(versions),chain)
    def dispatched(self,c,q,result):
        b=self.proposed
        if not b or b.chain[-1].call!=q['callId'] or b.chain[-1].kind!='read_public':return
        end=b.chain[-1]
        ok,r=result
        if not (ok and r.get('revision')==end.revision and fp(r.get('material'))==end.payload
                and r.get('approved') is False and r.get('absent')==[]):
            self.clear();return
        self.proposed=replace(b,chain=b.chain[:-1]+(replace(end,args=fp(q['arguments']),payload=fp(r)),))
    def read_public(self,c,who,paths):
        # A full read via the common tool is eligible too. Registration alone
        # asserts nothing; the delivery and payload checks happen on use.
        if not scope(c,who) or not c.pins or set(paths)!=set(c.pins):return
        versions=snapshot(c)
        sources=c.lab.jobs.get('visible',{})
        if set(sources)==set(versions) and all(fp(sources[p])==c.g._visible(p)['hash'] for p in sources):
            self.register(c,who,versions,sources)

def project(c,who,a):
    start=clock()
    require(a=={'op':'next'} and c.indexed.get(who)==(c.version,scope(c,who)),'fresh index required')
    versions=snapshot(c)
    base=c.window.visible(c,who)
    # No inferred solution, rule input set, right-answer flag or grader view.
    earlier=c._carry(who,True)
    status='review' if c.track and not c.run else ('initial' if c.track else 'sources')
    if earlier:status=earlier['state']
    common=dict(revision=c.version,state=status,can_authorize=False)
    if earlier and earlier['reusable']:
        active=c.g.x['decisions'][c.track]['active']
        pins=c.g.x['receipts'][active]['basis53']['roles']['cited']
        common['prior']=dict(revision=earlier['origin'],record=deepcopy(earlier['record']),
             refs=sorted({k for keys in pins.values() for k in keys}),rev=earlier['rev'])
    if c.track=='tag' and 'actor.txt' not in versions:common['absent']=['actor.txt']
    if not c.run and c.track:common['unresolved']='rules or inputs require review'
    def describe(prev):
        prior=prev.versions if prev else {}
        body=dict(**common,base=prev.revision if prev else None,material={})
        gone=sorted(prior.keys()-versions.keys())
        if gone:body['removed']=gone
        return body,[p for p,v in versions.items() if prior.get(p)!=v]
    out,needed=describe(base)
    if length(out)>MAX_RETURN//2:
        base=None;out,needed=describe(None)
    # An explicitly partial result is never a base. Include a pinned continuation
    # for long documents; all published originals remain independently readable.
    pending=[];seen=[];refs=[]
    used=length(out)
    for name in needed:
        doc=c.g._visible(name)
        if sum(line['chars'] for line in doc['lines'])+used>MAX_RETURN:
            pending.append(name);continue
        text,v=material(c.g,name)
        require(versions[name]==v,'changed while reading')
        amount=length(name)+1+length(text)+int(bool(seen))
        if used+amount>MAX_RETURN-192:
            pending.append(name);continue
        used+=amount;seen.append(name)
        out['material'][name]=text
        refs.append(dict(path=name,version=doc['version'],head=v,lo=1,hi=len(doc['lines'])))
    if pending:
        out.update(partial=True,pending_count=len(pending),fetch='list/open or read_public')
        out['pending']={}
        for name in pending:
            if length(out)+length(name)+30>MAX_RETURN:break
            out['pending'][name]=versions[name][:24]
    require(length(out)<=MAX_RETURN,'use list/open')
    if refs:
        c.g.remember_read(who,refs);c.dirty=True
    if not pending:c.window.register(c,who,versions,out,args=a,base=base)
    else:c.window.clear()
    # Record hashes, versions and positions, not duplicate file bodies.
    c.r['v4r3']['views'].append(dict(thread=who,at=c.version,scope=scope(c,who),state=status,
        base=out['base'],anchors=[v.position for v in base.chain] if base else [],
        current=fp(versions),supplied={p:versions[p] for p in seen},
        withheld=len(pending),skipped=len(versions)-len(needed),removed=out.get('removed',[]),
        public_bytes=sum(len(x.encode()) for x in out['material'].values()),
        response=fp(out),bytes=length(out),elapsed_ns=clock()-start))
    return out
