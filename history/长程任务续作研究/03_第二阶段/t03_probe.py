"""Exploratory post-hoc check for a recurring disagreement, no prior deliverables.
This never writes into the locked meeting experiment, nor contributes to its denominator.
"""
from agent import *
import fcntl
from resume_tc import assert_no_original_runner
from grade import evaluate
K='T03'
P=ROOT/'case_checks'/K
ARMS=['full','repeat']
def state():
 check()
 c=0;cursor='done'
 for arm in ARMS:
    dest=P/arm
    for phase in dest.glob('turn-*'):
        assert (phase/'request.json').is_file() and (phase/'result.json').is_file()
        c+=1
    if not (dest/'final.json').exists():
        cursor=arm+'-'+str(c);break
 return cursor
def run_probe(start):
 with (ROOT/'dispatch/active.lock').open('a')as f:
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);assert_no_original_runner()
    assert state()==start and start!='done'
    lock=load(P/'lock.json');assert all(sha(ROOT/p)==h for p,h in lock['files'].items())
    gpt_api.qualify();budget=22
    for arm in ARMS:
        dest=P/arm
        if (dest/'final.json').exists():continue
        t=load(ROOT/'meta/tasks.json')[K];desk=Office(t,2,arm,[])
        original=load(ROOT/'out'/K/arm/'final.json')
        assert all(desk.info()[k]==original['start'][k] for k in ['start','through','previous','documents','document_bytes'])
        request=load(ROOT/'out'/K/arm/'turn-001/request.json')['messages'][0]['content']
        assert desk.instructions().split('尚未出过报告。')[0]==request.split('工作区留有 v1-brief.md')[0]
        budget-=session(dest,desk,max_new=budget)
        if not budget:break
    print('next',state())
def audit():
 assert state()=='done';rows={}
 for a in ARMS:
    t=load(ROOT/'meta/tasks.json')[K];office=Office(t,2,a,[])
    dest=P/a;v=load(dest/'final.json');log=[]
    assert v['start']['internal_files']==0
    for i in range(v['turns']):
        folder=dest/f'turn-{i+1:03d}'
        r=load(folder/'result.json');validate(r)
        body=gpt_api.payload(render(office.instructions(),log),model=MODEL,effort=EFFORT,schema=SCHEMA)
        assert body==load(folder/'request.json')
        ans=json.loads(r['choices'][0]['message']['content'])
        if ans['ops']:
            z=office.request(ans['ops']);assert z==(folder/'observation.txt').read_text()
            log.append('操作 '+compact(ans['ops'])+'\n'+z+'\n')
        else:assert ans==v['answer']and i==v['turns']-1
    assert json.loads(compact(office.traces))==v['trace']
    score=evaluate(v,load(ROOT/'judge/tc.json')[K],t)
    seen={n for q in v['trace']for d,n in q['seen']if d=='N202206_jun-07'}
    rows[a]={'value':next(x['value']for x in ans['brief']if x['id']=='B'),'observed':sorted(seen&{567,577,581,583,589}),'score':score}
    print(a,rows[a]['value'],rows[a]['observed'],score['ok'])
 write(P/'results.json',rows)
if __name__=='__main__':
 if sys.argv[1]=='lock':
    assert not P.exists()
    atomic(P/'lock.json',dict(created=now(),question='Once per full-order variant, remove the two earlier deliveries and retain all source records. Does B still receive 3? without an inherited judgment? Descriptive post-hoc check only.',files={n:sha(ROOT/n)for n in ['tc.lock.json','t03_probe.py','resume_tc.py']}))
    print('locked',sha(P/'lock.json'),state())
 elif sys.argv[1]=='continue':run_probe(sys.argv[2])
 elif sys.argv[1]=='audit':audit()
 else:print(state())
