"""Count recorded calls exactly once, including adjudication and failed paths."""
from inspect_graph import ROOT, original, fixed, read, need, TAGS
from collections import Counter

def totals():
    ledger={k:[] for k in TAGS}
    charges=Counter()
    bykind={}
    queries=[]
    threads=set()
    for base in (original.OUT,fixed.OUT,ROOT/'review'):
        for path in sorted(base.glob('*/cost.json')):
            actual=read(path)
            tag=path.parent.name
            out={'stage':tag,'path':str(path.parent.relative_to(ROOT)), 'ms':actual['local_ms'],
                 'snapshot_bytes':actual['snapshot_bytes'], 'calls':{}}
            queries.append(actual['local_ms']['retrieve'])
            for fp in sorted(path.parent.glob('*/usage.json')):
                kind=fp.parent.name
                data=read(fp)
                need(data['thread'] not in threads and data['retries']==0,fp)
                need(actual['writer' if kind=='write' else kind]==data,fp)
                threads.add(data['thread'])
                group=('build' if tag.endswith('1') else 'update') if kind=='update' else kind
                bill=Counter(input=data['input'],output=data['output'],wall=data['wall'],n=1,
                             tokens=data['input']+data['output'],cached=data['cached'])
                charges.update(bill)
                bykind.setdefault(group,Counter()).update(bill)
                out['calls'][group]=bill
            ledger[tag].append(out)
    need(len(threads)==sum(1 for f in ROOT.glob('*/*/*/usage.json')),'unaccounted usage')
    def lines(x):return dict(x,wall=round(x['wall'],4))
    return dict(calls=lines(charges),roles={k:lines(v)for k,v in bykind.items()},
                local_queries=len(queries),min_ms=min(queries),max_ms=max(queries),
                snapshots=sum(q['snapshot_bytes']for group in ledger.values() for q in group),
                locals={key:round(sum(q['ms'][key]for group in ledger.values() for q in group),4)
                        for key in ('load_and_prepare','update','retrieve','archive')},stages=ledger)

if __name__=='__main__':
    import json
    print(json.dumps(totals(),ensure_ascii=False,indent=2))
