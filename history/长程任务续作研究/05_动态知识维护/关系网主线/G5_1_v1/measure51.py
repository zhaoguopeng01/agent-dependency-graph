"""Stage timing on historical data, lock candidate implementation before measurement."""
import gc,sys,platform
from statistics import median
from cohort51 import *
MODES=['G5','portable','delta','audit','journal','content']
REPEATS=6

def summarize(raw):
    groups={}
    for project,codes in [('software',PKG),('meetings',CONF)]:
        summary={}
        for m in MODES:
            rows=[]
            for rep in raw:
                rec={}
                for i,u in enumerate(['cpu','wall']):
                    read=sum(rep[c]['input'][i] for c in codes)
                    rec[u+'_input']=read
                    for key in ['work','save','restore','readout']:
                        rec[u+'_'+key]=sum(x[key][i] for c in codes for x in rep[c][m])
                    rec[u+'_net']=sum(rec[u+'_'+k] for k in ('work','save','restore','readout'))
                    rec[u+'_all']=read+rec[u+'_net']
                rec.update(stored=sum(rep[c][m][-1]['stored'] for c in codes),
                           writes=sum(x['bytes'] for c in codes for x in rep[c][m]),
                           runs=sum(x['runs'] for c in codes for x in rep[c][m]))
                rows.append(rec)
            summary[m]={k:median(r[k] for r in rows) for k in rows[0]}
        groups[project]=summary
    return groups
def measure():
    raw=[]
    for i in range(REPEATS):
        batch={}
        for c in (PKG+CONF if not i%2 else (PKG+CONF)[::-1]):
            st=clock();frames=list(inputs(c));rec={'input':lapse(st)}
            for mode in MODES[i:]+MODES[:i]:
                gc.collect()
                rec[mode]=run(c,frames,mode,True)
            assert len({tuple(x['digest'] for x in rec[m]) for m in MODES})==1
            batch[c]=rec
        raw.append(batch)
        print('round',i+1,flush=True)
    return dict(raw=raw,summary=summarize(raw),platform=platform.platform(),python=sys.version)
if __name__=='__main__':
    v=measure()
    for k,info in v['summary'].items():
        for m,r in info.items():
            print(k,m,*(round(r['cpu_'+x],2) for x in ['work','save','restore','readout','net','all']),int(r['writes']),int(r['stored']))
    save('timing.json',v)
