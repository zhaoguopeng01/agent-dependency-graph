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
from reach52 import Evidence, index_document, features, risk, review_gaps
VERSION='G5.2'
class G52(Evidence,G51):
    def __init__(self,g=None,d=None,*,scope='default'):
        super().__init__(g,d)
        require(valid(scope),'scope')
        self.x=dict(scope=scope,sources={},coverage={},reviews={},actions={},trail=[],
                    decisions={},heads={},readings={},tickets={},receipts={},events=0)
        self._index=None
        self._serial=None
        self._ephemeral={}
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
        if old and old['version']==version and old['active']==active:
            require(old['hash']==code,'immutable source drift')
            return old['head']
        if old and active:
            prior=old['past']+[dict(version=old['version'],hash=old['hash'])]
            for v in prior:
                if v['version']==version and v['hash']:
                    require(v['hash']==code and not old['active'] and old['version']==version,'version replay')
            if isinstance(version,int) and isinstance(old['version'],int):
                require(version>=old['version'],'version rollback')
        node=self._source_id(path)
        require(old or node not in self._heads,'source path collision')
        # A new release with the same bytes must still reopen proofs. Its content
        # object remains deduplicated, the release has its own version identity.
        if old and old['active'] and old['hash']==code:self.file(node,'','deleted')
        head=self.file(node,body if active else '', 'source' if active else 'deleted')
        self.x['events']+=1
        history=old['past']+[self._prior(old)] if old and readable and old['readable'] else []
        record=dict(node=node,head=head,version=version,hash=code,active=active,readable=readable,
                    rev=self.x['events'],past=history,**(index_document(body) if active else dict(lines=[],marks=[])))
        self.x['sources'][path]=record
        self._index=None
        self._changed52(path,old,record)
        return head

    @staticmethod
    def _prior(obj):
        return {k:v for k,v in obj.items() if k!='past'}
    def remember_read(self,who,positions):
        require(valid(who),'reader id')
        items=[]
        for ref in positions:
            doc=self._visible(ref['path'])
            require(doc['version']==ref['version'],'stale read')
            require(1<=ref['lo']<=ref['hi']<=len(doc['lines']),'read bounds')
            items.append(dict(path=ref['path'],head=doc['head'],lo=ref['lo'],hi=ref['hi']))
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
            result=self.record_edit(path,log,base=base,seen=[i['path'] for i in seen])
        except ValueError as exc:
            if not any(s in str(exc) for s in ('citation','reference','anchor','range')):raise
            full=text
            if mode=='append':full=self._body14(base)+text
            if mode=='replace':
                prev=self._body14(base)
                require(prev.count(before)==1,'unknown replacement')
                full=prev.replace(before,text)
            key='edit/'+fp(log)
            self.file(key,fmt(log))
            self.file(path,full,'result',groups=[[key]+([base] if base else [])],seen=[r['path'] for r in seen])
            result=dict(explicit={},unresolved=[str(exc)],coverage=[dict(line=0,reason='unresolved-citation')])
            self.x['coverage'][path]=dict(version=self._heads[path]['version'],gaps=result['coverage'])
        full=self._body14(path)
        proof=self.probe(purpose=purpose,question=question,draft=full,limit=limit,required=uses)
        receipt=dict(artifact=name,node=path,version=self._heads[path]['version'],mode=mode,
                     base=prior['version'] if base else None,seen=seen,purpose=purpose,
                     explicit=sorted(str(x) for x in result['explicit']),unresolved=result['unresolved'],
                     claims=review_gaps(full,[],False),ticket=proof['ticket'],evidence_state=proof['state'],
                     certified=False)
        self.x['trail'].append(receipt)
        return dict(receipt=deepcopy(receipt),check=proof)
    def retire_artifact(self,name):
        p='out/'+fp(name)
        self.record_edit(p,dict(mode='clear',file=p.split('/')[-1],text=''))
        self.x['trail'].append(dict(artifact=name,node=p,version=self._heads[p]['version'],mode='clear'))

