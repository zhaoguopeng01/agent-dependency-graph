"""G5.3. Keep G52, its authority boundary and its versioned proof engine.
This layer binds the *admissibility* of an actual submitted record to its sources.
The caller owns Policy. Nothing from a model can install or amend a policy.
"""
from dataclasses import dataclass
from pathlib import PurePosixPath
from copy import deepcopy
import hashlib,sys
from inherit53 import bootstrap,VERSION
bootstrap()
from g52 import G52,fp,fmt,require,valid
from lab.typed import Run
from admission52 import Admission
from business import HIST,PUBLIC_RULES
from watch52 import FileWatch

# Paths belong to a public task adapter. A new task owner declares additional
# informational files explicitly. Neither a suffix nor a user assertion grants a role.
FIELDS={'tag':frozenset(('actor.txt','003-01.txt','003-02.txt','003-03.txt','counts.txt','filter.txt','note.txt')),
        'plugin':frozenset(('enabled.txt','001.txt','002.txt','003-02.txt','note.txt'))}

def material(g,name):
    """Check the released object, observer pin and body agree before using it."""
    s=g._visible(name)
    files=g.x['heads']['observer']['files']
    require(name in files and files[name]==s['file_digest'],'wrong release manifest')
    require(s['head']==g._heads[s['node']]['version'],'source moved')
    if hasattr(g._bytes14,'verify_load'):g._bytes14.verify_load(s['hash'])
    text=g._body14(s['node'])
    require(fp(text)==s['hash'] and hashlib.sha256(text.encode()).hexdigest()==files[name],'body mismatch')
    return text,s['head']

def safe_name(p):
    return type(p) is str and bool(p) and p==p.strip() and all(c not in p for c in '\t\r\n\\\x00') and all(s not in ('','.','..') for s in p.split('/'))

@dataclass(frozen=True)
class Policy:
    scope:str
    track:str
    # Immutable host-issued rules. Version ids are internal, never chosen by a tool.
    originals:tuple
    schema:tuple
    edition:str
    informational:tuple=()
    @classmethod
    def approved(cls,scope,track,*,edition='v1',policy_path=HIST,informational=()):
        require(track in PUBLIC_RULES and valid(scope) and valid(edition) and (policy_path is None or safe_name(policy_path)),'unknown contract')
        # Explicit bindings inherited from the task itself, not the answer key.
        required=() if policy_path is None else ((policy_path,fp(PUBLIC_RULES[track]+'\n')),)
        schema=(('003-02.txt',fp('songCount')),) if track=='tag' else ()
        extras=tuple(sorted(set(informational)))
        require(all(safe_name(k) for k in extras) and policy_path not in FIELDS[track] and
                not set(extras)&(FIELDS[track]|set(dict(required))),'role overlap')
        return cls(scope,track,required,schema,edition,extras)
    def pins(self):
        # Inline policies are supplied by the host's task text, not citable files.
        return dict(self.originals) if self.originals else {'@instruction':fp(PUBLIC_RULES[self.track])}
    def bind(self,g,track,host_pins):
        require(self.scope==g.scope and self.track==track and valid(self.edition),'wrong authority')
        require(len(dict(self.originals))==len(self.originals),'conflicting policy pins')
        require(self==Policy.approved(g.scope,track,edition=self.edition,policy_path=self.originals[0][0] if self.originals else None,informational=self.informational),'unreviewed adapter')
        require(host_pins==self.pins(),'policy not approved for this task')
        g.available52()
        # A new rule document requires the host to resolve its role first.
        active={k for k,v in g.x['sources'].items() if v['active']}
        require(set(dict(self.originals))<=active and active<=FIELDS[track]|set(dict(self.originals))|set(self.informational),'unassigned publication role')
        heads={}
        for name,h in self.originals:
            text,rev=material(g,name)
            require(fp(text)==h,'policy version changed')
            heads[name]=rev
        schema={}
        for name,h in self.schema:
            if name in active:
                text,rev=material(g,name)
                require(fp(text)==h,'unsupported field definition')
                schema[name]=rev
        return heads,schema
    def identity(self,heads,mission):
        return fp([VERSION,sys.version_info[:3],self.scope,self.track,self.edition,self.pins(),self.schema,self.informational,heads,mission])

def classify(raw,phase,required,policy,optional,universe):
    """A reference can have exactly one scope role. Unknown names stay invalid.
    Old commits are never rewritten. Resolve leaf names only if unique.
    """
    fields={'revision','action','songCount','refs'}
    shape=(type(raw) is dict and set(raw)==fields and type(raw['revision']) is int and raw['revision']==phase
           and type(raw['action']) is list and all(type(x) is str for x in raw['action'])
           and (raw['songCount'] is None or type(raw['songCount']) is int)
           and type(raw['refs']) is list and all(type(x) is str for x in raw['refs']))
    roles={'policy':set(policy),'schema':set(optional),'direct':set(required)-set(optional)}
    require(not (roles['policy']&(roles['schema']|roles['direct'])),'ambiguous source role')
    recognized={name:label for label,names in roles.items() for name in names}
    accepted={label:[] for label in roles};bad=[]
    by_leaf={}
    for k in set(universe)|set(recognized):
        by_leaf.setdefault(k.rsplit('/',1)[-1],set()).add(k)
    for path in raw['refs'] if shape else ():
        name=path
        if safe_name(path) and '/' not in path:
            if len(by_leaf.get(path,()))!=1:
                bad.append(path);continue
            name=next(iter(by_leaf[path]))
        if not safe_name(path) or name not in recognized:
            bad.append(path);continue
        label=recognized[name]
        if name not in accepted[label]:accepted[label].append(name)
    missing=sorted(roles['direct']-set(accepted['direct']))
    return dict(valid=bool(shape and not bad and not missing),shape=shape,cited=accepted,missing=missing,unresolved=bad)

def invalidate(g,track,cause):
    st=g.x['decisions'].get(track)
    if st:
        if st['active']:
            g.x['trail'].append(dict(kind='expired',slot=track,receipt=st['active'],why=cause))
        st.update(active=None,paused=True)

class ScopedGate(Admission):
    """Recheck the trusted policy on both issue and reuse, including after restore."""
    def __init__(self,base,owner):
        super().__init__(base.g,base.slot,base.contract,base.jobs,base.target)
        self.owner=owner
    def maintain(self,values,locations,*,proposal=None):
        require(self.owner._issuing,'use bound submission')
        return super().maintain(values,locations,proposal=proposal)
    def carry(self,release,*,include=False):
        self.owner.recheck()
        return super().carry(release,include=include)
    def read(self):
        self.owner.recheck()
        value=super().read()
        st=self.g.x['decisions'][self.slot]
        receipt=self.g.x['receipts'][st['active']]
        evidence=receipt.get('basis53')
        require(evidence is not None and evidence['contract']==self.contract,'unbound policy')
        require(receipt['raw']['revision']==st['published'],'wrong candidate epoch')
        require(evidence['original']==fp(receipt['raw']) and all(receipt['raw'][k]==value[k] for k in ('action','songCount')),'changed original')
        require(st['active']==fp([self.slot,receipt['stamp'],receipt['raw'],receipt['content'],True,evidence['ordinal']]),'receipt identity')
        require(evidence['authority']==self.owner.heads,'policy not current')
        before=evidence['roles']
        require(before['valid'] and set(evidence['schema'])==set(before['cited']['schema']),'lost schema binding')
        checked=classify(receipt['raw'],st['published'],{p.removeprefix('@absence/') for p in receipt['inputs']},
                         self.owner.heads,self.owner.schema,self.g.x['heads']['observer']['files'])
        require(before==checked,'citation scope changed')
        for name,ver in evidence['schema'].items():
            require(self.owner.schema.get(name)==ver,'cited schema expired')
        return value

class BoundRun(Run):
    """Typed validation with named and versioned policy citations.
    The underlying graph type and vault format are unchanged.
    """
    def __init__(self,g,policy,host_pins,mission):
        require(valid(mission),'no purpose')
        self.policy=policy; self.host_pins=host_pins; self.mission=fp(mission)
        self._started=False;self._issuing=False
        self.heads,self.schema=policy.bind(g,policy.track,host_pins)
        contract=policy.identity(self.heads,self.mission)
        super().__init__(g,policy.track,version=contract)
        self.gate=ScopedGate(self.gate,self)
    def recheck(self):
        require(self.g.x['heads']['observer']['release']==self.phase,'expired publication')
        st=self.g.x['decisions'][self.track]
        require(self.epoch==st.get('epoch53') and not st['paused'] and st['stamp']==self.gate.stamp,'superseded task')
        try:
            require(self.policy.bind(self.g,self.track,self.host_pins)==(self.heads,self.schema),'policy changed')
            require(self.gate.contract==self.policy.identity(self.heads,self.mission),'mission changed')
            self.g.available52()
        except (KeyError,ValueError,TypeError):
            invalidate(self.g,self.track,'host or policy changed')
            raise
    def packet(self):
        self.recheck()
        return super().packet()
    def sync(self,src,phase):
        require(not self._started,'a binding can be installed only once')
        self._started=True
        require(self.policy.bind(self.g,self.track,self.host_pins)==(self.heads,self.schema),'stale authority')
        require(self.g.x['heads']['observer']['release']==phase,'unbound release')
        live=set(self.g.x['heads']['observer']['files'])&FIELDS[self.track]
        absent={'actor.txt'} if self.track=='tag' and 'actor.txt' not in live else set()
        require(set(src)==live|absent,'incomplete current inputs')
        self._issuing=True
        try:adoption=super().sync(src,phase)
        finally:self._issuing=False
        state=self.g.x['decisions'][self.track]
        self.epoch=state['epoch53']=state.get('epoch53',0)+1
        # A submitted optional schema can become stale without changing the
        # numerical calculation. It must never authorize an old receipt.
        if state.get('active'):
            try:self.gate.read()
            except (KeyError,ValueError,TypeError):
                invalidate(self.g,self.track,'support binding changed')
                state['paused']=False
                adoption['invalidated']=True
        return adoption
    def commit(self,raw):
        self.packet()
        required={p.removeprefix('@absence/') for p in self.binding['inputs']}
        classification=classify(raw,self.phase,required,self.heads,self.schema,self.g.x['heads']['observer']['files'])
        content={k:raw.get(k) if isinstance(raw,dict) else None for k in ('action','songCount')}
        self._issuing=True
        try:
            result=self.gate.maintain(self.inputs,self.loc,proposal=dict(content=content,raw=raw,
                admissible=classification['valid'],reason='submitted' if classification['valid'] else 'scope-or-citation'))
        finally:self._issuing=False
        rid=result['receipt'];row=self.g.x['receipts'][rid]
        ordinal=len(self.g.x['trail'])-1
        require(self.g.x['trail'][ordinal]['receipt']==rid,'lost admission event')
        row['basis53']=dict(contract=self.gate.contract,authority=dict(self.heads),
            schema={p:self.schema[p] for p in classification['cited']['schema']},
            original=fp(raw),ordinal=ordinal,roles=classification)
        result['roles']=deepcopy(classification)
        return result

def bind_current(g,policy,pins,mission,phase,*,cache=None):
    """Use only the observed, published release and an installed adapter.
    The cache contains at most one current version per active field.
    """
    try:
        run=BoundRun(g,policy,pins,mission)
        files=g.x['heads']['observer']['files']
        src={};fresh={}
        for k in sorted(set(files)&FIELDS[policy.track]):
            item=g._visible(k)
            key=(g.scope,k,item['head'])
            if cache is not None and key in cache and fp(cache[key])==item['hash'] and files[k]==item['file_digest']:
                value=cache[key]
            else:value=material(g,k)[0]
            fresh[key]=value
            src[k]=value
        if policy.track=='tag' and 'actor.txt' not in src:
            g.file('manifest/actor.txt',fmt(dict(inventory=fp(files),present=False)))
            src['actor.txt']='missing'
        status=run.sync(src,phase)
        if cache is not None:
            cache.clear();cache.update(fresh)
        return run,status
    except (ValueError,KeyError,TypeError):
        invalidate(g,policy.track,'invalid policy or inputs')
        if cache is not None:cache.clear()
        raise

