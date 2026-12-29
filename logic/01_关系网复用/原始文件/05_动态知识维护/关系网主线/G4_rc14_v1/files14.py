"""A versioned index within Network14. A file reference is not a truth judgment."""
from local14 import require,fmt,fp,tokens
from copy import deepcopy,copy
from collections import defaultdict
import re
RANGE=re.compile(r'(?<![\w.])([A-Za-z][A-Za-z0-9_.-]*|[0-9]{5,})[:：]([1-9]\d*)(?:[-–—]([1-9]\d*))?(?![\d.])')
def valid(s):return type(s) is str and bool(s.strip())
class Files14:
    def _reset_files(self):
        self._heads={};self._log14=[];self._bytes14={}
        self._users=defaultdict(set);self._current14=set();self._bound14=defaultdict(set)
        self._captured={};self._held14={};self._review14=[]
    def _file_checkpoint(self):
        return deepcopy(dict(entries=self._log14,objects=self._bytes14,captured=self._captured,
                             pending=self._held14,review=self._review14))
    def _restore_files(self,records):
        self._reset_files()
        for h,body in records['objects'].items():require(fp(body)==h,'file digest drift')
        self._bytes14=deepcopy(records['objects'])
        saved={}
        for event in deepcopy(records['entries']):
            require(event['body'] in self._bytes14 and event['seq']==len(self._log14)+1 and
                fp({k:v for k,v in event.items() if k!='version'})==event['version'],'file record drift')
            if event.get('carried'):
                prev=saved[event['carried']]
                require(all(prev[k]==event[k] for k in ('body','role','refs','groups','lines','claims')),
                        'incorrect relocation')
            else:require(all(self._heads[s]['version']==v for s,v in event['refs'].items()),'version fork')
            saved[event['version']]=event
            self._install(event,False)
        self._captured=deepcopy(records['captured']);self._held14=deepcopy(records['pending'])
        self._review14=deepcopy(records['review'])
        require(all(p in self._heads for p in self._held14),'missing work')
        require(self.g.file_holds()==self._held14,'different journals')
    def _install(self,entry,notify):
        path=entry['path'];old=self._heads.get(path)
        if old:
            for s in old['refs']:self._users[s].discard(path)
        self._heads[path]=entry;self._log14.append(entry)
        for s in entry['refs']:self._users[s].add(path)
        for k in entry['claims']:self._bound14[path].add(k)
        # Only descendants with a changed proof need reconsideration. Each
        # permitted group must be a complete set from one saved generation.
        queue=[path];issues=set()
        while queue:
            p=queue.pop();before=p in self._current14
            event=self._heads[p]
            ok=self._valid14(event,self._current14)
            if ok:self._current14.add(p)
            else:self._current14.discard(p)
            if p==path or before!=ok:
                queue.extend(sorted(self._users.get(p,())))
                if self._bound14.get(p) and (p==path or not ok):issues.add(p)
        if notify:
            for p in sorted(issues):
                keys=sorted(self._bound14[p])
                self._held14[p]=keys
                self.g.file_event(p,keys,entry['version'],True)
    def _valid14(self,e,live):
        return e['role']!='deleted' and (e['role']=='source' or any(all(
            p in live and self._heads[p]['version']==e['refs'][p] for p in branch) for branch in e['groups']))
    def file(self,path,text,role='source',*,seen=(),groups=(),claims=(),_lines=None):
        require(valid(path) and type(text) is str and role in ('source','result','check','draft','deleted'),'artifact')
        require((role in ('source','deleted'))== (not groups) and (role=='deleted' or valid(text)),'proof required')
        require(all(type(g) in (list,tuple) and g and len(set(g))==len(g) for g in groups),'empty or repeated premise')
        refs=sorted({p for g in groups for p in g})
        require(all(p in self._current14 and p!=path for p in refs),'unknown or stale input')
        require(all(valid(p) for p in seen) and all(k in self.g.table for k in claims),'bad location')
        require(all(path not in self._ancestors(p) for p in refs),'circular file reference')
        if _lines:
            require(set(_lines)<=set(refs),'orphan source')
            for src,spans in _lines.items():
                raw=self._body14(src).splitlines()
                require(spans and all(type(lo) is int and type(hi) is int and
                     1<=lo<=hi<=len(raw) and any(r.strip() for r in raw[lo-1:hi]) for lo,hi in spans),'bad reference')
        old=self._heads.get(path)
        require(not old or old['role']==role or 'deleted' in (role,old['role']),'role changed')
        base=dict(path=path,role=role,body=fp(text),seen=sorted(set(seen)),groups=[list(g) for g in groups],
             claims=sorted(set(claims)|self._bound14.get(path,set())),lines=deepcopy(_lines or {}),
             refs={s:self._heads[s]['version'] for s in refs})
        if old and all(old[k]==v for k,v in base.items()):return old['version']
        base.update(seq=len(self._log14)+1,previous=old['version'] if old else None)
        entry=dict(base,version=fp(base))
        self._bytes14[base['body']]=text
        self._install(entry,True)
        return entry['version']
    def _ancestors(self,path):
        visited=set();todo=[path]
        while todo:
            k=todo.pop()
            if k in visited:continue
            visited.add(k);todo.extend(self._heads[k]['refs'])
        return visited
    def intervene(self,path,removed):
        require(path in self._heads and set(removed)<=self._heads.keys(),'unknown file')
        denied=set(removed);live=set()
        for e in sorted([self._heads[p] for p in self._ancestors(path)],key=lambda e:e['seq']):
            if e['path'] not in denied and self._valid14(e,live):live.add(e['path'])
        return path in live
    def state_of(self,path):
        e=self._heads[path]
        return dict(current=path in self._current14,inputs=sorted(e['refs']),seen=e['seen'][:],
                    anchors=deepcopy(e['lines']),role=e['role'],version=e['version'],can_authorize=False)
    def _body14(self,path):
        body=self._bytes14[self._heads[path]['body']]
        require(fp(body)==self._heads[path]['body'],'artifact drift')
        return body
    def capture(self,path,text,*,seen=()):
        # Automatic extraction for explicit id:line-range references only.
        require(valid(path) and valid(text) and all(valid(p) for p in seen),'capture')
        rows={}
        for j,line in enumerate(text.splitlines(),1):
            ranges=defaultdict(list)
            for s,a,b in RANGE.findall(line):
                require(s in self._current14 and self._heads[s]['role']=='source','unregistered citation '+s)
                raw=self._body14(s).splitlines();a,b=int(a),int(b or a)
                require(1<=a<=b<=len(raw) and any(x.strip() for x in raw[a-1:b]),'bad span')
                ranges[s].append([a,b])
            if ranges:rows[j]=(line,dict(ranges))
        subs={j:path+'#'+str(j) for j in rows}
        stale=set(self._captured.get(path,()))-set(subs.values())
        require(all(p not in self._heads or self._heads[p]['role'] in ('result','deleted') for p in subs.values()),'collision')
        # Transfer unique exact matches without retargeting stale evidence.
        from collections import Counter
        oldrows=defaultdict(list)
        for p in self._captured.get(path,()):
            e=self._heads[p]
            if e['role']=='result':oldrows[e['body']].append(e)
        count=Counter(fp(t) for t,_ in rows.values())
        moves={}
        for j,(line,ranges) in rows.items():
            key=fp(line);prev=oldrows[key]
            if not prev:continue
            if len(prev)!=1 or count[key]!=1:
                require(any(e['path']==subs[j] for e in prev) and len(prev)==count[key] and
                        len({fp([e['refs'],e['lines'],e['claims']]) for e in prev})==1,'ambiguous relocation')
            elif prev[0]['path']!=subs[j]:
                require(not self._bound14.get(subs[j]) and not prev[0]['claims'],'rebind claimed location explicitly')
                moves[j]=prev[0]
        for p in sorted(stale):self.file(p,'','deleted')
        for j,(line,ranges) in rows.items():
            old=self._heads.get(subs[j])
            if j in moves:
                prior=moves[j]
                e={k:deepcopy(v) for k,v in prior.items() if k!='version'}
                e.update(path=subs[j],previous=old['version'] if old else None,seq=len(self._log14)+1,
                         carried=prior['version'])
                self._install(dict(e,version=fp(e)),True)
                continue
            if old and old['role']=='result' and old['body']==fp(line):continue
            self.file(subs[j],line,'result',seen=seen,groups=[sorted(ranges)],_lines=ranges)
        self._captured[path]=sorted(subs.values())
        return {j:sorted(r) for j,(_,r) in rows.items()}
    def file_review(self,path,limit=4096):
        require(path in self._held14 and path in self._current14 and type(limit) is int and limit>=0,'unavailable')
        # Every substitutable proof must be shown, including nested branches.
        items=[];queue=[path];used=set()
        while queue:
            a=queue.pop()
            if a in used:continue
            used.add(a);e=self._heads[a]
            branches=[b for b in e['groups'] if all(p in self._current14 and
                self._heads[p]['version']==e['refs'][p] for p in b)]
            group=sorted({p for b in branches for p in b})
            require(branches or e['role']=='source','stale proof')
            cited={}
            for p in group:
                if p in e['lines']:
                    lines=self._body14(p).splitlines()
                    cited[p]=[[j,lines[j-1]] for lo,hi in e['lines'][p] for j in range(lo,hi+1)]
                else:queue.append(p)
            items.append([a,e['role'],e['version'],self._body14(a),branches,cited])
        subjects={k:self.g.table[k] for k in self._held14[path]}
        body=fmt(['逐组核查所列每一组是否独立支持绑定的当前事实及用途，任一组未核实则不得确认。',subjects,items])
        cost=tokens(body)
        return dict(path=path,over=cost>limit,needed=cost,text=body if cost<=limit else '',
             ticket=fp([self.g._clock(),body]) if cost<=limit else None,can_authorize=False)
    def confirm_file(self,q,*,reviewer,reason):
        path=q['path']
        require(valid(reviewer) and valid(reason) and not q['over'] and
            fmt(q)==fmt(self.file_review(path,q['needed'])),'file verification drift')
        keys=self._held14.pop(path)
        self._review14.append(dict(path=path,reviewer=reviewer,reason=reason,ticket=q['ticket']))
        self.g.file_event(path,keys,q['ticket'],False,reviewer,reason)
        return self.g.affected(keys=keys)
    def source_changes(self,paths):
        todo=list(paths);hit=set()
        require(all(p in self._heads for p in todo),'unknown source')
        while todo:
            p=todo.pop()
            if p in hit:continue
            hit.add(p);todo.extend(self._users[p])
        return sorted(hit)
class FileGateMixin:
    def file_holds(self):
        events=self.book['events']
        if getattr(self,'_cursor14',None) is not events:
            self._cursor14=events;self._start14=0;self._pending14={}
        for ev in events[self._start14:]:
            if ev['kind']=='artifact':
                if ev['pending']:self._pending14[ev['path']]=ev['keys']
                else:self._pending14.pop(ev['path'],None)
        self._start14=len(events)
        return deepcopy(self._pending14)
    def file_event(self,path,keys,stamp,pending,actor='',reason=''):
        for k in keys:self._expire(k)
        self._event('artifact',path=path,keys=keys,stamp=stamp,pending=pending,actor=actor,reason=reason)
    def _blocked_file(self,k):
        return any(k in v for v in self.file_holds().values())
    def inspect_fact(self,key,purpose):
        # claims bind a required file to the fact as well as its uses.
        blocked={k for keys in self.file_holds().values() for k in keys}
        if not blocked:return super().inspect_fact(key,purpose)
        view=copy(self);view.holds=dict(self.holds)
        for k in blocked:view.holds.setdefault(k,{})
        return super(FileGateMixin,view).inspect_fact(key,purpose)
    def _eligible(self,k,p):
        if self._blocked_file(k):return None
        return super()._eligible(k,p)
    def request_use(self,key,purpose,**kw):
        require(not self._blocked_file(key),'file recheck needed')
        return super().request_use(key,purpose,**kw)
    def plan_checks(self,purpose,changed,*,requested=()):
        plan=super().plan_checks(purpose,changed,requested=requested)
        blocked={k for k in plan['check'] if self._blocked_file(k)}
        return dict(plan,check=[k for k in plan['check'] if k not in blocked],
                    waiting=sorted(set(plan['waiting'])|blocked))
