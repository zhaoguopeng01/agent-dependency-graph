"""Single-writer incremental snapshots. Keep the root separately in trusted storage.
Bodies can be loaded on demand. Full audit and the original portable snapshot remain available.
"""
from g51 import G51,G5,fp,require,fmt,sha256,VERSION
from guard14 import Graph14,Reader14
from collections.abc import MutableMapping
import json

class Bodies(MutableMapping):
    def __init__(self,pool,ids):
        self.pool=pool; self.ids=set(ids);self.cache={}
    def __iter__(self):return iter(self.ids)
    def __len__(self):return len(self.ids)
    def __contains__(self,k):return k in self.ids
    def __getitem__(self,k):
        if k not in self.ids:raise KeyError(k)
        if k not in self.cache:
            text=json.loads(self.pool[k])
            require(isinstance(text,str) and fp(text)==k,'body drift')
            self.cache[k]=text
        return self.cache[k]
    def verify_load(self,k):self[k]
    def __setitem__(self,k,text):
        require(fp(text)==k,'bad body')
        self.ids.add(k);self.cache[k]=text
    def __delitem__(self,k):raise TypeError('immutable')
    def __deepcopy__(self,memo):return dict(self.items())

class Vault:
    def __init__(self):
        self.pool={}
        self.tip=None
    def _add(self,obj):
        b=fmt(obj).encode()
        h=sha256(b).hexdigest()
        if h not in self.pool:self.pool[h]=b
        return h
    def _read(self,digest):
        raw=self.pool[digest]
        require(sha256(raw).hexdigest()==digest,'store drift')
        return json.loads(raw)
    def commit(self,n):
        require(type(n) is G51 and n._tip==self.tip,'stale writer or untracked import')
        start=getattr(n,'_saved_rows',0)
        rows=n._log14[start:]
        for entry in rows:
            h=entry['body']
            if h not in self.pool:require(self._add(n._bytes14[h])==h,'content mismatch')
        base=self._add(super(G5,n).checkpoint())
        # Audit trail is append-only, facts and derived state use content pointers.
        parts=dict(unmapped=n.unmapped,paused=sorted(n._paused),captured=n._captured,pending=n._held14,review=n._review14,
                   catalog=n.catalog,links=n.links51,attempts=n.attempts)
        ptrs={k:self._add(v) for k,v in parts.items()}
        prev=getattr(n,'_proof_ids',{})
        proofs={k:v for k,v in n.proofs.items() if prev.get(k)!=v['digest']}
        change=dict(version=VERSION,prev=self.tip,base=base,extra=ptrs,rows=rows,
                    removed=sorted(prev.keys()-n.proofs.keys()),proofs=proofs,total=len(n._log14))
        head=self._add(change)
        n._proof_ids={k:v['digest'] for k,v in n.proofs.items()}
        n._saved_rows=len(n._log14)
        self.tip=n._tip=head
        return head

    def restore(self,head,*,audit=False):
        chain=[];cursor=head;seen=set()
        while cursor:
            require(cursor not in seen,'cycle in history')
            seen.add(cursor)
            v=self._read(cursor)
            require(v['version']==VERSION,'unexpected wire format')
            chain.append(v);cursor=v['prev']
            if audit:
                self._read(v['base'])
                for h in v['extra'].values():self._read(h)
        require(chain,'missing checkpoint')
        top=chain[0]
        n=super(G5,G51).restore(self._read(top['base']))
        n.g=Graph14.restore(n.g.snapshot());n.reader=Reader14(n.g,n.d)
        n._reset_files()
        proof={};events={};ids=set()
        for piece in reversed(chain):
            for row in piece['rows']:
                p=row['path'];body=row['body'];ids.add(body)
                require(body in self.pool and len(n._log14)+1==row['seq'],'missing body or record')
                require(row['previous']==n._heads.get(p,{}).get('version'),'broken revision')
                require(fp({k:v for k,v in row.items() if k!='version'})==row['version'],'changed metadata')
                if row.get('carried'):
                    before=events[row['carried']]
                    require(all(before[k]==row[k] for k in ('body','role','refs','groups','lines','claims')),'bad move')
                else:
                    require(all(n._heads[s]['version']==rev for s,rev in row['refs'].items()),'dangling version')
                n._install(row,False)
                events[row['version']]=row
            require(len(n._log14)==piece['total'],'missing history')
            for k in piece['removed']:del proof[k]
            proof.update(piece['proofs'])
        n._bytes14=Bodies(self.pool,ids)
        if audit:
            for h in ids:n._bytes14[h]
        x={k:self._read(h) for k,h in top['extra'].items()}
        n._captured=x.pop('captured');n._held14=x.pop('pending');n._review14=x.pop('review')
        require(set(n._held14)<=n._heads.keys() and n.g.file_holds()==n._held14,'pending mismatch')
        n._attach(dict(x,proofs=proof))
        n._saved_rows=len(n._log14);n._tip=head
        n._proof_ids={k:v['digest'] for k,v in proof.items()}
        return n
    def size(self):
        return sum(len(v)+len(k) for k,v in self.pool.items())+len(self.tip or '')
