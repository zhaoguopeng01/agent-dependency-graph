"""Post hoc controls. New calls only for request hashes absent from the primary protocol."""
from dispatch3 import *
from cards3 import review_output
from score3 import mark
import notice3
def reader_for(k):return reader if k=='e'else notice3
def subst(k):return ('a','b')if k=='e'else ('c',)
def base(k):
    return [(tag,q)for tag in subst(k)for q in g.read(BASE/('03'+tag+'.read.json'))['config']['jobs']]
def extra_plan(k,init=False):
    sealed();assert k in ('e','f')
    X=whole();Y=dfolder(k);m=reader_for(k);jobs=[];data={};new=[];meta={};support={};proof=[];locked=[]
    arm='Discuss' if k=='e'else 'Diverse'
    previous={q['sha']:q for tag,q in base(k)}
    if k=='e':
        locked.append(B3/'diagnosis/minimal_all.csv')
        cases=[(r['window'],r['event'],r['prior'].split(),int(r['pack']))for r in readcsv(locked[0])if r['arm']==arm and int(r['live'])]
        assert len(cases)==51
    else:
        locked.append(ROOT/'audit/light_challenge/diverse.csv')
        cases=[('c',r['decision'],r['prior'].split(),int(r['tokens']))for r in readcsv(locked[0])]
        assert len(cases)==44
    for tag,event,seq,length in cases:
        folder=dfolder(tag);z=g.read(folder/'tasks.json')[event];valid=g.read(folder/'support.json').get(event,[])
        assert all(X[y]['ts']<X[event]['ts'] and X[y]['project']==X[event]['project']for y in seq)
        assert len(set(seq))==len(seq)
        p=packet(X[event],[X[i]for i in seq]);size=t.count(p)
        assert size==length<=PACK
        sent=bool(z['batch']);stamp=m.fingerprint(p);code=h(('x3/'+stamp).encode())[:10].upper()
        reusable=stamp in previous
        if reusable:
            ri=previous[stamp];assert ri['event']==event and seq==ri['prior'];code=ri['code']
        proof.append(dict(window=tag,decision=event,method=arm,level=z['core'],live=int(sent),prior=' '.join(seq),packet=size,
                 hit=int(any(set(u)<=set(seq)for u in valid))if valid else '',reused=int(reusable),code=code if sent else '',sha=stamp))
        if not sent:continue
        meta[event]=z
        if valid:support[event]=valid
        if reusable:continue
        assert stamp not in data;data[stamp]=p
        jobs.append(dict(phase=1,event=event,method=arm,sha=stamp,packet=size,prior=seq,code=code,source='new',receipt=str((Y/'sol'/event/arm).relative_to(ROOT))))
    assert len(meta)==(51 if k=='e'else 23)
    if k=='e':assert len(jobs)==5
    jobs.sort(key=lambda q:q['code'])
    record(Y/'tasks.json',meta);record(Y/'support.json',support);save_csv(Y/'routes.csv',proof)
    locked.extend([Y/'tasks.json',Y/'routes.csv',Y/'support.json',BASE/'03_补充诊断.md',Path(__file__),Path(m.__file__),ROOT/'dispatch3.py'])
    for tag in subst(k):locked.append(BASE/f'03{tag}.read.json')
    cfg=dict(files={str(x.relative_to(ROOT)):sha(x)for x in locked},model=t.ident(),limits=[t.BUD,t.PACK,t.OUT],jobs=jobs)
    seal=BASE/f'03{k}.read.json'
    if init:record(seal,dict(config=cfg,utc=utc()))
    assert g.read(seal)['config']==cfg
    print(k,'items',len(meta),'new',len(data),'pack',sum(q['packet']for q in jobs),'support',sum(r['hit']or 0 for r in proof),'overall',sum(r['packet']for r in proof),flush=True)
    return jobs,data
def run(k,op):
    jobs,data=extra_plan(k,op=='prepare')
    if op=='prepare':return
    module=reader_for(k)
    def one(q,live):
        result=module.reviewable(ROOT/q['receipt'],data[q['sha']],live)
        assert result['req']==q['sha']and result['packet']==q['packet'] and result['usage']['stop']=='stop'and not result['over']
        if live:print('done',k,q['event'],result['total'],flush=True)
        return result
    if op=='run':
        if k=='f':assert (BASE/'03e_检查1.md').exists()
        g.install()
        with ThreadPoolExecutor(max_workers=2)as pool:
            for _ in pool.map(lambda j:one(j,True),jobs):pass
    real=[one(q,False)for q in jobs]
    assert len({x['usage']['thread']for x in real})==len(jobs)
    record(dfolder(k)/'qa1.json',dict(lock=sha(BASE/f'03{k}.read.json'),spent=dict(actual=sum(z['total']for z in real),real=len(real)),
        observations=[dict(code=q['code'],obs=sha(ROOT/q['receipt']/'observed.json')) for q in jobs]))
    review_output(k,1)
def evaluate(k):
    ratings=mark(k,1,True)
    Y=dfolder(k)
    src={q['code']:q for tag,q in base(k)}
    src.update({q['code']:q for q in g.read(BASE/f'03{k}.read.json')['config']['jobs']})
    selected=readcsv(Y/'routes.csv');detail=[];counts=Counter()
    for tag in subst(k):
        folder=dfolder(tag);old=readcsv(folder/'graded.csv')
        table={r['code']:r for r in old}
        ref='Sparse'if k=='e'else 'R'
        control={r['decision']:r for r in old if r['method']==ref}
        for row in selected:
            if row['window']!=tag or row['live']=='0':continue
            d=row['decision'];code=row['code'];q=src[code];assert q['sha']==row['sha']
            v=table[code]if row['reused']=='1'else ratings[code]
            obs=g.read(ROOT/q['receipt']/'observed.json');assert obs['req']==row['sha'] and not obs['over']
            if v['grade']=='pass':assert not obs['unknown']and not obs['no_result']
            counts[tag]+=obs['total']
            detail.append(dict(window=tag,decision=d,code=code,section=control[d]['section'],reused=row['reused'],grade=v['grade'],
               method=row['method'],reference=ref,reference_grade=control[d]['grade'],cost=obs['total'],base_cost=control[d]['cost'],ok=int(v['grade']=='pass'),
               change=int(v['grade']=='pass')-int(control[d]['ok']),bill_input=obs['usage']['input'],bill_output=obs['usage']['output']))
    assert len(detail)==(51 if k=='e'else 23)
    save_csv(Y/'paired.csv',detail)
    for tag in subst(k):
        z=[r for r in detail if r['window']==tag];print(k,tag,counts[tag],len(z),sum(y['ok']for y in z),[(y['decision'],y['change'])for y in z if y['change']])
if __name__=='__main__':
    k,op=sys.argv[1:]
    if op=='grade':evaluate(k)
    else:assert op in ('prepare','run','verify');run(k,op)
