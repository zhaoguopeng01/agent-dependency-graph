"""Adjudication input and independent chronological replay for changed duty."""
from lookup3 import *
from continue3 import *
from guard1 import sha,readcsv
from survey import save_csv
import csv,itertools,time
C=B3/'c';SRC0=ROOT/'audit/maven3';LOCK=ROOT/'protocols/03c.evidence.json'
def build():
    sealed()
    X=whole()
    for line in (SRC0/'before.sha256').read_text().splitlines():
        digest,name=line.split();assert sha(SRC0/name)==digest
    rr=list(csv.DictReader((SRC0/'before.tsv').open(),delimiter='\t'))
    assert len(rr)==44
    cfg={};labels={};taken=set();seed=set()
    for period in ('Q1','MJJ'):
        subset=[r for r in rr if r['period']==period]
        cur=sorted((r for r in subset if r['level']=='当件' and r['decision']!='M144388' and r['notice']=='通过'),key=lambda r:h(('notice-check/'+r['start']).encode()))[:2]
        assert len(cur)==2
        taken.update(r['decision']for r in cur)
        seed.add(cur[0]['decision'])
        for group in (['开票','同轮'],['跨轮']):seed.add(next(r['decision']for r in subset if r['level']in group))
    for r in rr:
        k=r['decision'];a=r['start']
        assert X[k]['ts']==r['cutoff_utc'] and X[k]['ts']>X[a]['ts']
        case=r['level']!='当件'
        audit=r['notice']in ('取消','授权未明')
        n=1 if k in seed else 2 if case else 3 if audit or k in taken else 0
        if case:
            groups=[s.strip().split('/') for s in r['enough_plus'].split(' + ')]
            # One proof per statement. The same item can support multiple statements.
            choices=[list(dict.fromkeys(v))for v in itertools.product(*groups)]
            assert all(X[y]['ts']<X[k]['ts']and X[y]['project']=='maven'for u in choices for y in u)
            labels[k]=choices
            oracle=min(choices,key=lambda seq:(len(seq),packsize(X[k],[X[j]for j in seq]),seq))
        else:oracle=[]
        cfg[k]=dict(project='maven',start=a,scope=r['target'],period=r['period'],batch=n,oracle=oracle,
            arms=['C','B','Text','H','K','R','O'],section='sentinel'if k=='M144388'else 'control'if not case else 'cross'if r['level']=='跨轮'else 'within',
            core='current' if not case else 'cross' if r['level']=='跨轮'else 'previous',level=r['level'],narrow=r['narrow'])
    assert len(labels)==16 and len(cfg)==44 and sum(bool(v['batch'])for v in cfg.values())==23
    record(C/'tasks.json',cfg);record(C/'support.json',labels)
    pins=[SRC0/'before.tsv',SRC0/'before.py',C/'tasks.json',C/'support.json',ROOT/'lookup3.py',ROOT/'notice3.py',Path(__file__),ROOT/'protocols/03_时段与岗位.md',ROOT/'protocols/03c_行动验收.md',ROOT/'protocols/03b.evidence.json']
    frozen={str(x.relative_to(ROOT)):sha(x)for x in pins}
    if not LOCK.exists():record(LOCK,dict(utc=utc(),files=frozen))
    assert g.read(LOCK)['files']==frozen
    print('locked',Counter(m['batch']for m in cfg.values()),[(k,m['section'])for k,m in cfg.items()if m['batch']in (1,3)],flush=True)
    return cfg,labels
def check():
    cfg,labels=build();allrows=[];scopes=[];packets={};start=time.monotonic()
    for k,marked,meth in forward(series('maven'),set(cfg)):
        v=cfg[k];scopes.append(dict(event=k,expected=v['start'],**marked));packets[k]=meth
        for arm,pkt in meth.items():
            seq=pkt['sent'];proof=labels.get(k,[])
            allrows.append(dict(decision=k,method=arm,period=v['period'],level=v['level'],live=int(bool(v['batch'])),prior=' '.join(seq),
                tokens=pkt['tokens'],extra=pkt['tokens']-meth['C']['tokens'],skipped=pkt['skipped'],n=len(seq),
                contains_start=int(v['start']in seq),hit=int(any(set(z)<=set(seq) for z in proof))if proof else ''))
    assert len(scopes)==len(cfg)
    save_csv(C/'routes.csv',allrows);save_csv(C/'lookups.csv',scopes);record(C/'routes.json',packets)
    agg=[]
    for a in meth:
        ss=[r for r in allrows if r['method']==a]
        rec=dict(method=a,needed=len(labels),hits=sum(y['hit']or 0 for y in ss),extra=sum(y['extra']for y in ss),on_current=sum(y['extra']for y in ss if y['level']=='当件'),
            total=sum(y['tokens']for y in ss),n=sum(y['n']for y in ss),same_h=sum(packets[k]['H']['sent']==packets[k][a]['sent']for k in cfg),
            cross=' '.join(c['decision']for c in ss if c['level']=='跨轮'and c['hit']),missed=' '.join(y['decision']for y in ss if y['hit']==0))
        agg.append(rec);print(a,rec['hits'],rec['total'],rec['same_h'],rec['missed'])
    save_csv(C/'retrieval.csv',agg)
    if not(C/'clock.json').exists():record(C/'clock.json',dict(seconds=round(time.monotonic()-start,4)))
if __name__=='__main__':(build if 'freeze'in sys.argv else check)()
