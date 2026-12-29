"""No input, network, model or client changes. Same records, same material, same verification."""
import sys,time,hashlib,statistics,json,sqlite3,os,tempfile,gc,unittest.mock as mock,importlib.util
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import gate2
from g52 import G52,fp,require
from vault52 import Vault52,BlobMap,sha
class Memo(BlobMap):
    """One read transaction, bounded raw content. Hash every object on disk including unreachable records."""
    def __contains__(self,k):
        held=getattr(self,'_held',None)
        if held is not None and k in held:return True
        return super().__contains__(k)
    def __getitem__(self,k):
        held=getattr(self,'_held',None)
        if held is not None and k in held:
            self.stats['same_transaction_hits']+=1
            return held[k]
        return super().__getitem__(k)
    def __iter__(self):
        if getattr(self,'_held',None) is None:
            yield from super().__iter__()
            return
        room=524288
        for h,b in self.db.execute('SELECT h,body FROM blobs'):
            require(sha(b)==h,'corrupt blob')
            self.stats.update(blob_reads=1,bytes_read=len(b))
            if len(b)<=room and len(self._held)<1024:
                self._held[h]=b
                room-=len(b)
            yield h
        self.stats['high_water']=max(self.stats['high_water'],524288-room)

class Trial(Vault52):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        self.v.pool=Memo(self.db,self.stats)
    def restore(self,head=None,*,audit=False):
        if not audit:return super().restore(head,audit=audit)
        self.db.execute('BEGIN')
        self.v.pool._held={}
        try:
            return super().restore(head,audit=True)
        finally:
            self.v.pool._held=None
            self.db.execute('ROLLBACK')
def exercise():
    old=G52(scope='unit');ans=[]
    with tempfile.TemporaryDirectory() as d:
        loc=Path(d).resolve()/'cache.db'
        with Trial(loc) as v:
            for i in range(3):
                old.publish('chapter.txt',i+1,'day '+str(i))
                root=v.commit(old)
            v.v._add('never used')
            old.publish('appendix.md',1,'x'*608000)
            root=v.commit(old)
            ver=v.restore(root,audit=True)
            assert old.x==ver.x and ver.locate('chapter.txt')['text']=='day 2'
            assert v.v.pool._held is None and v.stats['high_water']<=524288
            ans.append('large')
            for text in ('day 0','day 2','never used','x'*608000):
                k=fp(text);saved=v.v.pool[k]
                with sqlite3.connect(loc) as other:other.execute('UPDATE blobs SET body=? WHERE h=?',(b'null',k))
                try:v.restore(root,audit=True)
                except ValueError:pass
                else:raise AssertionError('missed damaged blob')
                assert v.v.pool._held is None and not v.db.in_transaction
                v.db.execute('UPDATE blobs SET body=? WHERE h=?',(saved,k))
                assert v.restore(root,audit=True).x==old.x
                ans.append('damage-and-recover')
    return ans
def once(typ,case):
    timing=[]
    class Watch(typ):
        def restore(self,*a,**kw):
            begin=time.perf_counter_ns()
            out=super().restore(*a,**kw)
            if kw.get('audit'):timing.append(time.perf_counter_ns()-begin)
            return out
    with mock.patch.object(gate2,'Vault52',Watch):
        r=gate2.replay(case)
    m=r['metrics']
    return dict(answers=fp(r['rows']),total=m['total_ns'],audit=sum(timing),**m['store'])
def check(runs):
    med=statistics.median
    assert len(runs)==7
    summary={}
    for series in ('control','trial'):
        s={}
        for key in ('blob_reads','bytes_read','total','audit'):
            s[key]=med(sum(v[key] for v in row[series].values()) for row in runs)
        for case in ('run1_d','run2_d'):
            s[case]=med(row[series][case]['total'] for row in runs)
        summary[series]=s
    for w in runs:
        for k,a in w['control'].items():
            b=w['trial'][k]
            assert all(a[x]==b[x] for x in ('answers','writes','bytes_written')) and b['high_water']<=524288 and b['same_transaction_hits']>0
    ratios={k:round(summary['trial'][k]/v,6) for k,v in summary['control'].items()}
    use=ratios['bytes_read']<=.8 and ratios['total']<=.95 and all(ratios[k]<=1. for k in ('run1_d','run2_d'))
    return dict(values=summary,ratios=ratios,admit=use)
if __name__=='__main__':
    assert __debug__
    challenges=exercise()
    runs=[]
    for i in range(7):
        info={}
        cases=['run1_d','run2_d']
        if i%2:cases.reverse()
        kinds=[('control',Vault52),('trial',Trial)]
        if i%2:kinds.reverse()
        for label,mode in kinds:
            gc.collect()
            info[label]={k:once(mode,k) for k in cases}
        runs.append(info)
    print(json.dumps(dict(contact_model=False,checks=challenges,comparison=check(runs),raw=runs),indent=1))

