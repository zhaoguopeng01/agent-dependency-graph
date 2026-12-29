"""Unseen quarter (May-July) + Aug follow-up. No branch on results. Source hashes checked on every replay."""
from corpus import *
DATES=('2025-05','2025-06','2025-07','2025-08')
T0='2025-05-01';T1='2025-08-01';T2='2025-09-01'
B3=OUT/'batch3';STAGE=B3/'new'
def inputs():
    files=['mailrank.py','reader.py','protocols/gate2.json','protocols/03_时段与岗位.md','simple3.py','continue3.py','acquire.py','corpus.py']
    return {n:h((ROOT/n).read_bytes())for n in files}
def sealed(first=False):
    n=ROOT/'protocols/03.lock.json'
    old=json.loads((ROOT/'protocols/gate2.json').read_bytes())
    assert all(h((ROOT/f).read_bytes())==digest for f,digest in old['sha'].items())
    if first:record(n,dict(utc=utc(),files=inputs()))
    assert json.loads(n.read_bytes())['files']==inputs()
def after(p):
    old=load(p)
    add=[x for m in DATES for x in parse(p,SRC/f'{p}_{m}.mbox')]
    full=sorted(old+add,key=lambda y:(y['ts'],y['n']))
    assert full[:len(old)]==old and len(set(x['id']for x in full))==len(full)
    assert all(T0<=x['ts']<T2 for x in add)
    byid={r['mid']:r for r in old};repeats=[]
    for j,r in enumerate(full[len(old):],len(old)):
        prev=[byid[k]for k in r['refs']if k in byid]
        r['parent']=prev[-1]['id'] if prev else ''
        r['thread']=prev[-1]['thread']if prev else r['id']
        r['j']=j;r['root_subj']=title(r['subject'])
        if r['mid']in byid:repeats.append([r['id'],byid[r['mid']]['id']])
        byid[r['mid']]=r
    seq={x['n']for x in add+[old[-1]]}
    days=sorted(set(range(min(seq),max(seq)+1))-seq)
    z=dict(project=p,old=len(old),new=len(add),period=sum(T0<=x['ts']<T1 for x in add),first=min(x['ts']for x in add),
        last=max(x['ts']for x in add),monthly=Counter(x['file']for x in add),gaps=days,duplicate_id=repeats,
        short=[x['id']for x in add if not x['body']],defects=[x['id']for x in add if x['problems']],
        orphan=[x['id']for x in add if x['refs'] and not x['parent']],mode=Counter(x['kind']for x in add),
        votes=sum(T0<=x['ts']<T1 and bool(VOTE.search(x['subject'])) for x in add))
    record(STAGE/(p+'.audit.json'),z)
    freeze(STAGE/(p+'.jsonl'),b''.join((json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n').encode()for x in full[len(old):]))
    print(p,{k:len(v)if isinstance(v,list)else v for k,v in z.items()},flush=True)
@lru_cache(maxsize=4)
def series(p):
    return load(p)+[json.loads(x)for x in (STAGE/(p+'.jsonl')).read_text().splitlines()]
@lru_cache(maxsize=1)
def whole():return {x['id']:x for p in P for x in series(p)}
if __name__=='__main__':
    op=sys.argv[1]
    assert op in ('freeze','acquire','build','verify')
    sealed(op=='freeze')
    if op in ('acquire','verify'):
        with cf.ThreadPoolExecutor(max_workers=2)as pool:
            futures=[pool.submit(one,p,m,op=='acquire')for p in P for m in DATES]
            record(STAGE/'sources.json',[z.result()for z in futures])
    if op in ('build','verify'):
        for p in sys.argv[2:]or P:after(p)
