"""Build expected deltas *only* as a judge. No evaluated code imported.
Witnesses for exceptions and ticket closures are transcribed independently below.
Checks align with protocol/01_验收前约定.md, an experiment convention.
"""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
here=Path(__file__).resolve().parent
d=here.parents[2]/'D_历史依赖调查_v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
gbytes=(here/'gold.json').read_bytes()
assert sha(gbytes)=='279c1fd73e04c3bc470e370905efdd243d212de00f777eaa878db1b9e2920851'
g=json.loads(gbytes)
X={}
for fname in ['results/airflow.jsonl','results/batch3/new/airflow.jsonl']:
    b=(d/fname).read_bytes()
    assert sha(b)==g['input_sha256'][fname]
    X.update((r['id'],r) for r in map(json.loads,b.splitlines()))
R={x['start']:x for x in g['rounds']}
# All opener replies, with original References thread even for changed subject.
reply={i:x['thread'] for i,x in X.items() if i!=x['thread'] and x['thread'] in R
       and x['author']==X[x['thread']]['author']}
assert set(reply)==set('F22450 F22561 F22971 F23288 F23331 F23362 F23474 F23629 F23731 F23739 F23911 F23941 F23972 F24074 F24337 F24659 F24810'.split())
keys=dict(reply)
for start,r in R.items():
    for fld in ('start','decision','announcement','notice','correction'):
        i=r[fld]
        if i:assert keys.setdefault(i,start)==start
keys['F22365']='F22267'
assert len(keys)==96
ans={i:{'id':i,'round':keys[i],'patch':{'board':{},'live':{},'todo':{}}}
     for i in sorted(keys,key=lambda j:(X[j]['ts'],X[j]['n']))}
def emit(i,field,key,value):
    delta=ans[i]['patch'][field]
    assert key not in delta
    delta[key]=value
# Board values follow each candidate's own lifecycle only. Resolved releases
# are checked against observed announcements by reference.py.
for start,r in R.items():
    for k,ver in r['candidates'].items():
        key=f'{start}/{k}'
        emit(start,'board',key,'DRAFT')
        if k in r['excluded']:
            emit(r['notice'] or r['decision'],'board',key,'OUT')
        elif r['status']=='cancelled':
            emit(r['decision'],'board',key,'CANCEL')
        elif r['status']=='unresolved':
            assert start=='F23349' and k!='git'
        else:
            emit(r['decision'],'board',key,'CHECK' if start=='F23910' else 'READY')
            emit(r['correction'] or r['announcement'],'board',key,'LIVE')
    # Version directory is published independently from the actual links.
    for k,v in r['announced'].items():
        if 'rc' in v:
            assert start=='F23910' and (k,v)==('fab','2.2.0rc1')
            continue
        emit(r['announcement'],'live',k,f'{start}/{v}')
    for k,v in r['corrected'].items():
        emit(r['correction'],'live',k,f'{start}/{v}')
emit('F22365','live','celery',None)
# A ticket's terminal event is hand-recorded. '>' means supersession by a
# new reason. '-' means that it stays open through the end of the corpus.
TICKETS="""
22365 celery YANK >22450
22450 celery CANCEL 22465
22971 amazon OUT >23176
23176 amazon OUT 23298
23176 openlineage OUT 23298
23288 common-messaging OUT 23337
23288 fab OUT 23337
23362 git OUT 23388
23474 fab OUT 23492
23629 amazon OUT 23683
23629 snowflake OUT 23683
23731 cncf-kubernetes OUT 23787
23975 fab CHECK 23982
24074 fab OUT 24158
24337 amazon OUT 24479
24337 edge3 OUT 24661
24810 redis OUT -
24810 standard OUT 24887
"""
for line in TICKETS.strip().splitlines():
    n,k,why,end=line.split()
    i='F'+n
    st=keys[i]
    if why=='YANK': assert ans[i]['patch']['live'][k] is None
    else:assert ans[i]['patch']['board'][st+'/'+k]==why
    emit(i,'todo',k,st+'/'+why)
    if end=='-':assert k=='redis'
    elif end.startswith('>'):
        assert ans['F'+end[1:]]['id'] in ('F22450','F23176')
    else:
        release='F'+end
        assert k in ans[release]['patch']['live']
        assert (keys[release]==st)==(why=='CHECK')
        emit(release,'todo',k,None)
# Check every delta is a genuine change, and review all old approvals and
# outstanding tickets against the independent timeline.
state={a:{} for a in ('board','live','todo')}
counts=Counter()
unchanged=[]
for i,e in ans.items():
    if not any(e['patch'].values()):unchanged.append(i)
    for fld,patch in e['patch'].items():
        t=state[fld]
        counts[fld]+=len(patch)
        for k,v in patch.items():
            assert t.get(k)!=v,(i,fld,k,v)
            if v is None:del t[k]
            else:t[k]=v
    if i=='F22365':assert state['board']['F22267/celery']=='LIVE' and 'celery' not in state['live']
    if i=='F23388':assert state['board']['F23349/git']=='OUT' and 'git' not in state['todo']
    if i=='F23976':assert state['todo']['fab']=='F23910/CHECK' and state['live']['fab']=='F23700/2.1.0'
    if i=='F24479':assert state['todo']=={'edge3':'F24295/OUT'}
assert unchanged=='F22561 F23331 F23739 F23911 F23941 F23972 F23976 F24659'.split()
assert counts==dict(board=2069,live=664,todo=33)
assert Counter(state['board'].values())==dict(DRAFT=48,OUT=15,CANCEL=1,LIVE=663)
assert len(state['live'])==97 and state['todo']=={'redis':'F24752/OUT'}
assert state['live']['redis']=='F24627/4.2.0'
out=here/'expect.json'
b=(json.dumps(list(ans.values()),ensure_ascii=False,indent=2)+'\n').encode()
if sys.argv[1:]==['--build']:
    with out.open('xb') as fp:fp.write(b)
else:
    assert not sys.argv[1:] and out.read_bytes()==b
print('steps',len(ans),'no_change',unchanged,dict(counts),'final redis',state['live']['redis'],sha(b))
