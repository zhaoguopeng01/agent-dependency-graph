"""Integrated intake, targeted history lookup, and checked local files."""
from local14 import *
from files14 import valid
from action14 import targets,validate,picked
from copy import deepcopy
import re
CORRECTION=re.compile(r'撤回|撤出|更正|取消|失效|废止|作废|修订|withdraw|retract|supersed|correct(?:ion|ed)|artifact in|invalidat',re.I)
def atoms(s):return {a.lower() for a in re.findall(r'(?<![a-zA-Z0-9])[a-zA-Z][a-zA-Z0-9_-]{2,}(?![a-zA-Z0-9])',s)}
class Work14:
    def intake(self,epoch,docs,rows,rules,*,limit=4096):
        """Always rank before mutation. Screening and all signoffs stay separate."""
        docs=list(docs)
        new=[d for d in docs if d['id'] not in self.g.bank.docs and d['id'] not in self.g.bank.alias]
        groups=self.preview_groups(new,limit=limit)
        delta=self.g.advance(epoch,docs,rows,rules)
        return dict(groups=groups,coverage=self.g.source_index(limit),changes=delta,can_authorize=False)
    def next_checks(self,purpose,changed=(),*,requested=(),sources=(),limit=4096):
        h=self.plan_history(purpose,changed,requested=requested,sources=sources)
        scope=[];extra=[]
        if not self.g.book['pending']:
            pending=self.g.unsettled()
            for s in sorted({i for by in pending.values() for i in by}):
                keys=sorted(k for k in pending if s in pending[k])
                q=self.g.scope_bundle(s,keys,limit=limit)
                scope.append(dict(original=s,keys=keys,over=q['over'],needed=q['needed']))
            for p in sorted(self._held14):
                if p in self._current14:
                    q=self.file_review(p,limit)
                    extra.append(dict(path=p,state='review',needed=q['needed'],over=q['over']))
                else:extra.append(dict(path=p,state='stale'))
        return dict(history=h,scopes=scope,files=extra,uses=self.g.plan_checks(purpose,changed,
               requested=h['visited']),can_authorize=False)
    def action_read(self,name,purpose,brief,*,mode='action',limit=16384):
        require(valid(purpose) and type(limit) is int and limit>=0,'bad request')
        draft,delta,_=self._current(name)
        msg,schema=targets(draft['parts'],brief,mode)
        size=tokens(msg);over=size>limit
        ticket=fp([name,purpose,self.g._clock(),draft['stamp'],self.outstanding[name]['seal12'],msg,schema])
        return dict(name=name,purpose=purpose,mode=mode,text=msg if not over else '',schema=schema if not over else {},
               over=over,needed=size,can_authorize=False,ticket=None if over else ticket)
    def action_plan(self,q,brief,output,*,retained=()):
        """Route to the same historical-review queue. No model writes to the graph."""
        name,p=q['name'],q['purpose']
        require(not q['over'] and fmt(q)==fmt(self.action_read(name,p,brief,mode=q['mode'],limit=q['needed'])),'stale plan')
        validate(q['schema'],output)
        d=self.drafts[name];parts=d['parts'];rows=[];keys=set()
        keep=picked(output)
        for i in retained:
            require(type(i) is int and 1<=i<=len(parts),'invalid prior position')
            if i not in keep:keep.append(i)
        for i in keep:
            target=parts[i-1][0];r=output['p'+str(i)]
            binding=d['bindings'].get(target)
            if binding:keys.add(binding)
            rows.append(dict(position=i,target=target,key=binding,source=r['ref'],reason=r['reason'],
              parents=[parts[j-1][0] for j in r['parents']],retained=i in retained,can_authorize=False))
        return dict(locations=rows,plan=self.plan_history(p,changed=keys),
           ticket=fp([q['ticket'],rows]),can_authorize=False)
    def record_result(self,path,text,*,inputs,seen=(),claims=()):
        # Stage the document and all explicit anchors atomically, including
        # retained supplementary links. Capture only after successful generation.
        require(valid(text) and inputs and '#' not in path,'no output or no manifest')
        staged=type(self).restore(self.checkpoint())
        def register(n):
            refs=n.capture(path,text,seen=seen)
            anchors=[path+'#'+str(j) for j in refs]
            groups=[list(dict.fromkeys(list(g)+anchors)) for g in inputs]
            n.file(path,text,'result',groups=groups,seen=seen,claims=claims)
            return refs
        found=register(staged)
        require(register(self)==found,'capture drift')
        return dict(explicit=found,unresolved=self.cross_references(),can_authorize=False)
    def cross_references(self):
        # An unquoted qualification may appear in an independently cited sibling.
        # Same cited source + shared object + qualification in both passages.
        # Retrieve qualifying lines only. This is a hint, never an assertion.
        hits=[]
        for a,r in sorted(self._heads.items()):
            if not r['lines'] or a not in self._current14:continue
            text=self._body14(a)
            if not CORRECTION.search(text):continue
            found=set()
            for raw in r['lines']:
                for b in sorted(self._users[raw]):
                    if b==a or b not in self._current14:continue
                    peer=self._heads[b]
                    if not peer['lines']:continue
                    other=self._body14(b)
                    shared=atoms(text)&atoms(other)
                    if not shared or not CORRECTION.search(other):continue
                    for s,spans in peer['lines'].items():
                        if s in r['lines']:continue
                        lines=self._body14(s).splitlines()
                        for lo,hi in spans:
                            for j in range(lo,hi+1):
                                item=lines[j-1]
                                if not (CORRECTION.search(item) and any(w in item.lower() for w in shared)):continue
                                if (s,j) in found:continue
                                found.add((s,j))
                                stamp=fp([r['version'],peer['version'],s,j,item])
                                hits.append(dict(target=a,via=b,source=s,line=j,excerpt=item,
                                         ticket=stamp,can_authorize=False))
        return hits
    def confirm_reference(self,hint,*,reviewer,reason):
        require(valid(reviewer) and valid(reason) and any(fmt(hint)==fmt(h) for h in self.cross_references()),
                'missing or stale evidence')
        p=hint['target'];e=self._heads[p]
        require(len(e['groups'])==1 and set(e['groups'][0])==set(e['lines']),'ambiguous use')
        line=hint['line'];pins=deepcopy(e['lines']);pins[hint['source']]=[[line,line]]
        version=self.file(p,self._body14(p),'result',groups=[sorted(pins)],seen=e['seen'],_lines=pins)
        self._review14.append(dict(path=p,reviewer=reviewer,reason=reason,version=version,proof=deepcopy(hint)))
        return self.state_of(p)
    def record_edit(self,path,edit,*,base=None,seen=(),claims=()):
        """Capture the *actual* set/append/replace/clear semantics and all explicit references."""
        require(edit.get('mode') in ('set','append','replace','clear') and isinstance(edit.get('text'),str)
                and edit['file']==path.split('/')[-1],'unsupported edit')
        full=edit['text'];parents=[]
        if edit['mode'] in ('append','replace'):
            require(base in self._current14 and base!=path,'need immutable prior revision')
            old=self._body14(base)
            if edit['mode']=='replace':
                src=edit['before']
                require(valid(src) and old.count(src)==1,'ambiguous edit')
                full=old.replace(src,full)
            else:full=old+full
            parents.append(base)
        if edit['mode']=='clear':
            require(path in self._heads and self._heads[path]['role']=='result','not a result')
            for p in self._captured.pop(path,[]):self.file(p,'','deleted')
            self.file(path,'','deleted')
            return dict(explicit={},unresolved=[],can_authorize=False)
        source='edit/'+fp(edit)
        # A failed registration keeps the input receipt, never a partial product.
        self.file(source,fmt(edit))
        return self.record_result(path,full,inputs=[[source]+parents],seen=seen,claims=claims)
    def reconcile_action(self,q,brief,output,legacy):
        # Only the local old adapter gets historical metadata. Never transmit that
        # object to the model. Compare the actual input view with the request.
        source=legacy['input']
        require(fmt(brief)==fmt(dict(instructions=source['共同委托'],now=source['当前时点'],
                task=source['当前任务'],new=source['本期新增'],sources=[
                    dict(id=v['id'],text=v['text']) for v in source['截至当前的原件']])),'different event')
        draft,_,_=self._current(q['name'])
        old=self.text.event_review(q['name'],draft['version'],legacy)
        retained={v['dst'] for v in old['alerts']}
        rows=[i for i,(k,t,_) in enumerate(draft['parts'],1) if k in retained]
        return self.action_plan(q,brief,output,retained=rows)
    def line_review(self,path,limit=8192):
        """Show complete deltas. A matching span alone never clears a change."""
        e=self._heads[path]
        require(path not in self._current14 and len(e['groups'])==1 and set(e['refs'])==set(e['lines']),
                'not a direct line dependency')
        require(type(limit) is int and limit>=0,'limit')
        view=[];index={r['version']:r for r in self._log14}
        for p,old in sorted(e['refs'].items()):
            require(p in self._current14,'missing input')
            if old==self._heads[p]['version']:continue
            before=self._bytes14[index[old]['body']];after=self._body14(p)
            require(fp(before)==index[old]['body'],'damaged original')
            for lo,hi in e['lines'][p]:
                require(before.splitlines()[lo-1:hi]==after.splitlines()[lo-1:hi],'changed evidence')
            view.append([p,old,self._heads[p]['version'],before,after])
        require(view,'nothing to compare')
        body=fmt([self._body14(path),e['lines'],view]);n=tokens(body)
        return dict(path=path,text=body if n<=limit else '',needed=n,over=n>limit,can_authorize=False,
                    ticket=fp([e['version'],self.g._clock(),body]) if n<=limit else None)
    def confirm_lines(self,q,*,reviewer,reason):
        path=q['path'];e=self._heads[path]
        require(valid(reviewer) and valid(reason) and not q['over'] and
            fmt(q)==fmt(self.line_review(path,q['needed'])),'invalid comparison')
        ver=self.file(path,self._body14(path),e['role'],seen=e['seen'],groups=e['groups'],
              claims=e['claims'],_lines=e['lines'])
        self._review14.append(dict(path=path,reviewer=reviewer,reason=reason,version=ver,ticket=q['ticket']))
        return self.state_of(path)
    def demand_read(self,q,brief,output,position,*,retained=(),limit=4096):
        """Route a proposed target to the inherited evidence reader, with no automatic recording."""
        request=self.action_plan(q,brief,output,retained=retained)
        rows=[r for r in request['locations'] if position==r['position']]
        require(type(position) is int and len(rows)==1,'not in the review queue')
        r=rows[0];name=q['name']
        read=self.history_read(name,r['target'],q['purpose'],limit=limit)
        if read['over']:return dict(request=read,hints=[],can_authorize=False)
        links=[dict(src=s,dst=r['target'],kind='支撑',basis=r['reason']) for s in r['parents']]
        return dict(request=read,hints=self.history_hints(read,links),can_authorize=False)
