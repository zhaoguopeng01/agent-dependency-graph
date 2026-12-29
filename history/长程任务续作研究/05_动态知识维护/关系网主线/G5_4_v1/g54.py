"""G5.4 offline, single writer. Python 3.12 -I -B -S.
Ordinary reads are observations. Only an instrumented computation can claim
an input was consumed, and that claim is scoped to its operation and version.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import csv
import io
import json
import os
import sys

HERE = Path(__file__).resolve().parent
R1 = HERE.parent / 'G5_3_研究副本_r1'
V4 = HERE.parents[1] / '论文实验线' / '离线接入_v4'
VERSION = 'G5.4'

def require(ok, why):
    if not ok:
        raise ValueError(why)

def digest(data):
    return sha256(data).hexdigest()

def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':')).encode()

def ordered_json(value):
    # Function inputs can be order-sensitive, even when their dictionaries
    # compare equal. Store this representation through sorted checkpoints.
    return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=False,separators=(',',':'))

def checked(p, pin):
    require(p.is_file() and p.resolve() == p and p.stat().st_nlink == 1, 'unexpected file')
    raw = p.read_bytes()
    require(digest(raw) == pin, 'digest mismatch: ' + p.name)
    return raw

def create(p, raw):
    with p.open('xb') as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())

# Original host adds the v4 path on import. Keep sys.path identical after loading.
def dependencies():
    pins = {
        'graph.adapter':(V4/'graph/adapter.py','048851401b23f06c7874f117c3c804c9981f9ef4ecb75c045017fbe4cdd7d29c'),
        'graph.frozen':(V4/'graph/frozen.py','dec9760e86ab0f818d3ce699eff4f544d08b313ca06bd9a9ee73319339c9e830'),
        'impact':(R1/'impact.py','dd3da730582972b84dc898fe8d4bae6e54c461eb2659512e5854a37d6f7042ee'),
        'host':(R1/'host.py','0a6635828bff503f2a793b9fa787c2e98e779c225a14db24325eb9c3bdedaff0'),
    }
    old = sys.path[:]
    try:
        sys.path[:0] = [str(R1),str(V4)]
        for name,(p,pin) in pins.items():
            checked(p,pin)
            if name in sys.modules:
                require(Path(sys.modules[name].__file__).resolve()==p,'conflicting module '+name)
        import impact,host
        return impact, host
    finally:
        sys.path[:] = old

impact,base = dependencies()
sha = impact.sha

def limits(text,lo,hi):
    lines = text.splitlines(keepends=True)
    hi = len(lines) if hi is None else hi
    require(type(lo) is int and type(hi) is int and 1<=lo<=hi<=len(lines),'invalid interval')
    return ''.join(lines[lo-1:hi]),hi

def references(text, docs, stage):
    """Use the tested parser, but reject ambiguous CSV headers and rows."""
    lines = text.splitlines()
    if lines and {'path','first','last'} <= set(lines[0].strip().split(',')):
        try:
            rows = csv.reader(io.StringIO(text), strict=True)
            head = next(rows)
            if len(set(head))!=len(head) or any(len(row)!=len(head) for row in rows):
                return [],['ambiguous reference table']
        except csv.Error:
            return [],['malformed reference table']
    refs,errors = impact.citations(text,docs)
    return [dict(r,position_sha=r['span'],stage=stage,verified='location-only') for r in refs],errors

class G54:
    """Host-facing API. Never give an untrusted writer the Python instance or archive."""
    def __init__(self,root):
        self.root = Path(root).absolute()
        self._active = self._closed = self._failed = False
        self._adapter = base.GraphAdapter(self.root)
        self._collector = base.Review(self._adapter)
        self._store = self.root/'g54-blobs'
        self._store.mkdir(mode=0o700)
        self._state = dict(version=VERSION,stage=0,releases={},entries={},log=[],events=[],
                           receipts={},calculation_log=[],counters={},changes={},reads=[],reverse={},dirty={},parents={})
        self._stats = Counter()
        self._pending_receipts = set()
        self._pointer_cache = None

    @property
    def stage(self):
        return self._state['stage']

    def _check(self,active=True):
        require(not (self._failed or self._closed),'closed or interrupted trajectory')
        if active:require(self._active,'no active stage')

    def _blob(self,text):
        h=sha(text)
        p=self._store/h
        if p.exists():
            checked(p,h)
        else:
            create(p,text.encode())
            self._stats['unique_body_bytes']+=len(text.encode())
        return h

    def _body(self,h):
        require(type(h) is str and len(h)==64 and all(x in '0123456789abcdef' for x in h),'invalid body id')
        return checked(self._store/h,h).decode()

    def _files(self):
        return {**self._collector.docs,**self._collector.work}

    def _release(self,n):
        require(type(n) is int and str(n) in self._state['releases'],'unknown stage')
        return self._state['releases'][str(n)]

    def task(self,stage=None):
        self._check(False)
        return self._body(self._release(self.stage if stage is None else stage)['task'])

    def _event(self,target,trigger,kind,prior,current,**details):
        row=dict(stage=self.stage,target=target,trigger=trigger,kind=kind,
                 target_head=sha(self._collector.work[target]),previous=prior,current=current,
                 status='unresolved',**details)
        row['sequence']=len(self._state['events'])
        self._state['events'].append(row)

    def _notify(self,old,updated):
        """No text matching over every old file at release. Revisit stored
        pointers only. Moving/deleting text is a question, never a rebind."""
        seeds=set()
        for name,entry in self._state['entries'].items():
            for r in entry['refs']+entry['links']:
                p=r['path']
                if p not in updated:continue
                prev=old[p]
                new=updated[p]
                i=r.get('first',r.get('line'))
                j=r.get('last',i)
                expected=r.get('doc',r.get('source_sha'))
                kind='citation' if 'doc' in r else 'work-candidate'
                if expected!=sha(prev):
                    coord=None
                elif new is not None and prev.splitlines(True)[i-1:j]==new.splitlines(True)[i-1:j]:
                    continue
                elif new is not None and i==j:
                    coord=impact.align(prev,new,i) or None
                else:
                    coord=None
                self._event(name,p,kind,sha(prev),sha(new) if new is not None else None,
                            original_pin=expected,first=i,last=j,new_line=coord,
                            requires_context=coord is None)
                seeds.add(name)
        # Retain transitive candidates; a candidate never triggers an automatic rewrite.
        todo=list(seeds)
        while todo:
            changed=todo.pop()
            for name,entry in self._state['entries'].items():
                if name in seeds:continue
                if any(x['path']==changed for x in entry['links']+entry['refs']):
                    self._event(name,changed,'transitive-candidate',sha(self._collector.work[changed]),None)
                    seeds.add(name)
                    todo.append(name)

    def publish(self,stage,files,task):
        self._check(False)
        require(not self._active and type(stage) is int and stage>self.stage,'release order')
        require(type(files) is dict and all(type(k) is str and type(v) is str for k,v in files.items()),'expected original files')
        old=self._collector.docs
        changed={p:files.get(p) for p in old if old[p]!=files.get(p)}
        diff=dict(added=sorted(files.keys()-old.keys()),modified=sorted(p for p in changed if p in files),
                  removed=sorted(old.keys()-files.keys()))
        try:
            result=self._adapter.publish(stage,files,task)
            self._pointer_cache=None
            self._active=True
            s=self._state
            s.update(stage=stage,changes=diff)
            heads={p:self._blob(v) for p,v in files.items()}
            s['releases'][str(stage)]=dict(task=self._blob(task),sources=heads,changes=diff)
            c=self._collector
            c.stage=stage
            c.history[stage]=heads
            c.readlog=[]
            c.docs=files.copy()
            self._notify(old,changed)
            for path in set(changed)|set(diff['added']):
                self._mark_changed(path)
            self._pending_receipts=set(s['receipts'])
            return result
        except BaseException:
            self._failed=True
            raise

    def _pointers(self):
        if self._pointer_cache is None:
            self._pointer_cache=self._collector.pointers()
        return self._pointer_cache

    def _record(self,p,text,stage,lo,hi,via):
        expected=self._release(stage)['sources'].get(p)
        if expected is None:
            if stage==self.stage:expected=sha(self._collector.work[p])
            else:expected=self._release(stage)['work'][p]
        self._collector.readlog.append(dict(path=p,head=expected,span=sha(text),
                                            stage=stage,lo=lo,hi=hi,via=via))

    def read(self,path,*,lo=1,hi=None,stage=None):
        self._check()
        n=self.stage if stage is None else stage
        release=self._release(n)
        c=self._collector
        if n!=self.stage:
            pin=release['sources'].get(path) or release['work'].get(path)
            require(pin is not None,'unknown historical path')
            body=self._body(pin)
            text,hi=limits(body,lo,hi)
            self._record(path,text,n,lo,hi,'historical')
            self._stats['historical_bytes']+=len(body.encode())
        else:
            body=self._files().get(path)
            require(body is not None,'unknown current path')
            expected,end=limits(body,lo,hi)
            if lo==1 and hi is None and len(body)<=8192:
                text=c.read(path)
            else:
                rev=self._pointers()[path]['rev']
                text=c.fetch(path,rev,lo,end,via='range')
                self._stats['open_pages']+=c.records[-1]['pages']
            require(text==expected,'body drift')
        self._stats['read_calls']+=1
        self._stats['returned_bytes']+=len(text.encode())
        return text

    def query(self,op,**kw):
        """Original public G5.3 route, with observation of complete open returns."""
        self._check()
        answer=self._adapter.query(op,**kw)
        if op=='open' and isinstance(answer,dict) and type(answer.get('text')) is str:
            p=answer.get('path') or kw.get('path')
            value=answer['text']
            body=self._files().get(p)
            if body and not kw.get('offset') and not answer.get('next_offset'):
                lo=kw.get('first',1)
                expected,end=limits(body,lo,kw.get('last'))
                if expected==value:self._collector.observe(p,value,lo=lo,hi=end,via='native-open')
        return answer

    def _mark_changed(self,path):
        # Direct work queue and transitive invalidation have different meanings.
        # A grandchild is unsafe before its parent is checked. It need not
        # recompute if that check returns the same value.
        s=self._state
        for target in s['reverse'].get(path,()):
            dirty=s['dirty'].setdefault(target,[])
            if path not in dirty:dirty.append(path)
        todo=[path];affected={path}
        while todo:
            p=todo.pop()
            for target in s['reverse'].get(p,()):
                if target not in affected:
                    todo.append(target)
                    affected.add(target)
        self._pending_receipts.update(affected & s['receipts'].keys())

    def _replace_inputs(self,out,reads):
        s=self._state
        current=sorted({x['path'] for x in reads})
        previous=s['parents'].get(out,[])
        for p in set(previous)-set(current):
            s['reverse'][p].remove(out)
            if not s['reverse'][p]:del s['reverse'][p]
        for p in set(current)-set(previous):
            s['reverse'].setdefault(p,[]).append(out)
            s['reverse'][p].sort()
        s['parents'][out]=current

    def dependents(self,path):
        """Immediate consumers, restricted to witnessed calculation inputs."""
        self._check(False)
        return list(self._state['reverse'].get(path,[]))

    def write(self,path,text):
        self._check()
        require(type(text) is str and text.strip(),'nonempty UTF-8 work required')
        c=self._collector
        old=c.work.get(path)
        docs=self._files()
        docs.pop(path,None)
        prior=self._state['entries'].get(path)
        if prior and old==text:
            # Repeating the same body never silently signs a newer version.
            refs,errors=deepcopy(prior['refs']),list(prior['errors'])
        else:
            refs,errors=references(text,docs,self.stage)
        seen=c.seen()
        current={p:t for p,t in c.work.items() if p!=path and (p,sha(t)) in seen}
        # Preserve past observations as hints, never as a current read.
        prior_links=prior['links'] if prior else []
        prior_paths={r['path'] for r in prior_links}
        current.update({p:v for p,v in c.work.items() if p!=path and p in prior_paths})
        # Only the locally verified work-to-work candidate route. No r1/r2
        # public-source filtering, arithmetic judgement, reordering or approval.
        links=[]
        if current:
            hints=impact.Index(current).bind(text,seen)
            for h in hints['links']:
                prev=next((r for r in prior_links if r['path']==h['path'] and r['line']==h['line']),None)
                if prev and not h['read']:
                    links.append(dict(prev,prior_only=True,read=False))
                elif h['read']:
                    links.append(dict(h,source_sha=sha(current[h['path']]),stage=self.stage,prior_only=False))
        # A range access can support only an actual quote inside that range.
        # Preserve original line coordinates; never treat it as a whole-file read.
        for obs in c.readlog:
            source=obs['path']
            if (obs['stage']!=self.stage or source not in c.work or source==path or
                    obs['via']=='automatic' or obs['head']==obs['span'] or
                    obs['head']!=sha(c.work[source])):continue
            fragment,_=limits(c.work[source],obs['lo'],obs['hi'])
            require(sha(fragment)==obs['span'],'read span changed')
            for line,body in enumerate(fragment.splitlines(),obs['lo']):
                if not body.strip() or body not in text:continue
                if any(k['path']==source and k['line']==line and k['source_sha']==obs['head']
                       and not k['prior_only'] for k in links):continue
                links.append(dict(path=source,line=line,clause=0,hash=sha(body),
                       why=['verbatim-range'],source_sha=obs['head'],stage=self.stage,
                       read=False,read_span=True,prior_only=False,certainty='review-only'))
        if prior and old==text:
            for r in prior_links:
                if not any((k['path'],k['source_sha'],k['line'],k['clause'])==
                           (r['path'],r['source_sha'],r['line'],r['clause']) for k in links):
                    links.append(dict(r,prior_only=True,read=False))
        record=dict(stage=self.stage,head=sha(text),path=path,task=sha(self.task()),
                    refs=refs,errors=errors,links=links,read_start=len(self._state['reads']),
                    read_count=len(c.readlog),can_authorize=False)
        try:
            if prior and (prior['errors'] or self._pointers()[path]['state']=='changed'):
                self._event(path,path,'rewritten-with-open-review',sha(old),sha(text))
            response=self._adapter.write(path,text)
            self._pointer_cache=None
            if old is not None and old!=text:self._notify(c.work,{path:text})
            self._blob(text)
            c.work[path]=text
            self._state['entries'][path]=record
            self._state['log'].append(record)
            if old!=text:self._mark_changed(path)
            return response
        except BaseException:
            self._failed=True
            raise

    def inspect(self,path,*,stage=None):
        self._check(False)
        n=self.stage if stage is None else stage
        release=self._release(n)
        current=(n==self.stage and self._active)
        entry=self._state['entries'].get(path) if current else (
              self._state['log'][release['entry_ids'][path]] if path in release['entry_ids'] else None)
        require(entry is not None,'unknown draft')
        record=deepcopy(entry)
        start=record.pop('read_start')
        count=record.pop('read_count')
        seen=self._state['reads']+self._collector.readlog
        record['reads']=deepcopy(seen[start:start+count])
        receipt=self._state['receipts'].get(path) if current else release['receipts'].get(path)
        record['receipt']=deepcopy(receipt)
        pending=self._pending_receipts if current else set(release['pending'])
        if receipt:
            record['receipt']['argument']=json.loads(receipt['argument_json'])
            record['receipt']['current_check']=path not in pending and receipt['checked_stage']==n
        return record

    def review(self):
        self._check()
        items=self._pointers()
        native={p for p,v in items.items() if v['kind']=='draft' and v['state']=='changed'}
        events=self._state['events']
        candidates={ev['target'] for ev in events}
        invalid={p for p,r in self._state['entries'].items() if r['errors']}
        pending=self._pending_receipts.copy()
        all_flags=native|candidates|invalid|pending
        checked={p for p,r in self._state['receipts'].items()
                 if r['checked_stage']==self.stage and p not in pending}
        return dict(checked_with_alert=sorted(checked & all_flags),native=sorted(native),candidates=sorted(candidates),
                    invalid=sorted(invalid),pending_calculations=sorted(pending),
                    changes=deepcopy(self._state['changes']),events=deepcopy(events),
                    union=sorted(all_flags),unresolved=sorted(all_flags),authorizations=0)

    def read_ref(self,ref,*,context=False):
        """Resolve exactly the archived source of a citation. It may be stale."""
        self._check()
        require(type(ref) is dict and any(ref in row['refs'] for row in self._state['log']),
                'unknown reference')
        body=self._body(ref['doc'])
        selected,_=limits(body,ref['first'],ref['last'])
        require(sha(selected)==ref['position_sha'],'anchor mismatch')
        path=ref['path']
        active=path in self._files() and sha(self._files()[path])==ref['doc']
        self._stats['citation_bytes']+=len(body.encode())
        self._collector.readlog.append(dict(path=path,head=ref['doc'],span=sha(body if context else selected),
            stage=ref['stage'],lo=1 if context else ref['first'],hi=len(body.splitlines()) if context else ref['last'],
            via='reference',returned_at=self.stage))
        return dict(path=path,head=ref['doc'],text=body if context else selected,
                    stage=ref['stage'],active=active,can_authorize=False)

    def recheck(self,event,*,context=False):
        '''Read a pinned change. No guessed line after deletion or shift.
        Issued events are never altered and this call cannot approve a change.
        '''
        self._check()
        events=self._state['events']
        require(type(event) is dict and type(event.get('sequence')) is int and
                0<=event['sequence']<len(events) and encode(event)==encode(events[event['sequence']]),
                'unknown or altered review event')
        row=events[event['sequence']]
        source=row['trigger']
        old_pin=row.get('original_pin',row['previous'])
        new_pin=row['current']
        before=self._body(old_pin)
        after=self._body(new_pin) if new_pin else None
        lo=row.get('first')
        hi=row.get('last')
        live=self._files().get(source)
        current_matches=(live is not None and sha(live)==new_pin)
        narrow=(not context and lo is not None and lo==hi==row.get('new_line')
                and old_pin==row['previous'] and current_matches)
        if narrow:
            a,b=before.splitlines(),after.splitlines()
            narrow=(len(a)==len(b) and lo<=len(a) and a.count(a[lo-1])==b.count(b[lo-1])==1)
        def take(text,pin,active):
            if text is None:return None
            first=lo if narrow else 1
            last=hi if narrow else len(text.splitlines())
            exact,_=limits(text,first,last)
            if active:
                found=self.read(source,lo=first,hi=last)
                require(exact==found,'changed during read')
            else:
                found=exact
                self._stats['recheck_history_bytes']+=len(text.encode())
            return dict(path=source,head=pin,text=found,first=first,last=last,
                        active=active,position_sha=sha(found))
        result=dict(event=row['sequence'],previous=take(before,old_pin,False),
                    current=take(after,new_pin,current_matches),expanded=not narrow,
                    source_live=current_matches,target_live=sha(self._collector.work[row['target']])==row['target_head'],
                    unresolved=True,can_authorize=False)
        self._state.setdefault('rechecks',[]).append(dict(stage=self.stage,event=row['sequence'],
                                                            result_sha=digest(encode(result))))
        return result

    def stats(self):
        self._check(False)
        return dict(self._stats)

    def close(self):
        if not self._closed:
            self._closed=True
            self._adapter.close()

    def end_stage(self,answer=''):
        self._check()
        try:
            checkpoint=self._adapter.end_stage(answer)
            s=self._state
            c=self._collector
            s['reads'].extend(c.readlog)
            c.readlog=[]
            release=self._release(self.stage)
            # Archive evidence once. An unchanged work item may still have a
            # new computation receipt when an input switches to the same value.
            release.update(work={p:sha(v) for p,v in c.work.items()},
                           entry_ids={row['path']:i for i,row in enumerate(s['log'])},
                           receipts=deepcopy(s['receipts']),pending=sorted(self._pending_receipts))
            s['counters']=dict(self._stats)
            s['checkpoint']=checkpoint
            raw=encode(s)
            create(self.root/f'g54-{self.stage}.json',raw)
            self._active=False
            return dict(version=VERSION,stage=self.stage,pin=digest(raw),native=checkpoint['audit_sha256'])
        except BaseException:
            self._failed=True
            raise

    @classmethod
    def resume(cls,root,seal):
        o=cls.__new__(cls)
        o.root=Path(root).absolute()
        require(o.root.resolve()==o.root and type(seal) is dict and seal.get('version')==VERSION
                and type(seal.get('stage')) is int,'unknown checkpoint')
        n=seal['stage']
        s=json.loads(checked(o.root/f'g54-{n}.json',seal['pin']))
        require(s['stage']==n and s['version']==VERSION and seal['native']==s['checkpoint']['audit_sha256']
                and s['checkpoint']['stage']==n,'foreign graph checkpoint')
        o._store=o.root/'g54-blobs'
        require(o._store.resolve()==o._store and o._store.is_dir(),'foreign store')
        o._active=o._closed=o._failed=False
        o._state=s
        release=o._release(n)
        docs={p:o._body(h) for p,h in release['sources'].items()}
        work={p:o._body(h) for p,h in release['work'].items()}
        o.task()
        # Verify the reverse map against the very receipts that created it.
        # This recovery audit is separate from incremental dispatch.
        reverse=defaultdict(set)
        require(s['parents'].keys()==s['receipts'].keys(),'missing parent map')
        for name,rec in s['receipts'].items():
            paths=sorted({r['path'] for r in rec['reads']})
            require(s['parents'][name]==paths,'consumption map drift')
            for p in paths:reverse[p].add(name)
        require(s['reverse']=={p:sorted(v) for p,v in reverse.items()},'reverse index drift')
        o._stats=Counter(s['counters'])
        o._pending_receipts=set(release['pending'])
        o._pointer_cache=None
        o._adapter=base.GraphAdapter.resume(o.root,s['checkpoint'])
        o._collector=base.Review(o._adapter)
        c=o._collector
        c.stage=n
        c.docs=docs
        c.work=work
        c.history={int(k):v['sources'] for k,v in s['releases'].items()}
        return o

    def run(self,jobs):
        """Ordered pure functions: {output: (fn(read, arg) -> str, JSON argument)}.
        Only a single writer. Any failure makes this instance unsealable."""
        self._check()
        require(type(jobs) is dict and jobs,'ordered jobs required')
        try:
            return self._run(jobs)
        except BaseException:
            self._failed=True
            raise

    def _run(self,jobs):
        s=self._state
        receipts=s['receipts']
        executed=[]; changed=[]; checks=[]; candidates=[]; visited_fields=0
        positions={path:i for i,path in enumerate(jobs)}
        checked_text={}
        for i,(out,pair) in enumerate(jobs.items()):
            require(isinstance(pair,(list,tuple)) and len(pair)==2 and
                    out not in self._collector.docs,'expected distinct output and (fn,arg)')
            fn,arg=pair
            signature,stable=operation(fn,arg)
            before=receipts.get(out)
            prior=self._collector.work.get(out)
            recalc=(not stable or before is None or before['operation_hash']!=signature
                    or prior is None or before['digest']!=sha(prior))
            def allowed(path):
                if path in positions:require(positions[path]<i,'cyclic or forward read')
                elif path in receipts:require(path not in self._pending_receipts,'unchecked predecessor')
            def current(path):
                if path in self._collector.docs:return self._collector.docs[path]
                require(path in self._collector.work,'missing input')
                return self._collector.work[path]
            dirty=s['dirty'].get(out,())
            if dirty:
                candidates.append(out)
                self._stats['reverse_candidates']+=1
            # A changed job order, an omitted unchecked producer or a
            # forward read must never turn an old output into a valid input.
            if before and not recalc:
                for p in s['parents'][out]:
                    if p in positions and positions[p]>=i:
                        recalc=True
                        break
                    if p in receipts and p in self._pending_receipts:
                        recalc=True
                        break
            validated=before['validated'] if before else []
            if not recalc and dirty:
                validated=[]
                # Recheck changed parents by stable id and field. A removed old
                # branch can be avoided only by actually executing the new rule.
                for row in before['validated']:
                    visited_fields+=1
                    self._stats['visited_fields']+=1
                    p=row['path']
                    if p not in self._files() or (p in positions and positions[p]>=i):
                        recalc=True
                        break
                    allowed(p)
                    h=sha(current(p))
                    if row['version']==h:
                        validated.append(row)
                        continue
                    if (p,h) not in checked_text:checked_text[p,h]=self.read(p)
                    try:
                        line,v=cell(checked_text[p,h],row['identifier'],row['field'])
                    except ValueError:
                        recalc=True
                        break
                    validated.append(dict(row,line=line,version=h,value=v))
                    self._stats['field_checks']+=1
                    checks.append(dict(target=out,path=p,identifier=row['identifier'],field=row['field'],
                                previous=row['version'],current=h,changed=v!=row['value']))
                    if v!=row['value']:
                        recalc=True
                        break
            if recalc:
                reads=[]
                def get(path,identifier,field):
                    allowed(path)
                    text=self.read(path)
                    line,value=cell(text,identifier,field)
                    reads.append(dict(path=path,version=sha(text),identifier=identifier,field=field,
                                      line=line,value=value))
                    return value
                text=fn(get,deepcopy(arg))
                require(type(text) is str and text.strip() and reads,'no recorded computation')
                executed.append(out)
                if prior!=text:
                    self.write(out,text)
                    changed.append(out)
                receipt=dict(stage=self.stage,checked_stage=self.stage,operation_hash=signature,
                    operation=fn.__qualname__,argument_json=ordered_json(arg),output=out,
                    digest=sha(text),reads=reads,validated=deepcopy(reads),written=prior!=text,
                    evidence='observed-computation',can_authorize=False)
                s['calculation_log'].append(deepcopy(receipt))
                self._replace_inputs(out,reads)
                receipts[out]=receipt
                self._stats['computed']+=1
            else:
                receipts[out]=dict(before,validated=validated,checked_stage=self.stage)
                self._stats['reused']+=1
            s['dirty'].pop(out,None)
            self._pending_receipts.discard(out)
        return dict(executed=executed,changed=changed,checks=checks,
                    candidates=candidates,visited_fields=visited_fields)

def cell(text,identifier,field):
    """CSV cell lookup by unique string id. No use of position as identity."""
    require(type(identifier) is str and identifier and type(field) is str and field,'CSV identifiers required')
    try:
        rows=csv.DictReader(io.StringIO(text,newline=''),strict=True)
        names=rows.fieldnames
        require(names and len(set(names))==len(names) and 'id' in names and field in names,'CSV schema')
        found=[]
        for row in rows:
            require(None not in row and None not in row.values() and row['id'],'malformed CSV')
            if row['id']==identifier:found.append((rows.line_num,row[field]))
        require(len(found)==1,'missing or ambiguous id')
        return found[0]
    except csv.Error as err:
        raise ValueError('malformed CSV') from err

def operation(fn,arg):
    """Fingerprint a trusted, deterministic Python function. Unpinned ambient
    inputs force a new evaluation. The framework never executes archived code."""
    import inspect,marshal
    require(inspect.isfunction(fn),'registered Python functions only')
    require(type(arg) in (dict,list,str,int,float,bool,type(None)) and json.loads(encode(arg))==arg,
            'JSON argument required')
    code=fn.__code__
    stable=not (code.co_freevars or any(name in fn.__globals__ for name in code.co_names))
    try:
        values=[fn.__defaults__,fn.__kwdefaults__]
        defaults=sha(ordered_json(values)+'\\n'+repr(values))
    except (TypeError,ValueError):
        defaults=None;stable=False
    return digest(encode([fn.__module__,fn.__qualname__,digest(marshal.dumps(code)),defaults,ordered_json(arg)])),stable
