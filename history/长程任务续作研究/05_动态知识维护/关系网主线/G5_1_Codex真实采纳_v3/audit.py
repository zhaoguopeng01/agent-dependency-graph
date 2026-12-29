"""Replay the release and G oracle, grade the recorded business actions independently."""
import sys,json,hashlib,statistics,tempfile,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from task import Task,cases
from grade import grade
from billing import spend,MAX_OUT,MODEL,CAP
from evidence import Public,Observe,digest,canon
from worker_r1 import Revision
if not __debug__:raise RuntimeError('assertions required')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(p):
    for line in p.read_text().splitlines():
        h,f=line.split('  ',1); assert h==sha(p.parent/f),f
class Work:
    def __init__(self,t):self.w=Revision(t)
    def send(self,data):return self.w.handle(data)
def record(k):return json.loads((ROOT/'records'/(k+'.json')).read_bytes())
def validate(k):
    r=record(k);t=r['track'];active=r['arm']=='D'
    assert r['server_exit']==0 and r['cleaned'] and r['readonly'] and not r['auth_file']
    assert not (r['failures'] or r['rejected'] or r.get('bridge_errors'))
    assert r['program']==sha(ROOT/'trial.py')
    assert r['isolation']['binary']==json.loads((ROOT/'build.json').read_text())['binary']
    assert all(r['isolation'][q] for q in ['deny_sibling_read','deny_sibling_write','deny_user_read','deny_other_listener'])
    assert sum(x['method']=='turn/started' for x in r['rpc'])==1 and r['rpc'][-1]['status']=='completed'
    assert r['rpc'][-1]['tid']==r['turn'] and not any(q['method'] in ('error','model/rerouted') for q in r['rpc'])
    assert len(r['requests'])==len(r['actions'])+1
    assert len(r['feed'])==len(r['actions'])*int(active)
    joblog={'submissions':[],'releases':[]}
    reads=[];direct=[];updates=[];seen=set();fetched=0;g_ms=[];restores=0;lastv=None
    with tempfile.TemporaryDirectory() as tmp:
        pub=Public(Path(tmp),t);job=Task(pub,joblog)
        obs=Observe(pub,Work(t))
        for i,q in enumerate(r['requests']):
            assert q['tools']==['read_public','submit_revision']
            assert q['phase']==pub.revision
            assert q['tool_history']==[x['call'] for x in r['actions'][:i]]
            if i==0 or not active:assert not q['views']
            if i and active:
                h=r['feed'][i-1]
                assert h['frame']==dict(thread=r['thread'],turn=r['turn'],call=r['actions'][i-1]['call'])
                assert r['actions'][i-1]['done']<=h['t']<=h['done']<=q['t']
                m=obs.step(h['frame']['call'])
                for field in ['snapshot','revision','cache','new','views','opened']:assert h[field]==m[field]
                assert len(m['records'])==len(h['records'])
                for calc,actual in zip(m['records'],h['records']):
                    for key,v in calc.items():
                        if key not in ('microseconds','adapter_us'):assert actual[key]==v
                    assert actual['authorized']==False
                    g_ms.append(actual['microseconds']/1000)
                    restores+=int(actual['restored'])
                assert q['views']==[x['text'] for x in h['views']] and len(q['views'])==1
                assert all('state=evidence' in v and 'offer=' not in v and 'authorization=none' in v for v in q['views'])
                if m['new']:updates.append(q['phase'])
                fetched+=len(h['opened'])
            if i<len(r['actions']):
                x=r['actions'][i]
                assert q['call_id']==x['call'] and q['chosen']==x['tool']
                if x['tool']=='read_public':
                    reads.append(pub.revision);seen.add(pub.revision)
                elif pub.revision not in seen:direct.append(pub.revision)
                assert job.tool(x['tool'],x['args'])==x['receipt']
    assert joblog['releases']==r['releases'] and joblog['submissions']==r['submissions']
    if r['mode']=='dry':
        assert not any(q['source']=='model' for q in r['requests'])
        print('OFFLINE OK',k,updates);return
    result=grade(t,r['submissions'])
    usage=[q['usage'] for q in r['requests'] if q['source']=='model']
    rows=[j for j in bills if j['phase']=='finish' and j['case']==k]
    assert usage==[j['usage'] for j in rows]
    assert all(j['model']==MODEL and j['tier']=='default' for j in rows)
    for u,j in zip(usage,rows):
        a=u['input_tokens'];b=u['input_tokens_details']['cached_tokens'];c=u['output_tokens']
        assert c<=MAX_OUT and j['cost']==(a-b)*750+b*75+c*4500
    result.update(label=k,calls=len(rows),reads=reads,submitted_without_fresh_read=direct,updates=updates,
        inputs=sum(u['input_tokens'] for u in usage),cached=sum(u['input_tokens_details']['cached_tokens'] for u in usage),
        outputs=sum(u['output_tokens'] for u in usage),reasoning=sum(u['output_tokens_details']['reasoning_tokens'] for u in usage),
        cost=sum(x['cost'] for x in rows)/1e9,api_ms=round(sum(x['responded']-x['t'] for x in r['requests'] if x['source']=='model')/1e6,3),
        view_present=sum(bool(x['views']) for x in r['requests'] if x['source']=='model'),
        g_file_reads=fetched,g_commits=restores,g_ms=round(sum(g_ms),3),
        observe_ms=round(sum(h['done']-h['t'] for h in r['feed'])/1e6,3))
    print('LIVE OK',k,{z:result[z] for z in ['calls','reads','submitted_without_fresh_read','updates','inputs','cached','outputs','cost']},result['summary']['both_correct'])
    return result
bills=[json.loads(s) for s in (ROOT/'billing.jsonl').read_text().splitlines()]
if __name__=='__main__':
    manifest(ROOT/'first_gate.sha256');manifest(ROOT/'design.sha256')
    for i in range(len(bills)):assert spend(bills[:i+1])<=CAP
    for k in ['pre1_a','pre1_d','pre2_d']:validate(k)
    data={}
    for key in sys.argv[1:]:
        if key!='--save':data[key]=validate(key)
    if '--save' in sys.argv:
        with (ROOT/'results.json').open('x') as f:json.dump(data,f,indent=1)
    print('TOTAL (USD incl. unresolved reserves)',spend(bills)/1e9)
