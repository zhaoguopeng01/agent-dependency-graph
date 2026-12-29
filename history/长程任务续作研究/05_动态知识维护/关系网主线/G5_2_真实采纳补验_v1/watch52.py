"""File change observer. The caller grants a dedicated root of released text files.
A private, immutable publisher may additionally pin each revision by a digest map.
Workers never choose roots. The default path needs no queues or named commands.
"""
import os,stat,hashlib,time,json,threading
from copy import copy,deepcopy
from collections import Counter
from pathlib import Path
from g52 import require,fp
def h(b):return hashlib.sha256(b).hexdigest()
def stamp(s):return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_mode,s.st_nlink]
def digest_map(x):return {p:h(v.encode()) for p,v in x.items()}

class FileWatch:
    def __init__(self,path,*,sweep=32,extent=16*1024*1024,excluded=()):
        self.path=Path(path).absolute()
        self.excluded=frozenset(excluded)
        require(all(isinstance(k,str) and Path(k).name==k and k not in ('.','..') for k in self.excluded),'invalid boundary')
        require(self.path==self.path.resolve() and self.path.is_dir(),'unsafe root')
        self.root=stamp(self.path.lstat())[:2];self.interval=sweep;self.extent=extent
        self.generation=None;self.i=0;self.ready=False;self.stats=Counter()
        self.cache={};self.lock=threading.RLock()
    @staticmethod
    def _safe(s):
        require(stat.S_ISREG(s.st_mode) and s.st_nlink==1,'non-regular or linked file')
    def _scan(self):
        require(stamp(self.path.lstat())[:2]==self.root and self.path==self.path.resolve(),'root replaced')
        entries={}
        def fail(e):raise e
        for here,dirs,names,handle in os.fwalk(self.path,follow_symlinks=False,onerror=fail):
            if Path(here)==self.path and self.excluded:
                require(not (self.excluded&set(names)),'reserved directory replaced')
                dirs[:]=[d for d in dirs if d not in self.excluded]
            for leaf in sorted(dirs+names):
                s=os.stat(leaf,dir_fd=handle,follow_symlinks=False);self.stats['stat']+=1
                require(not stat.S_ISLNK(s.st_mode),'link inside root')
                if leaf in dirs:
                    require(stat.S_ISDIR(s.st_mode),'directory changed')
                    continue
                self._safe(s)
                rel=(Path(here)/leaf).relative_to(self.path).as_posix()
                entries[rel]=stamp(s)
        return entries
    def _read(self,key,expected):
        fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            require(stamp(os.fstat(fd))[:2]==self.root,'root substitution')
            for part in Path(key).parts[:-1]:
                sub=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                os.close(fd);fd=sub
            file=os.open(Path(key).name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd)
            with os.fdopen(file,'rb') as f:
                s=os.fstat(file);self._safe(s)
                require(stamp(s)==expected and s.st_size<=self.extent,'unstable or oversized')
                b=f.read(self.extent+1)
                require(len(b)==s.st_size and stamp(os.fstat(file))==expected,'file changed mid-read')
                self.stats.update(body_reads=1,read_bytes=len(b))
                return b
        finally:os.close(fd)

    def _apply(self,g,epoch,removed,changed,batch):
        # Stage the G5.1 mutable pointers only. Old log rows, source indexes and
        # body bytes are immutable. Never hydrate cold bodies for rollback.
        stage=copy(g)
        for k in ('_heads','_log14','_current14','_held14','proofs','links51','unmapped','_ephemeral'):
            setattr(stage,k,copy(getattr(g,k)))
        stage._users=deepcopy(g._users)
        stage._bound14=deepcopy(g._bound14)
        bodies=g._bytes14
        if type(bodies) is dict:stage._bytes14=dict(bodies)
        else:
            stage._bytes14=type(bodies)(bodies.pool,bodies.ids)
            stage._bytes14.cache=dict(bodies.cache)
            if hasattr(bodies,'stamps'):stage._bytes14.stamps=bodies.stamps.copy()
        stage.x={**g.x,'sources':g.x['sources'].copy(),'reviews':deepcopy(g.x['reviews']),'actions':deepcopy(g.x['actions'])}
        protected=deepcopy(g.g.__dict__) if g._bound14 else None
        try:
            for k in removed:stage.publish(k,epoch,None,revoked=True)
            for k,text in changed.items():
                stage.publish(k,epoch,text)
                stage.x['sources'][k]['file_digest']=batch[k][1]
        except BaseException:
            if protected is not None:g.g.__dict__=protected
            raise
        g.__dict__=stage.__dict__
    def sync(self,g,*,release=None,pins=None,force=False):
        with self.lock:
            begin=time.perf_counter_ns();self.ready=False;self.i+=1
            require(not self.excluded,'never filter a release inventory')
            g.x['heads']['invalid_observer']=True
            require((release is None)==(pins is None),'incomplete publication seal')
            old=g.x['heads'].get('observer',{})
            if release is not None:
                require(type(release) is int and release>=old.get('release',0),'publisher rollback')
                if release==old.get('release'):require(fp(pins)==old['pins'],'forked publication')
            else:require(old.get('release') is None,'unsealed switch')
            stats0=self.stats.copy()
            try:
                sweep=force or not self.cache or self.i%self.interval==0
                first=self._scan()
                if pins is not None:require(set(pins)==set(first),'published inventory drift')
                batch={};touched=[];changed={}
                known=old.get('files',{})
                for k,stamp0 in sorted(first.items()):
                    cached=self.cache.get(k)
                    item=g.x['sources'].get(k)
                    coupled=(cached and known.get(k)==cached[1] and item and item['head']==g._heads[item['node']]['version']
                             and item.get('file_digest')==cached[1])
                    if not sweep and coupled and cached[0]==stamp0 and (pins is None or cached[1]==pins[k]):
                        batch[k]=cached;self.stats['metadata_hits']+=1
                        continue
                    body=self._read(k,stamp0);digest=h(body);touched.append(k)
                    if pins is not None:require(pins[k]==digest,'publication bytes do not match')
                    text=body.decode('utf-8')
                    require('\x00' not in text,'not a text source')
                    batch[k]=(stamp0,digest)
                    if digest!=known.get(k) or not item or item.get('file_digest')!=digest:
                        changed[k]=text
                require(first==self._scan(),'unstable enumeration')
                removed=sorted(known.keys()-batch.keys())
                if changed or removed:
                    # All payloads and permissions are validated before publication.
                    epoch=max(g.x['events']+1,old.get('counter',0)+1)
                    self._apply(g,epoch,removed,changed,batch)
                else:epoch=old.get('counter',0)
                now={k:v[1] for k,v in batch.items()}
                g.x['heads']['observer']=dict(counter=epoch,release=release,pins=fp(pins),files=now)
                self.generation=g.x['events'];self.cache=batch;self.ready=True
                g.x['heads'].pop('invalid_observer',None)
                self.stats.update(syncs=1,full_checks=int(sweep),unchanged=int(not (changed or removed)))
                return dict(generation=self.generation,read=touched,changed=sorted(changed),removed=removed,
                            sweep=sweep,meter=dict(self.stats-stats0),
                            elapsed_ns=time.perf_counter_ns()-begin)
            except BaseException:
                self.stats['failed']+=1;self.cache.clear()
                raise
    def verify(self,g):
        g.available52()
        require(self.ready and self.generation==g.x['events'] and g.x['heads']['observer']['files']=={k:v[1] for k,v in self.cache.items()},'observer must be refreshed')
        for name in self.cache:
            d=g.x['sources'][name]
            require(d['head']==g._heads[d['node']]['version'] and d.get('file_digest')==self.cache[name][1],'external change')
        return self.generation

