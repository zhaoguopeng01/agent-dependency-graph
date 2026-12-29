"""Precommitted P1a runner and clean replay. No model, network, or gold input to the evaluators."""
from pathlib import Path
import hashlib, json, sys, datetime, platform, sqlite3
from collections import Counter, defaultdict
from copy import deepcopy
from graph import Graph
from table import Table
from full import Full

root=Path(__file__).parent
def read(name):return json.loads((root/name).read_text())
def dump(name,x):
    with (root/name).open('x') as file:json.dump(x,file,ensure_ascii=False,indent=1)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def clean(row):
    return {k:v for k,v in row.items() if k in ('ask','stage','aud','put','drop','joint','covered')}
def pins():
    files=['cases.json','gold.json','spec.md','make_cases.py','check.py','graph.py','table.py','full.py','protocol.md']
    return dict(sha256={p:sha(root/p) for p in files},python=platform.python_version(),sqlite=sqlite3.sqlite_version)
def validate(cases,gold):
    assert len(cases)==len(gold)==48 and set(gold)=={r['id'] for r in cases}
    pairs=Counter((c['family'],c['pair']) for c in cases)
    assert len(pairs)==24 and set(pairs.values())=={2} and Counter(i for i,j in pairs)=={i:4 for i in range(1,7)}
    for c in cases:
        assert len(c['steps'])==len(gold[c['id']])>=2
        for step,g in zip(c['steps'],gold[c['id']]):
            assert set(step['ask'])==set(g) and len(step['ask'])==len(g)
            assert all(e['action'] in ('GO','HOLD') and bool(e.get('issues'))==(e['action']=='HOLD') for e in g.values())
def agreement(ref,expected):
    return (ref['action']==expected['action'] and ref['value']==expected['value']
        and set(ref['issues'])==set(expected.get('issues',[]))
        and set(expected['evidence'])<=set(ref['sources']+ref['rules']+ref['supports']))
def base(x):
    return (x['value'],x['sources'],x['rules'],x['supports'],sorted(set(x['issues'])-{'shared','incomplete'}))
def run(cases,gold):
    counters=defaultdict(Counter)
    logs=[];err=[]
    for case in cases:
        engines={'G2':Graph(),'B3+':Table(),'FULL':Full()}
        uid=case['id']; previous={}
        for t,raw in enumerate(case['steps'],1):
            event=clean(raw)
            context=event.get('stage','draft'),event.get('aud','public')
            out={};trace={}
            for method,impl in engines.items():
                x,z=impl.step(deepcopy(event))
                out[method]=deepcopy(x)
                trace[method]=deepcopy(z)
            segment='unobservable' if raw.get('boundary') else ('incomplete' if not raw.get('covered',True) else 'closed')
            counter=counters[segment]
            counter['steps']+=1
            for item in event['ask']:
                key=(item,context)
                ref=out['FULL'][item]; expect=gold[uid][t-1][item]
                counter['requests']+=1
                counter[ref['action']]+=1
                if not agreement(ref,expect):err.append([uid,t,item,'authored expected',expect,ref])
                else:counter['author_pass']+=1
                for m in ('G2','B3+'):
                    if ref!=out[m][item]:err.append([uid,t,item,m,ref,out[m][item]])
                    else:counter[m+'_equal']+=1
                    recalced=item in trace[m]['recomputed']
                    changed=key not in previous or previous[key]!=base(ref)
                    if key not in previous:counter[m+'_new']+=1
                    elif changed:counter[m+'_changed']+=1
                    elif recalced:counter[m+'_unchanged_rechecked']+=1
                    else:counter[m+'_unchanged_reused']+=1
                    if changed and not recalced:
                        err.append([uid,t,item,m,'trigger miss'])
                        counter[m+'_miss']+=1
                previous[key]=base(ref)
            logs.append(dict(case=uid,family=case['family'],t=t,segment=segment,out=out,trace=trace))
        if hasattr(engines['B3+'],'db'):engines['B3+'].db.close()
    return json.loads(json.dumps(dict(n=len(cases),stats=counters,errors=err,records=logs)))
def main():
    assert __debug__
    mode,tag=sys.argv[1:3]; path=root/tag
    cases=read('cases.json');gold=read('gold.json');validate(cases,gold)
    if mode=='lock':
        path.mkdir()
        dump(path/'lock.json',dict(utc=now(),pins=pins()))
        print('LOCK',tag,sha(path/'lock.json'));return
    assert read(path/'lock.json')['pins']==pins()
    pilot={f:min(c['pair'] for c in cases if c['family']==f) for f in range(1,7)}
    for batch in (1,2):
        file=path/('batch%d.json'%batch)
        if batch==2:
            assert not read(path/'batch1.json')['errors']
            assert read(path/'first_review.json')['batch_sha']==sha(path/'batch1.json')
        if mode=='replay' or mode==str(batch):
            r=run([c for c in cases if (pilot[c['family']]==c['pair'])==(batch==1)],gold)
            if mode=='replay':
                assert read(file)==r
            else:dump(file,r)
            print(tag,batch,r['n'],r['stats'],'errors',len(r['errors']),r['errors'][:3])
            if r['errors']:raise SystemExit(1)
        if mode=='1':break
if __name__=='__main__':main()
