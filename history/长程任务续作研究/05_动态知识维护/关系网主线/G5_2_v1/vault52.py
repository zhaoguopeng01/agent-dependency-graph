"""Incremental, single-writer disk archive. A trusted external head detects rollback.
SQLite contains canonical content-addressed bytes. Read permission is enforced before
publication and retrieval, never by filename matching. Use a private, per-scope database.
"""
import hashlib,sqlite3,os,re,json,copy,time
from g52 import G52,G51,fmt,fp,require,VERSION
from vault51 import Vault,Bodies
from collections import Counter
from collections.abc import MutableMapping
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()
class BlobMap(MutableMapping):
    def __init__(self,conn,meters):
        self.db=conn;self.stats=meters
    def __contains__(self,k):
        return bool(self.db.execute('SELECT 1 FROM blobs WHERE h=?',(k,)).fetchone())
    def __len__(self):return self.db.execute('SELECT COUNT(*) FROM blobs').fetchone()[0]
    def __iter__(self):return (x[0] for x in self.db.execute('SELECT h FROM blobs'))
    def __getitem__(self,k):
        hit=self.db.execute('SELECT body FROM blobs WHERE h=?',(k,)).fetchone()
        if hit is None:raise KeyError('missing blob')
        b=hit[0];require(sha(b)==k,'corrupt blob')
        self.stats.update(blob_reads=1,bytes_read=len(b));return b
    def __setitem__(self,k,b):
        require(sha(b)==k,'bad hash')
        self.db.execute('INSERT INTO blobs(h,body) VALUES(?,?)',(k,b))
        self.stats.update(writes=1,bytes_written=len(b)+64)
    def __delitem__(self,k):raise TypeError('immutable')
    def fragment(self,k,offset,size):
        hit=self.db.execute('SELECT rowid FROM blobs WHERE h=?',(k,)).fetchone()
        require(hit is not None,'lost fragment')
        with self.db.blobopen('blobs','body',hit[0],readonly=True) as blob:
            blob.seek(offset);data=blob.read(size)
        require(len(data)==size,'incomplete fragment')
        self.stats.update(ranges=1,fragment_bytes=len(data));return data

class DiskBodies(Bodies):
    def read_fragment(self,h,start,size):
        require(h in self.ids,'unknown content')
        return self.pool.fragment(h,start,size)
    def verify_load(self,k):
        if k in self.cache:
            require(fp(self.cache[k])==k,'memory body mismatch')
        if k in self.pool:
            # The database is a trusted single-writer store. Recheck once after
            # restore and whenever another transaction, including external mutation,
            # changes the file. Underlying task input files have their own watcher.
            stamp=(self.pool.db.total_changes,self.pool.db.execute('PRAGMA data_version').fetchone()[0])
            if not hasattr(self,'stamps'):self.stamps={}
            if self.stamps.get(k)!=stamp:
                b=self.pool[k];self.cache[k]=json.loads(b)
                self.stamps[k]=stamp
        else:require(k in self.cache,'lost content')

class Vault52:
    def __init__(self,location=':memory:',*,expected=None):
        if str(location)!=':memory:':
            path=Path(location)
            require(not path.is_symlink() and path.parent.resolve()==path.parent.absolute(),'invalid database')
        self.db=sqlite3.connect(location,timeout=3,isolation_level=None)
        self.db.executescript("""
        PRAGMA synchronous=FULL;
        PRAGMA trusted_schema=OFF;
        CREATE TABLE IF NOT EXISTS blobs(h TEXT PRIMARY KEY,body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS anchor(id INTEGER PRIMARY KEY CHECK(id=1),root TEXT NOT NULL);
        """)
        if str(location)!=':memory:':os.chmod(location,0o600)
        self.stats=Counter()
        self.v=Vault();self.v.pool=BlobMap(self.db,self.stats)
        self.tip=self._head()
        if self.tip!=expected:
            self.close();raise ValueError('external root required or rolled back')
        self.v.tip=None if self.tip is None else self.v._read(self.tip)['base']
    def _head(self):
        r=self.db.execute('SELECT root FROM anchor WHERE id=1').fetchone()
        return r[0] if r else None
    def size(self):
        return self.db.execute('SELECT coalesce(SUM(64+length(body)),0) FROM blobs').fetchone()[0]+(64 if self.tip else 0)
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

    def _push(self,tips,tag,rows,*,reset=False):
        tip,count=tips.get(tag,(None,0))
        if reset or count>len(rows):tip,count=None,0
        for row in rows[count:]:tip=self.v._add([tip,row])
        tips[tag]=[tip,len(rows)]
        return tip

    def _unroll(self,tips,tag,tip):
        out=[];seen=set();h=tip
        while h is not None:
            require(h not in seen,'chain cycle')
            seen.add(h);h,obj=self.v._read(h)
            out.append(obj)
        tips[tag]=[tip,len(out)]
        return list(reversed(out))

    def _pack_sources(self,g,tips):
        result={}
        for key,doc in g.x['sources'].items():
            # Only immutable digests in the release ledger. Prior readable spans are
            # detached on loss of rights. Separate chain to prevent nested duplication.
            old=doc['past']
            tag='prior:'+key;previous=tips.get('before:'+key)
            changed=previous is not None and len(old)>0 and previous!=old[0]['rev']
            past=self._push(tips,tag,old,reset=changed or not old)
            tips['before:'+key]=old[0]['rev'] if old else None
            # JSON canonical ordering is not insertion ordering. Store only additions
            # to the immutable version ledger, recover by key rather than offset.
            pre=tips.get('ledger:'+key,{})
            line=pre.get('root')
            for k,v in doc['lineage'].items():
                if k not in pre.get('seen',{}):line=self.v._add([line,[k,v]])
            tips['ledger:'+key]=dict(root=line,seen=dict(doc['lineage']))
            now={k:v for k,v in doc.items() if k not in ('lineage','past')}
            result[key]=self.v._add(dict(now=now,past=past,lineage=line))
        return result

    def _unpack_sources(self,g,heads):
        sources={}
        for key,h in heads.items():
            item=self.v._read(h);d=item['now']
            d['past']=self._unroll(g._tails52,'prior:'+key,item['past'])
            g._tails52['before:'+key]=d['past'][0]['rev'] if d['past'] else None
            d['lineage']=dict(self._unroll({},'ledger',item['lineage']))
            g._tails52['ledger:'+key]=dict(root=item['lineage'],seen=dict(d['lineage']))
            sources[key]=d
        return sources

    def commit(self,g):
        require(type(g) is G52 and g._serial==self.tip,'stale writer or wrong branch')
        before=self.v.tip
        self.db.execute('BEGIN IMMEDIATE')
        try:
            require(self._head()==self.tip,'another writer')
            stamps=(self.db.total_changes,self.db.execute('PRAGMA data_version').fetchone()[0])
            # Only G5.1 state enters the original codec, whose class guard is exact.
            base=G51.__new__(G51);base.__dict__=g.__dict__.copy()
            tips=g._tails52.copy()
            base.attempts=[];base._review14=[]
            head=self.v.commit(base)
            history=self._push(tips,'attempts',g.attempts)
            filelog=self._push(tips,'filelog',g._review14)
            # Per-source and per-claim pointers avoid serializing unchanged bodies.
            ext={}
            for k,x in g.x.items():
                if k=='sources':ext[k]={'sources':self._pack_sources(g,tips)}
                elif isinstance(x,dict):
                    ext[k]={'dict':{n:self.v._add(o) for n,o in x.items()}}
                elif isinstance(x,list):ext[k]={'chain':self._push(tips,k,x)}
                else:ext[k]={'value':x}
            root=self.v._add(dict(version=VERSION,base=head,prev=self.tip,parts=ext,attempts=history,filelog=filelog))
            self.db.execute('INSERT OR REPLACE INTO anchor(id,root) VALUES(1,?)',(root,))
            self.db.execute('COMMIT')
        except BaseException:
            if self.db.in_transaction:self.db.execute('ROLLBACK')
            self.v.tip=before
            raise
        for name in ('_saved_rows','_proof_ids','_tip'):
            setattr(g,name,getattr(base,name))
        # All writes in this transaction insert new immutable blobs or update
        # the separate anchor. A local append must not cold-start every previously
        # verified body. Never skip a check on an intervening edit/other connection.
        cache=g._bytes14
        if isinstance(cache,DiskBodies) and cache.pool is self.v.pool and hasattr(cache,'stamps'):
            now=(self.db.total_changes,stamps[1])
            cache.stamps={h:now for h,token in cache.stamps.items() if token==stamps}
        self.tip=g._serial=root;g._tails52=tips
        return root

    def restore(self,head=None,*,audit=False):
        head=head or self.tip
        require(head and self.tip==self._head(),'empty store or drift')
        rec=self.v._read(head)
        require(rec['version']==VERSION,'different format')
        if audit:
            for k in self.v.pool:self.v.pool[k]
        base=self.v.restore(rec['base'],audit=audit)
        if audit:base._check_catalog()
        g=G52()
        g.__dict__.update(base.__dict__)
        g._bytes14=DiskBodies(self.v.pool,base._bytes14.ids)
        g.attempts=self._unroll(g._tails52,'attempts',rec['attempts'])
        g._review14=self._unroll(g._tails52,'filelog',rec['filelog'])
        ext={}
        for k,r in rec['parts'].items():
            if 'dict' in r:ext[k]={n:self.v._read(o) for n,o in r['dict'].items()}
            elif 'chain' in r:ext[k]=self._unroll(g._tails52,k,r['chain'])
            elif 'sources' in r:ext[k]=self._unpack_sources(g,r['sources'])
            else:ext[k]=r['value']
        g.attach52(ext);g._serial=head
        return g

