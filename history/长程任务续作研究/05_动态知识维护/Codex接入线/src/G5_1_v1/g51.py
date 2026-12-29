"""G5.1: checked, typed calculations plus the complete inherited G5 approval path.

Rules are trusted, deterministic functions of get(). Callers must identify changes
in environment, helper code and configuration in the contract argument.
A receipt never authorizes an action. Only the original G5 review path can.
"""
import json, sys
from pathlib import Path
from copy import deepcopy
from collections import Counter
from hashlib import sha256

HERE51=Path(__file__).resolve().parent
PARENT=HERE51.parent/'G5_独立局部验证_v1'
sys.path[:0]=[str(HERE51.parent/'G5_v1'),str(PARENT)]
from g5 import G5
from local14 import fmt,fp,require
from files14 import RANGE,valid
from objects51 import Objects51

VERSION='G5.1'
ABSENT=object()

def signature(fn,contract):
    # Detect a direct implementation change even if a caller forgot to bump a label.
    # External/closure semantics must additionally be pinned by the caller.
    from types import CodeType
    def identity(c):
        return [c.co_code.hex(),c.co_names,c.co_varnames,c.co_freevars,c.co_cellvars,
                c.co_exceptiontable.hex(),[identity(x) if isinstance(x,CodeType) else
                (sorted(map(repr,x)) if isinstance(x,frozenset) else repr(x)) for x in c.co_consts]]
    require(valid(contract) and hasattr(fn,'__code__'),'explicit rule contract required')
    def binding(f,seen):
        require(id(f) not in seen,'recursive helper requires an explicit wrapper')
        values=[]
        for cell in (f.__closure__ or ()):
            v=cell.cell_contents
            if isinstance(v,CodeType):values.append(identity(v))
            elif hasattr(v,'__code__'):values.append(binding(v,seen|{id(f)}))
            else:values.append(v)
        return [identity(f.__code__),f.__defaults__,f.__kwdefaults__,values]
    return fp([contract,binding(fn,set())])

class G51(Objects51,G5):
    def __init__(self,g=None,d=None):
        super().__init__(g,d)
        self.proofs={}
        self.attempts=[]
        self.count=Counter()
        self.catalog={}
        self.links51={}
        self._tip=None
        self._paused=set()
        self.unmapped={}

    def _extras(self):
        return deepcopy(dict(proofs=self.proofs,attempts=self.attempts,paused=sorted(self._paused),
                             catalog=self.catalog,links=self.links51,unmapped=self.unmapped))
    def _attach(self,x):
        x=deepcopy(x)
        self._paused=set(x['paused'])
        self.proofs=x['proofs'];self.attempts=x['attempts']
        self.unmapped=x['unmapped']
        self.catalog=x['catalog'];self.links51=x['links']
        for k,p in self.proofs.items():
            require(self._consistent(k,p),'certificate mismatch')
        self._check_catalog()
        return self
    def checkpoint(self):
        data=dict(version=VERSION,base=super().checkpoint(),extra=self._extras())
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,state):
        body=state['data']
        if body['version']=='G4-rc14':
            # Legacy data keep their original meaning. No new certificate is inferred.
            return super().restore(state)
        require(body['version']==VERSION and state['sha']==fp(body),'G5.1 checkpoint drift')
        return super().restore(body['base'])._attach(body['extra'])

    def _install(self,entry,notify):
        super()._install(entry,notify)
        if notify:
            path=entry['path']
            self.proofs.pop(path,None)
            prior=self.links51.pop(path,None)
            if prior:self.unmapped[path]=prior['scope']
            if entry['role']=='deleted':self.unmapped.pop(path,None)
    def record_result(self,path,text,*,inputs,seen=(),claims=()):
        # A single uncited insert requires no destructive line relocation. All
        # checks on the file run before the inherited atomic file append.
        if valid(text) and not RANGE.search(text) and not self._captured.get(path):
            require(valid(path) and inputs and '#' not in path,'bad result')
            groups=[list(dict.fromkeys(group)) for group in inputs]
            self.file(path,text,'result',groups=groups,seen=seen,claims=claims)
            self._captured[path]=[]
            return dict(explicit={},unresolved=self.cross_references(),can_authorize=False)
        return super().record_result(path,text,inputs=inputs,seen=seen,claims=claims)

    def _consistent(self,k,p):
        row=self._heads.get(k)
        return bool(row and row['role']=='result' and row['version']==p['version'] and
                    row['body']==p['body'] and sorted(row['refs'])==sorted(p['sources']) and
                    p['digest']==fp({key:val for key,val in p.items() if key!='digest'}))

    def _typed(self,k):
        require(k in self._current14 and k not in self._held14,'unavailable '+k)
        return json.loads(self._body14(k))

    def _parents(self,refs):
        return {s:self.proofs[s]['digest'] for s in refs if s in self.proofs}

    def _ready(self,k,versions,visited):
        require(not self._paused,'unfinished batch')
        if k in visited:return
        require(k in self._current14 and k not in self._held14,'stale '+k)
        entry=self._heads[k]
        # A lazy restore verifies each required upstream blob upon first use as well.
        if hasattr(self._bytes14,'verify_load'):self._bytes14.verify_load(entry['body'])
        if entry['role']=='source':
            require(k not in versions,'rule/source collision')
        else:
            proof=self.proofs.get(k)
            require(proof and versions.get(k)==proof['rule'] and self._consistent(k,proof),'unverified '+k)
            require(proof['parents']==self._parents(proof['sources']),'parent verification changed')
            for src,body in proof['sources'].items():
                require(self._heads[src]['body']==body and
                        self._heads[src]['version']==entry['refs'][src],'evidence drift')
                self._ready(src,versions,visited)
        visited.add(k)
    def checked_value(self,k,versions):
        require(k in self.proofs,'no checked result')
        self._ready(k,versions,set())
        return self._typed(k)

    def evaluate(self,k,fn,contract,versions,*,candidate=ABSENT,content_only=False,_allow=None):
        """Compute or validate at intake. A wrong submission stays in the rejection log.
        Returns only recomputed/certified content. No candidate becomes a source.
        """
        rule=signature(fn,contract)
        require(versions.get(k)==rule,'unregistered rule')
        require(k not in self._bound14 or not self._bound14[k],'claimed output needs normal review')
        old=self.proofs.get(k)
        mode='computed'
        if old and self._consistent(k,old) and old['rule']==rule:
            same=True
            for s,h in old['sources'].items():
                if _allow is not None and s not in _allow:same=False;break
                try:self._ready(s,versions,set())
                except ValueError:same=False;break
                if self._heads[s]['body']!=h:
                    same=False;break
            if same and k in self._current14 and old['parents']==self._parents(old['sources']):mode='cached'
            elif same and content_only and old['pure']:mode='rebound'
        if mode=='computed':
            used={};failed=[]
            def read(src):
                failed.append(src)
                require(src!=k and (_allow is None or src in _allow),'unavailable or cyclic dependency')
                self._ready(src,versions,set())
                used[src]=self._heads[src]['body']
                value=self._typed(src)
                failed.pop()
                return value
            result=fn(read)
            require(not failed,'unobserved missing input, declare it explicitly')
            require(used,'no observed input')
            body=fmt(result)
        else:
            used=old['sources']
            body=self._body14(k)
        # Committed value always comes from the trusted computation or its exact receipt.
        match=None if candidate is ABSENT else fmt(candidate)==body
        if mode!='cached':
            version=super().file(k,body,'result',groups=[sorted(used)])
            p=dict(rule=rule,version=version,body=self._heads[k]['body'],sources=used,pure=bool(content_only),parents=self._parents(used))
            self.proofs[k]=dict(p,digest=fp(p))
            # A same-value change of evaluator can leave legacy file versions identical.
            # Re-open explicitly bound approvals, including downstream artifacts.
            if old and old['version']==version and self.proofs[k]['digest']!=old['digest']:
                for path in self.source_changes([k]):
                    keys=sorted(self._bound14.get(path,()))
                    if keys:
                        self._held14[path]=keys
                        self.g.file_event(path,keys,self.proofs[k]['digest'],True)
        if match is not None:
            self.attempts.append(dict(path=k,proof=self.proofs[k]['digest'],offered=fp(fmt(candidate)),
                                      accepted=match,mode=mode))
        self.count[mode]+=1
        return dict(mode=mode,accepted=match,proof=self.proofs[k]['digest'],can_authorize=False)

    def compute_batch(self,values,jobs,contract,*,pure=(),offers=None):
        require(self._paused<=jobs.keys(),'resume all failed jobs')
        self._paused=set()
        try:
            return self._batch(values,jobs,contract,pure=pure,offers=offers)
        except BaseException:
            self._paused=set(jobs)
            raise

    def _batch(self,values,jobs,contract,*,pure=(),offers=None):
        """Topologically ordered deterministic jobs, over an explicit complete source set.
        Previously observed sources omitted from the supplied mapping are not implicitly
        valid. The caller must retire them or send an explicit missing value.
        """
        require(not (values.keys() & jobs.keys()),'overlapping roles')
        offers={} if offers is None else offers
        require(set(offers)<=jobs.keys() and set(pure)<=jobs.keys(),'unknown job')
        registry={k:signature(f,contract) for k,f in jobs.items()}
        old={s for k in jobs for s in self.proofs.get(k,{}).get('sources',{})}
        for k in sorted(old-values.keys()-jobs.keys()):
            require(k in self._heads and self._heads[k]['role']=='deleted','missing prior source '+k)
        dirty=set()
        for k,v in sorted(values.items()):
            was=self._heads.get(k,{}).get('version')
            current=self.file(k,fmt(v))
            if was!=current:dirty.add(k)
        updated={k for k in jobs if k not in self._current14 or
                    self.proofs.get(k,{}).get('rule')!=registry[k]}
        seeds=set(offers)|dirty|updated
        todo=seeds|set(self.source_changes(sorted(seeds & self._heads.keys())))
        ran={};available=set(values)
        for k,fn in jobs.items():
            if k in todo:
                ran[k]=self.evaluate(k,fn,contract,registry,content_only=k in pure,
                                     candidate=offers.get(k,ABSENT),_allow=available)
            available.add(k)
        return dict(versions=registry,steps=ran,changed=sorted(dirty),can_authorize=False)
