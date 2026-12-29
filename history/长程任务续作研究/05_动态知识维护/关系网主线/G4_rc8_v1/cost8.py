"""Same-input local diagnostic. Both paths retain the inherited AB graph and provenance.
No R/H/G or agent evaluation. All costs are host CPU and wall time, milliseconds.
"""
from observe8 import Observations,register,PROJECT,DATES
from release8 import Releases,deliver,blank
from adapt_air import rows
from maintain8 import *
from codec8 import tokens
from statistics import median
import tempfile,json,time
from hashlib import sha256

class Lazy(UseNet):
    def __init__(self,g):
        super().__init__(g.project,g.bank,g.policy)
    def commit(self):
        try:
            for k,r in self._edits.items():
                if any(self.bank.docs[s]['at']>self._time for s in r['sources']):raise ValueError('future')
                if k[1].startswith(PREFIX):raise ValueError('reserved')
            return Network.commit(self)
        except Exception:
            if self._open:self.abort()
            raise
    def card(self,key,through=None):
        r=self.record(key) if through is None else self.at(key,through)
        return view(r)+list(self.policy(key,r)) if r else None
def timing():
    return time.process_time_ns(),time.perf_counter_ns()
def measure(kind,lazy):
    t=timing()
    log=CommitLog();c=Counter();meta=[];h=sha256()
    def tally(stage,since):
        for unit,l,r in zip(['cpu','wall'],since,timing()):c[stage+'_'+unit]+=(r-l)/1e6
    with tempfile.TemporaryDirectory() as path:
        dest=Path(path)
        def submit(branch,date,packet,files):
            s=timing()
            for k,v in files.items():(dest/k).write_bytes(v)
            assert log.accept(branch,date,packet,dest,files)
            meta.append((packet['sha'],packet['tokens']))
            tally('output',s)
        if kind=='E':
            a=Observations()
            if lazy:a.net={p:Lazy(n) for p,n in a.net.items()}
            docs=json.loads((ROOT.parents[1]/'E_有效性维护_v1/data/asof.json').read_bytes())
            i=0;tally('load',t)
            for n,end in enumerate(DATES[1:],1):
                s=timing()
                while i<len(docs) and docs[i]['utc']<end:
                    a.ingest(docs[i]);i+=1
                tally('maintain',s)
                for p in PROJECT:
                    s=timing()
                    packet=a.handover(p,a.targets[p],end)
                    regs,notes=register(packet,n)
                    files={'register.json':fmt(regs).encode(),'notes.txt':'\n'.join(notes).encode()}
                    tally('query',s)
                    submit(p,end,packet,files)
                a.targets.clear()
            nets=list(a.net.values())
        else:
            a=Releases()
            if lazy:a.net=Lazy(a.net)
            actual=blank();mails=list(rows());itr=a.receive(mails);tally('load',t)
            while True:
                s=timing()
                e=next(itr,None)
                if e is None:tally('maintain',s);break
                a.step(e)
                tally('maintain',s)
                s=timing()
                packet=a.packet(e)
                deliver(packet,actual)
                files={k+'.json':fmt(v).encode() for k,v in actual.items()}
                tally('query',s)
                submit('air',e['id'],packet,files)
            nets=[a.net]
    tally('total',t)
    truth=json.loads((ROOT/'results'/(kind+'.json')).read_bytes())
    assert meta==[(x['sha'],x['tokens']) for x in truth['packages']] and log.history==truth['files']
    assert all(n.links_at(len(n.trace))==n.links for n in nets)
    return (dict(trace_bytes=sum(len(fmt(n.trace).encode()) for n in nets),packets=len(meta),
                 tokens=sum(t for _,t in meta),max_tokens=max(t for _,t in meta),
                 file_bytes=sum(sum(item.get('bytes',item.get('files_bytes')).values()) for item in truth['packages']),
                 packet_output_sha=sha(fmt([meta,log.history]))),{k:round(v,3) for k,v in c.items()})

def check(x):
    for name,methods in x.items():
        assert methods['incremental']['data']['packet_output_sha']==methods['at_query']['data']['packet_output_sha']
        for strategy,z in methods.items():
            assert len(z['raw'])==6
            assert z['median_ms']=={k:round(median(r[k] for r in z['raw']),3) for k in z['raw'][0]}
            for row in z['raw']:
                for unit in ('cpu','wall'):
                    assert row['total_'+unit]+0.01>=sum(row[w+'_'+unit] for w in ('load','maintain','query','output'))
            if strategy=='incremental':
                assert z['data']['trace_bytes']==json.loads((ROOT/'results'/(name+'.json')).read_bytes())['bytes_trace']
def run():
    out={}
    for name in ('E','Air'):
        arms=['incremental','at_query']
        samples={k:dict(raw=[]) for k in arms}
        for i in range(7):
            for arm in arms if i%2==1 else arms[::-1]:
                info,elapsed=measure(name,arm=='at_query')
                if not i:samples[arm]['data']=info
                else:
                    assert samples[arm]['data']==info
                    samples[arm]['raw'].append(elapsed)
        for arm,z in samples.items():
            z['median_ms']={k:round(median(r[k] for r in z['raw']),3) for k in z['raw'][0]}
            print(name,arm,z['data'],z['median_ms'],flush=True)
        out[name]=samples
    check(out)
    with (ROOT/'results/cost.json').open('x') as f:f.write(fmt(out)+'\n')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    if sys.argv[1:]==['--record']:run()
    else:
        x=json.loads((ROOT/'results/cost.json').read_bytes())
        check(x)
        for name,methods in x.items():
            sealed=json.loads((ROOT/'results'/(name+'.json')).read_bytes())
            m=[(s['sha'],s['tokens']) for s in sealed['packages']]
            assert methods['incremental']['data']['packet_output_sha']==sha(fmt([m,sealed['files']]))
            assert len(m)==methods['incremental']['data']['packets']
            assert sum(t for h,t in m)==methods['incremental']['data']['tokens']
            assert max(t for h,t in m)==methods['incremental']['data']['max_tokens']
        print('verified costs and output hashes, no retiming')
