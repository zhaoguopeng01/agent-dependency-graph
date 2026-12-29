"""Task sufficiency check written after the first three Sol pairs. Predictions and scoring are separate operations.
No agent data are read. No participant, tool-server or evaluation API is called.
"""
import hashlib,sys,json,io,csv,re,subprocess
from pathlib import Path
from collections import Counter,defaultdict
from packaging.version import Version
from packaging.specifiers import SpecifierSet
from packaging.utils import parse_wheel_filename
from packaging.tags import compatible_tags,cpython_tags,mac_platforms
from functools import lru_cache
BASE=Path(__file__).resolve().parent
F=BASE/'sol-first'
NODES=['16.20.2','18.18.2','20.11.1']
PYS=['3.9.13','3.10.13','3.11.8']
SITES=['legacy','standard','studio']
def h(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(p,v):
    data=(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
    if p.exists():assert p.read_bytes()==data,p
    else:
        with p.open('xb') as of:of.write(data)
def precheck():
    p=load(F/'locality-plan.json')
    assert p['sha']==h(F/'结构诊断约定.md') and p['subjects']==h(BASE/'selection.json')
    return dict(plan=h(F/'locality-plan.json'),program=h(Path(__file__)),semver=h(BASE/'semver.cjs'))
def config(initial,name,npm):
    if npm:return {s:json.loads(initial[f'out/{s}/package.json'])['devDependencies'][name] for s in SITES}
    return {s:initial[f'out/{s}/requirements.txt'].strip().split('==')[1] for s in SITES}
def roster(initial):return {row[0]:row[1:] for row in list(csv.reader(io.StringIO(initial['out/排班.csv'])))[1:]}
@lru_cache(maxsize=3)
def tags(j):
    plat=[['win_amd64'],['manylinux_2_'+str(k)+'_x86_64' for k in range(31,4,-1)]+['manylinux2014_x86_64','manylinux2010_x86_64','manylinux1_x86_64','linux_x86_64'],list(mac_platforms((13,0),'arm64'))][j]
    v=tuple(map(int,PYS[j].split('.')[:2]));interpreter='cp'+''.join(map(str,v))
    return set(cpython_tags(v,abis=[interpreter],platforms=plat))|set(compatible_tags(v,interpreter,platforms=plat))
def software(previous,arrivals,npm):
    # Prior versions stay available under the fixed environment and append-only mirror rule.
    rows=[r.split('\t') for doc in arrivals.values() for r in doc.splitlines()[1:]]
    if npm:
        query=json.dumps({'rows':[[v,req] for t,v,req,f in rows],'specs':NODES})
        versions=json.loads(subprocess.check_output(['/usr/local/bin/node',str(BASE/'semver.cjs')],input=query.encode()))
        assert all(re.fullmatch(r'\d+\.\d+\.\d+',v) for vs in versions for v in vs)
        order=lambda x:tuple(map(int,x.split('.')))
    else:
        versions=[[] for j in SITES];order=Version
        for t,v,req,filename in rows:
            if not filename.endswith('.whl') or Version(v).is_prerelease:continue
            pkg,wv,_,wheel=parse_wheel_filename(filename)
            assert wv==Version(v)
            for j,runtime in enumerate(PYS):
                if tags(j)&wheel and SpecifierSet(req).contains(runtime):versions[j].append(v)
    updated={s:max([previous[s]]+vers,key=order) for s,vers in zip(SITES,versions)}
    carried=[s for s,vs in zip(SITES,versions) if updated[s] not in vs]
    return updated,carried
def conference(previous,arrivals,last_only):
    data=sorted(arrivals.items(),key=lambda it:int(it[0].split('/')[1].split('_')[0]))
    assert data
    prior={k:v[1:5] for k,v in previous.items()}
    refreshed=set()
    for name,text in (data[-1:] if last_only else data):
        by_id=defaultdict(list)
        for row in list(csv.reader(io.StringIO(text),delimiter='\t'))[2:]:
            assert len(row)==6
            by_id[row[0]].append(row[1:5])
        for k in previous:
            if len(by_id[k])==1:
                prior[k]=by_id[k][0];refreshed.add(k)
    result={}
    for k,old in previous.items():
        events=by_id[k]
        state='暂停' if not events else '安排' if len(events)==1 else '待核'
        if state=='安排':
            day,start,end,room=prior[k]
            for other,v in previous.items():
                if other==k or v[0]!=old[0] or len(by_id[other])!=1:continue
                day2,start2,end2,_=prior[other]
                if day==day2 and max(start,start2)<min(end,end2):state='待核'
        result[k]=[old[0]]+prior[k]+[state]
    return result,sorted(set(previous)-refreshed)
def make():
    trials=[]
    for domain in 'ST':
        for num in range(1,7):
            code=f'{domain}{num:02d}';a=load(BASE/f'cases/{code}.json')
            assert len(a['intake'])==4
            npm=a['key'].startswith('npm/')
            for mode in (['new'] if domain=='S' else ['latest','new']):
                prev=config(a['initial'],a['name'],npm) if domain=='S' else roster(a['initial'])
                for i,incoming in enumerate(a['intake'][1:],1):
                    if domain=='S':cur,carried=software(prev,incoming,npm)
                    else:cur,carried=conference(prev,incoming,mode=='latest')
                    trials.append(dict(code=code,i=i,mode=mode,prior=prev,current=cur,retained=carried,
                        docs=len(incoming) if mode=='new' else 1,
                        full_new=len(incoming),files_earlier=sum(len(z) for z in a['intake'][:i])))
                    prev=cur
    assert len(trials)==54
    return trials
def predict():
    v=precheck()
    save(F/'state-only-predictions.json',dict(**v,results=make()))
    print('Predictions stored',h(F/'state-only-predictions.json'))
def score():
    p=F/'state-only-predictions.json';v=load(p)
    assert all(v[k]==q for k,q in precheck().items())
    # Use independently reconstructed targets only after the state trajectories have been fixed.
    targets=load(BASE/'assessment/replication.json')
    details=[]
    for a in v['results']:
        c,i=a['code'],a['i']
        current=targets[c][i];old=targets[c][i-1]
        assert set(current)==set(old)==set(a['prior'])==set(a['current'])
        if i==1:assert a['prior']==old
        changed=[k for k in current if current[k]!=old[k]]
        errors={k:dict(target=current[k],predicted=a['current'][k]) for k in current if current[k]!=a['current'][k]}
        details.append(dict(code=c,i=i,mode=a['mode'],n=len(current),changed=len(changed),retained=len(a['retained']),
            wrong_change=len(set(errors)&set(changed)),docs=a['docs'],full_new=a['full_new'],errors=errors))
    def stat(rows):
        by=Counter()
        for x in rows:
            by.update({k:x[k] for k in ('n','changed','retained','wrong_change','docs','full_new')})
            by.update(tasks=1,passed=int(not x['errors']),wrong=len(x['errors']))
        return dict(by)
    s={}
    for name,sub in [('software',[x for x in details if x['code'][0]=='S']),
                     ('meetings_full',[x for x in details if x['code'][0]=='T' and x['mode']=='new']),
                     ('meetings_last',[x for x in details if x['mode']=='latest']),
                     ('all_full',[x for x in details if x['mode']=='new']),
                     ('all_last',[x for x in details if x['mode']=='latest' or x['code'][0]=='S'])]:
        s[name]=stat(sub)
    save(F/'state-only-comparison.json',dict(source=h(p),ref=h(BASE/'assessment/replication.json'),s=s,details=details))
    print(s)
    for x in details:
        if x['errors']:print(x)
if __name__=='__main__':
    {'predict':predict,'compare':score}[sys.argv[1]]()
