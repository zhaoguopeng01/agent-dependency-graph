from decision6 import *
def combine(n):
    rows=sum((finish(j)['rows'] for j in range(1,n+1)),[])
    new={x['request']:x for x in rows if x['origin']=='new'}
    def roll(part):
        return dict(n=len(part),passed=sum(x['passed'] for x in part),strict=sum(x['strict'] for x in part),
                   **{k:sum(x[k] for x in part) for k in ('input','output','count','retries')},
                    wall=round(sum(x['wall'] for x in part),3))
    def group(k):
        return {a:roll([row for row in rows if row['arm']==a and row['k'] in k]) for a in ['G5','P','G']}
    assert not list(F.rglob('unresolved.json'))
    ids=[z['bill']['thread'] for ks in BATCH[:n] for k in ks for z in read(F/str(k)/'results.json')['unique'].values()]
    assert len(ids)==len(set(ids))
    return dict(batches=n,spent=roll(list(new.values())),all=group(sum(BATCH[:n],())),local=group(REAL),part=[group(ks) for ks in BATCH[:n]])
if __name__=='__main__':
    b=combine(int(sys.argv[1]));put(ROOT/'budget.json',b)
    print(b['spent'],b['local'])
