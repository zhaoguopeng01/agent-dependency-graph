from gate5 import *
def book(batches):
    data=sum([finish(j)['rows'] for j in range(1,batches+1)],[])
    def roll(items):
        return dict(n=len(items),passed=sum(t['passed'] for t in items),**{k:sum(r[k] for r in items) for k in ('input','output','count','package','retries','selected','removed')},
                    wall=round(sum(r['wall'] for r in items),4))
    new={r['request']:r for r in data if r['origin']=='new'}
    out=dict(n=batches,spent=roll(list(new.values())),as_run={},by_batch=[])
    for a in 'CG':
        group=[r for r in data if r['arm']==a]
        out['as_run'][a]=dict(total=roll(group),fresh=roll([r for r in group if r['origin']=='new']))
    for batch in BATCH[:batches]:
        out['by_batch'].append({a:roll([r for r in data if r['arm']==a and r['k'] in batch]) for a in 'CG'})
    assert not list(FOLDER.rglob('unresolved.json'))
    threads=[u['bill']['thread'] for batch in BATCH[:batches] for k in batch for u in read(path(k))['unique'].values()]
    assert len(set(threads))==len(threads)
    return out
if __name__=='__main__':
    q=book(int(sys.argv[1]));print(fmt(q));put(HERE/'budget.json',q)
