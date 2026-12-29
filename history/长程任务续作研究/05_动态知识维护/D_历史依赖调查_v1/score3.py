"""Grades come from two reader tables plus recorded rulings. No answer may borrow an unseen source."""
from cards3 import *
import csv
OPTIONS=('pass','hold','defer','omit','wrong')
def tsv(path):
    return list(csv.DictReader(path.open(encoding='utf-8-sig'),delimiter='\t'))
def grades(trial,n,name):
    path=blind(trial)/f'{name}{n}.tsv'
    z=tsv(path);keys={x['code']:x['decision']for x in g.read(blind(trial)/f'set{n}.json')}
    if not keys:assert not path.is_file();return {}
    assert list(z[0])==['code','decision','grade','flag','reason']
    assert len(z)==len(keys)and {r['code']:r['decision']for r in z}==keys
    assert all(r['grade']in OPTIONS and r['flag']in ('0','1') and r['reason']for r in z)
    return {r['code']:r for r in z}
def mark(trial,n,required=False):
    readers=[grades(trial,n,reader)for reader in ('one','two')]
    folder=dfolder(trial)
    path=blind(trial)/'rulings.tsv'
    final=tsv(path)if path.is_file()else []
    rulings={r['code']:r for r in final};assert len(rulings)==len(final)
    ratings={}
    if readers[0]:
        for t0 in readcsv(folder/f'checks{n}.csv'):
            code=t0['code'];a,b=[r[code]for r in readers]
            unresolved=(a['grade']!=b['grade']or '1'in(a['flag'],b['flag'])or t0['no_result']=='True'or t0['unknown']or t0['over']=='True'or (a['grade']=='pass'and (t0['cited']=='False'or t0['exact']=='0'or t0['unmatched'])))
            if unresolved and code not in rulings:
                print('CHECK',code,t0['decision'],a['grade'],b['grade'],a['flag']+b['flag'],t0['cited'],t0['exact'],t0['unknown'])
                if required:raise ValueError(('unresolved',code))
            v=rulings.get(code,{})
            if v:assert v['event']==t0['decision']and v['grade']in OPTIONS and v['reason']
            grade=v.get('grade',a['grade'])
            if grade=='pass'and required:
                assert not t0['unknown']and t0['no_result']=='False'and t0['over']=='False'
            ratings[code]=dict(grade=grade,reader1=a['grade'],reader2=b['grade'],ruling=v.get('reason',''))
    assert set(ratings)==set(readers[0])
    print(trial,n,len(ratings),Counter(r['grade']for r in ratings.values()),'agree',sum(y['reader1']==y['reader2']for y in ratings.values()))
    return ratings
def final(trial):
    folder=dfolder(trial);cfg=g.read(folder/'tasks.json')
    jobs=rows(trial);new={};prev={}
    last=max(j['phase']for j in jobs)
    for n in range(1,last+1):
        new.update(mark(trial,n,True))
        if n<last:assert (BASE/f'03{trial}_检查{n}.md').exists()
    if trial=='a':prev={v['code']:{k:v[k]for k in ('grade','reader1','reader2','ruling')}for v in readcsv(B2/'graded.csv')}
    assert set(new)=={j['code']for j in jobs if j['source']=='new'}
    rp=blind(trial)/'rulings.tsv'
    if rp.is_file():assert {r['code']for r in tsv(rp)}<=set(new)
    ratings={**new,**prev};detail=[];cases={};counts=Counter()
    for q in jobs:
        k=q['event'];m=cfg[k];a=q['method'];v=ratings[q['code']];r=g.read(ROOT/q['receipt']/'observed.json');u=r['usage']
        assert q['sha']==r['req']and r['total']==u['input']+u['output']
        if v['grade']=='pass':assert not r['unknown']and not r['no_result']and not r['over']
        ok=int(v['grade']=='pass');section=m.get('section',dict(previous='gap',earlier='gap',cross='gap',current='control',unknown='sentinel').get(m['core'],'other'))
        entry=dict(phase=q['phase'],code=q['code'],decision=k,project=m['project'],section=section,method=a,source=q['source'],**v,
            ok=ok,cost=r['total'],packet=r['packet'],sent=len(q['prior']),input=u['input'],output=u['output'],cached=u['cached'],reason=u['reason'],retries=u['retries'],wall=u['wall'])
        detail.append(entry);cases.setdefault(k,dict(decision=k,project=m['project'],section=section,scope=m['scope']))[a]=v['grade']
        counts[q['source']]+=entry['cost']
    paid=g.read(folder/f'qa{last}.json')['spent']
    assert paid['actual']==counts['new'] and paid['real']==len(new)
    sections=sorted(set(r['section']for r in detail))+['all']
    methods=sorted(set(r['method']for r in detail))
    cost=[]
    for section in sections:
        for a in methods:
            z=[r for r in detail if r['method']==a and (section=='all'or section==r['section'])]
            if not z:continue
            fields=['cost','packet','sent','input','output','cached','reason','retries','wall']
            c=dict(section=section,method=a,n=len(z),**{f:sum(r['grade']==f for r in z)for f in OPTIONS},**{f:round(sum(r[f]for r in z),4)for f in fields})
            cost.append(c)
            print(section,a,len(z),c['pass'],c['cost'])
    paired=[{**v,**{m:v.get(m,'')for m in methods}}for k,v in sorted(cases.items())]
    save_csv(folder/'graded.csv',detail);save_csv(folder/'cost.csv',cost);save_csv(folder/'pair.csv',paired)
    info=dict(events=len(paired),rows=len(detail),real=len(new),new_tokens=counts['new'],old_equiv=counts['old'],shared_equiv=counts['shared'],
       retries=sum(r['retries']for r in detail if r['source']=='new'),actual_time=round(sum(r['wall']for r in detail if r['source']=='new'),4),
       agreement=sum(y['reader1']==y['reader2']for y in new.values()),binary=sum((y['reader1']=='pass')==(y['reader2']=='pass')for y in new.values()))
    record(folder/'totals.json',info);print(info)
if __name__=='__main__':
    if sys.argv[2]=='final':final(sys.argv[1])
    else:mark(sys.argv[1],int(sys.argv[2]),'--strict'in sys.argv)
