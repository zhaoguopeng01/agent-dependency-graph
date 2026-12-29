"""G5.2. One G5.1 graph, with coverage, scoped original positions and reviewed claims.

The execution controller owns this object. Never expose registration, review, history
or the storage root as write tools to a model. Read-only responses are untrusted data.
"""
from pathlib import Path
import sys, json, re, hashlib
from copy import deepcopy
HERE=Path(__file__).resolve().parent
P51=HERE.parent/'G5_1_v1'
sys.path.insert(0,str(P51))
from g51 import G51,fmt,fp,require,valid,RANGE
from reach52 import Evidence, index_document, features, risk, review_gaps, references, rank_version
from files14 import Files14
from collections import defaultdict, Counter
VERSION='G5.2'
from journal52 import Journal52
class G52(Journal52,Evidence,G51):
    def __init__(self,g=None,d=None,*,scope='default'):
        super().__init__(g,d)
        require(valid(scope),'scope')
        self.x=dict(scope=scope,sources={},coverage={},reviews={},actions={},trail=[],
                    decisions={},heads={},readings={},tickets={},receipts={},events=0)
        self._index=None
        self._serial=None
        self._ephemeral={}
        self._tails52={}
    @property
    def scope(self):return self.x['scope']

    def checkpoint(self):
        data=dict(version=VERSION,base=super().checkpoint(),extension=deepcopy(self.x))
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,state):
        body=state['data']
        if body.get('version')!=VERSION:return super().restore(state)
        require(fp(body)==state['sha'],'G52 state drift')
        return super().restore(body['base']).attach52(body['extension'])
    def attach52(self,data):
        require(set(data)==set(self.x) and valid(data['scope']),'incomplete state')
        self.x=deepcopy(data);self._index=None
        for k,v in self.x['sources'].items():
            p=v['node']
            require(p==self._source_id(k) and self._heads[p]['version']==v['head'],'source mapping drift')
            require(v['active']==(p in self._current14),'inactive material')
        return self

    def record_edit(self,path,edit,*,base=None,seen=(),claims=(),scope=None,decoder=None):
        # Intentionally preserve the receipt and parsing error. A failed decode must not
        # discard the newly written draft or give it a successful validation.
        try:
            out=super().record_edit(path,edit,base=base,seen=seen,claims=claims,scope=scope,decoder=decoder)
        except Exception:
            if path in self.unmapped:
                self.x['coverage'][path]=dict(version=self._heads[path]['version'],gaps=[dict(line=0,reason='decoder-error')])
            raise
        if edit['mode']=='clear':
            self.x['coverage'].pop(path,None)
        else:
            obj=out.get('objects',[])
            gaps=review_gaps(self._body14(path),obj,decoder is not None)
            self.x['coverage'][path]=dict(version=self._heads[path]['version'],gaps=gaps)
            out['coverage']=deepcopy(gaps)
        return out

    def next_checks(self,*a,**kw):
        out=super().next_checks(*a,**kw)
        gaps={}
        for p,c in self.x['coverage'].items():
            if p not in self._current14 or self._heads[p]['version']!=c['version']:
                gaps[p]=[dict(line=0,reason='stale-draft')]
            elif c['gaps']:
                gaps[p]=deepcopy(c['gaps'])
        out['coverage_gaps']=gaps
        # Keep the old table warnings intact and make silent empty extraction
        # visible even to clients reading only object_pending.
        for p,c in self.links51.items():
            if not c['items'] and p in gaps:
                out.setdefault('object_pending',{}).setdefault(p,[]).append(
                    dict(reason='no-objects',scope=c['scope'],can_authorize=False))
        return out

    def _source_id(self,name):
        # Safe, single-scope domain. Complex names have a stable encoded node.
        if re.fullmatch(r'([A-Za-z][\w.-]*|\d{5,})',name) and name not in ('decision',):return name
        return 'ref_'+fp([self.scope,name])
    def publish(self,path,version,body,*,scope=None,readable=True,revoked=False):
        """Trusted ingestion only. Input order is a publication order, not a filename sort.
        Revocation hides all old versions from ordinary retrieval. No body is required
        or inspected on a negative permission decision.
        """
        if scope is not None and scope!=self.scope:return None
        require(valid(path) and not path.startswith('/') and '..' not in path.split('/') and '\0' not in path,'not relative')
        require(type(version) in (str,int) and str(version).strip() and type(readable) is bool and type(revoked) is bool,'version/permission')
        old=self.x['sources'].get(path)
        active=readable and not revoked and isinstance(body,str) and bool(body.strip())
        if not old and not readable:return None
        code=fp(body) if active else None
        if old and old['version']==version and old['active']==active and old['readable']==readable:
            require(old['hash']==code,'immutable source drift')
            return old['head']
        # The private release ledger survives loss of access; readable history does not.
        lineage=deepcopy(old['lineage']) if old else {}
        serial=rank_version(version)
        water=old['water'] if old else None
        ident=fp(str(version))
        if active:
            require(ident not in lineage,'version replay')
            if serial is not None and water is not None:
                require(serial>water,'version rollback')
        if serial is not None:water=max(water,serial) if water is not None else serial
        if ident not in lineage or active:lineage[ident]=code
        node=self._source_id(path)
        require(old or node not in self._heads,'source path collision')
        # A new release with the same bytes must still reopen proofs. Its content
        # object remains deduplicated, the release has its own version identity.
        if old and old['active'] and old['hash']==code:self.file(node,'','deleted')
        head=self.file(node,body if active else '', 'source' if active else 'deleted')
        self.x['events']+=1
        history=old['past']+[self._prior(old)] if old and readable and old['readable'] else []
        record=dict(node=node,head=head,version=version,hash=code,active=active,readable=readable,lineage=lineage,water=water,
                    rev=self.x['events'],past=history,**(index_document(body) if active else dict(lines=[],marks=[])))
        self.x['sources'][path]=record
        self._index=None
        self._changed52(path,old,record)
        self._impact52(path,old,record)
        return head

    @staticmethod
    def _prior(obj):
        return {k:v for k,v in obj.items() if k not in ('past','lineage','water')}
    def remember_read(self,who,positions):
        require(valid(who),'reader id')
        items=[]
        for ref in positions:
            doc=self._visible(ref['path'])
            require(doc['version']==ref['version'],'stale read')
            require(1<=ref['lo']<=ref['hi']<=len(doc['lines']),'read bounds')
            item=dict(path=ref['path'],head=doc['head'],lo=ref['lo'],hi=ref['hi'])
            require(ref.get('head',doc['head'])==doc['head'],'stale location')
            if 'offset' in ref:
                size=sum(z['chars'] for z in doc['lines'][ref['lo']-1:ref['hi']])
                pos=ref['offset'];body=ref.get('text')
                require(type(pos) is int and pos>=0 and isinstance(body,str) and 0<len(body)<=size-pos,'bad read fragment')
                item.update(offset=pos,chars=len(body),hash=fp(body),partial=bool(pos or len(body)<size))
            items.append(item)
        self.x['readings'].setdefault(who,[]).extend(items)
        return len(items)

    def write_artifact(self,name,text,*,who,mode='set',before=None,purpose,question,limit=4096,uses=()):
        """Record an actual write. A read trace or a proposed use cannot approve it."""
        require(valid(who) and valid(name) and valid(text) and valid(question) and valid(purpose),'missing artifact spec')
        path='out/'+fp(name)
        prior=self._heads.get(path)
        base=None
        if mode in ('append','replace'):
            require(prior and prior['role']=='result','missing base')
            base='history/'+prior['version']
            # Immutable prior input, plus its external version in the execution record.
            self.file(base,self._body14(path))
        require(mode in ('set','append','replace'),'use retire_artifact for deletion')
        seen=self.x['readings'].pop(who,[])
        log=dict(file=path.split('/')[-1],mode=mode,text=text,before=before)
        # Avoid treating e.g. a URL port or an unknown citation as trusted. Unresolved
        # explicit markers remain covered by the search, never silently drop the write.
        try:
            # The staged G5 writer gets a single trusted principal. Its direct
            # references to visible work products stay distinct from originals.
            require('pending_writer' not in self.x['heads'],'overlapping writes')
            self.x['heads']['pending_writer']=who
            try:result=self.record_edit(path,log,base=base,seen=[i['path'] for i in seen])
            finally:self.x['heads'].pop('pending_writer',None)
        except ValueError as exc:
            if not any(s in str(exc) for s in ('citation','reference','anchor','range','bad span','relocation','rebind','unknown or stale input')):raise
            full=text
            if mode=='append':full=self._body14(base)+text
            if mode=='replace':
                prev=self._body14(base)
                require(prev.count(before)==1,'unknown replacement')
                full=prev.replace(before,text)
            for p in self._captured.pop(path,[]):self.file(p,'','deleted')
            key='edit/'+fp(log)
            self.file(key,fmt(log))
            self.file(path,full,'result',groups=[[key]+([base] if base else [])],seen=[r['path'] for r in seen])
            result=dict(explicit={},unresolved=[str(exc)],coverage=[dict(line=0,reason='unresolved-citation')])
            self.x['coverage'][path]=dict(version=self._heads[path]['version'],gaps=result['coverage'])
        full=self._body14(path)
        proof=self._probe_artifact(path,question=question,purpose=purpose,limit=limit,required=uses)
        # Preserve exact source identities, source ranges and the draft line
        # separately. The legacy 'explicit' field contains *draft line numbers*.
        originals={doc['node']:p for p,doc in self.x['sources'].items()}
        products={k:v['name'] for k,v in self.x['actions'].items() if v['type']=='draft'}
        anchors=[]
        for line,nodes in sorted(result['explicit'].items()):
            entry=self._heads[path+'#'+str(line)]
            for node in nodes:
                anchors.append(dict(line=int(line),node=node,path=originals.get(node,products.get(node)),
                   kind='draft' if node in products else 'source',
                   source=entry['refs'][node],spans=deepcopy(entry['lines'][node]),
                   position_version=entry['version']))
        receipt=dict(artifact=name,node=path,version=self._heads[path]['version'],mode=mode,
                     base=prior['version'] if base else None,seen=seen,purpose=purpose,
                     anchors=anchors,explicit=sorted(str(x) for x in result['explicit']),unresolved=result['unresolved'],
                     claims=review_gaps(full,[],False),ticket=proof['ticket'],evidence_state=proof['state'],
                     certified=False)
        self.x['trail'].append(receipt)
        return dict(receipt=deepcopy(receipt),check=proof)
    def _probe_artifact(self,node,**kwargs):
        # A superseded draft is still useful as a search query. It must never
        # receive a ticket or an approval by rebinding it to updated originals.
        draft=self._body14(node)
        if node in self._current14:
            linked=[]
            for entry in self._captured.get(node,()):
                record=self._heads[entry]
                for source,positions in record['lines'].items():
                    r=self.x['actions'].get(source)
                    if r and r['type']=='draft':
                        linked.append(dict(name=r['name'],head=record['refs'][source],positions=deepcopy(positions),
                            state=self.draft_state(r,question=kwargs['question'],purpose=kwargs['purpose'])))
            reply=self.probe(draft=draft,_binding=[node,self._heads[node]['version']],**kwargs)
            if linked:
                # The archive search does not treat an earlier draft as a
                # raw source. Expose the separate, versioned candidate and
                # require an independent binding before it can support reuse.
                reply['intermediates']=linked
                reply['issues']=[x for x in reply['issues'] if x!='unresolved-citation']+['check-prior-work']
                reply['state']='review' if all(p['state']=='verified' for p in linked) and reply['evidence'] else 'insufficient'
                if reply.get('ticket'):self._ephemeral.pop(reply['ticket'],None)
                reply['ticket']=None
            return reply
        kwargs['refresh']=True
        return self.probe(draft=draft,_stale=True,**kwargs)
    def retire_artifact(self,name):
        p='out/'+fp(name)
        self.record_edit(p,dict(mode='clear',file=p.split('/')[-1],text=''))
        if p in self.x['actions']:self.x['actions'][p]['retired']=True
        self.x['trail'].append(dict(artifact=name,node=p,version=self._heads[p]['version'],mode='clear'))


    def record_result(self,path,text,*,inputs,seen=(),claims=()):
        if references(text) and not RANGE.search(text):
            from workflow14 import Work14
            return Work14.record_result(self,path,text,inputs=inputs,seen=seen,claims=claims)
        return super().record_result(path,text,inputs=inputs,seen=seen,claims=claims)

    def capture(self,path,text,*,seen=()):
        # Preserve rc14 relocation guards. Resolve qualified citations as a whole.
        # A suffix can never silently redirect a qualified path to a root basename.
        require(valid(path) and valid(text) and all(valid(p) for p in seen),'capture')
        rows={}
        for j,line in enumerate(text.splitlines(),1):
            ranges=defaultdict(list)
            for label,a,b in references(line):
                doc=self.x['sources'].get(label)
                who=self.x['heads'].get('pending_writer')
                parent='out/'+fp(label)
                row=self.x['actions'].get(parent)
                exposed=(who and row and row['type']=='draft' and not row.get('retired')
                         and (row['shared'] or row['thread']==who))
                if exposed:
                    require(doc is None and parent in self._current14 and parent!=path and
                            path not in self._ancestors(parent),'ambiguous or stale citation '+label)
                    s=parent
                else:
                    s=doc['node'] if doc else label
                    require((not who or doc and doc['active']) and s in self._current14 and self._heads[s]['role']=='source',
                            'unregistered citation '+label)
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
