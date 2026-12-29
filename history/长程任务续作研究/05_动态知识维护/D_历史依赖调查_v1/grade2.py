"""Combine independent anonymized readings and deterministic source/manifest checks."""
from blind2 import *
from collections import defaultdict,Counter
def assign_reader(n,name):
    file=BLIND/f'{name}{n}.tsv'
    z=list(csv.DictReader(file.open(encoding='utf-8-sig'),delimiter='\t'))
    assert list(z[0])==['code','decision','grade','flag','reason']
    out={r['code']:r for r in z};expected={r['code']:r['decision']for r in g.read(BLIND/f'set{n}.json')}
    assert len(z)==len(out) and {k:r['decision']for k,r in out.items()}==expected
    assert all(r['grade']in ['pass','omit','hold','defer','wrong']and r['flag']in ('0','1')and r['reason']for r in z)
    return out
def votes(n):
    x=assign_reader(n,'one');y=assign_reader(n,'two')
    controls={v['code']:v for v in readcsv(B2/f'blind_controls{n}.csv')}
    return [(r,x[r],y[r],controls[r])for r in x]
def flags(n):
    for k,a,b,e in votes(n):
        if a['grade']!=b['grade']or '1'in (a['flag'],b['flag'])or e['unknown'] or e['missing_result']=='True'or (a['grade']=='pass'and(e['cites_support']=='False'or e['exact']=='0')):
            print(k,e['decision'],a['grade'],b['grade'],a['flag']+b['flag'],e['cites_support'],e['exact'])
def finalize(phases=(1,2,3),save=True):
    X=db();config=cases()
    decisions=input_rows('rulings2.tsv')
    rulings={r['code']:r for r in decisions}
    assert len(decisions)==len(rulings)
    blinded={};seen=[];dissent=Counter()
    for n in phases:
        for k,a,b,e in votes(n):
            event=a['decision']
            if a['grade']==b['grade']:dissent['exact']+=1
            if (a['grade']=='pass')==(b['grade']=='pass'):dissent['binary']+=1
            needs=(a['grade']!=b['grade']or '1'in (a['flag'],b['flag'])or e['unknown'] or e['missing_result']=='True'
                           or (a['grade']=='pass'and(e['cites_support']=='False'or e['exact']=='0')))
            if needs:assert k in rulings,(k,a,b)
            if k in rulings:
                r=rulings[k];assert r['event']==event;grade=r['grade'];why=r['reason'];seen.append(k)
            else:grade=a['grade'];why=''
            assert grade in ('hold','pass','wrong','omit','defer')
            if grade=='pass':
                assert not e['unknown']and e['missing_result']=='False' and e['over']=='False'
                assert e['cites_support']!='False' or k in rulings
                if e['exact']=='0':assert k in rulings
            blinded[k]=dict(code=k,decision=event,reader1=a['grade'],reader2=b['grade'],grade=grade,ruling=why)
    if save:assert set(rulings)==set(seen)
    ix={q['sha']:k for k,q in assignments().items()}
    rows=[];tasks={}
    for q in g.read(LOCK2)['spec']['jobs']:
        if q['batch']not in phases:continue
        code=ix[q['sha']];k=q['event'];a=q['arm'];r=config[k]
        signal=g.read(home(assignments()[code])/'observed.json')
        assert signal['req']==q['sha']
        u=signal['usage'];yy=blinded[code];assert yy['decision']==k
        rows.append(dict(batch=r['batch'],project=r['project'],start=r['start'],section=r['core'],method=a,reused=int(q['same']),**yy,
            ok=int(yy['grade']=='pass'),count_sent=len(q['prior']),cost=signal['total'],packet=q['packet'],input=u['input'],output=u['output'],cached=u['cached'],reason=u['reason'],seconds=u['wall'],retries=u['retries']))
        tasks.setdefault(k,{})[a]=rows[-1]
    paired=[]
    for k in sorted(tasks):
        v0=tasks[k];r=config[k]
        paired.append(dict(decision=k,project=r['project'],class_name=r['core'],scope=r['scope'],C=v0['C']['grade'],B=v0['B']['grade'],O=v0['O']['grade'],
            c_bill=v0['C']['cost'],b_bill=v0['B']['cost'],o_bill=v0['O']['cost'],cb=v0['B']['ok']-v0['C']['ok'],co=v0['O']['ok']-v0['C']['ok'],ob=v0['B']['ok']-v0['O']['ok']))
    stats=[]
    for cls in ['gap','control','sentinel','all']:
        for method in ('C','B','O'):
            sel=[r for r in rows if r['method']==method and (cls=='all'or cls==dict(previous='gap',earlier='gap',current='control',unknown='sentinel')[r['section']])]
            if not sel:continue
            stats.append(dict(section=cls,method=method,N=len(sel),**{s:sum(x['grade']==s for x in sel)for s in ('pass','hold','defer','omit','wrong')},
              **{f:sum(x[f] for x in sel)for f in ('cost','packet','input','output','cached','reason','reused','retries')},wall=round(sum(x['seconds']for x in sel),4)))
    unique=[x for x in rows if not x['reused']]
    report=dict(jobs=len(unique),with_reuse=len(rows),agreement=dict(dissent),actual=sum(x['cost']for x in unique),paired=len(paired),
                times=sum(x['seconds']for x in unique),reader_cost=sum(x['input']+x['output']for x in unique),token_identity=t.ident())
    assert report['actual']==g.read(B2/f'qa{max(phases)}.json')['through_tokens']['actual']==report['reader_cost']
    if save:
        save_csv(B2/'graded.csv',rows);save_csv(B2/'pair.csv',paired);save_csv(B2/'cost.csv',stats);record(B2/'total.json',report)
    print(report)
    for r in stats:print(r['section'],r['method'],r['N'],r['pass'],r['cost'])
    return rows,paired,stats
if __name__=='__main__':
    if sys.argv[1]=='final':finalize()
    else:flags(int(sys.argv[1]))
