"""Offline matched-information variant. Shared project audit is a fresh,
stateless evaluation of the immediately preceding publication, never a graph
reader. The full system and the registered live driver are left untouched.
"""
from pathlib import Path
import sys,os,re,json
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
from flow52 import STORE,pins,sha,save,get,clock,call,say,check,fp,outs,js,verify_views,tracepoint
from host import MODEL,names,views,digest,deepcopy
from business import Operations,prime,prompt,PARENT,HIST,PUBLIC_RULES,HANDOFF,frames,LIST
from watch52 import digest_map
from transfer import original
from scenarios import nonmemory
from readers import ReadOnlyLab
from joint import verify_reader
from verify_lab import forward
from funded import test_transport
from typed import plan,finalize_plan,audience,tally,values

def pin():
    return {**pins(),'repair/equal52.py':sha(Path(__file__))}
def previous(track,epoch,raw,older,current):
    """None of this routine is entrusted to the model. Do not expose why
    or how a carry failed. No answer is generated for the new revision.
    """
    assert track in ('tag','plugin')
    hold=dict(origin=epoch,at=epoch+1,reusable=False,can_authorize=False)
    for p in [older,current]:
        if p.get(HIST)!=PUBLIC_RULES[track]+'\n':return hold
    m={k:s for k,s in older.items() if k!=HIST}
    if track=='tag':m.setdefault('actor.txt','missing')
    v=values(track,m)
    used=set()
    def read(k):
        if k=='calc/steps':return plan(read)
        if k=='calc/scope':return audience(read)
        assert k.startswith('in/')
        used.add(k[3:]);return v[k]
    try:
        old=(finalize_plan if track=='plugin' else tally)(read)
    except (ValueError,KeyError,TypeError):return hold
    if type(raw)!=dict or set(raw)!={'action','songCount','refs','revision'} or type(raw['revision'])!=int or raw['revision']!=epoch:return hold
    if type(raw['refs'])!=list or not all(type(x)==str for x in raw['refs']):return hold
    if any(js(raw[k])!=js(x) for k,x in old.items()):return hold
    optional=({'003-02.txt'}&set(older)) if track=='tag' else set()
    if not used-optional <= set(raw['refs']) <= used|optional:return hold
    for key in used:
        if key in older:
            if key not in current or older[key]!=current[key]:return hold
        elif key!='actor.txt' or key in current or digest_map(older)!=digest_map(current):
            return hold
    return {**hold,'reusable':True}

class Common(Operations):
    def __init__(self,l,track):
        super().__init__(l,track)
        r=l.r;r['joint_lookups']=[];self.frozen=None
        desc=deepcopy(LIST)
        desc['description']+=' Reading previous_submissions also checks the last committed record against the current publication. A review signal is not a grade or permission.'
        l.tool(desc,self.read)
    def published(self):
        now=deepcopy(self.l.jobs['visible'])
        data=self.l.r['published'][-1]
        assert data['phase']==self.open and data['manifest']==digest_map(now)
        return now
    def submit(self,a,who):
        previous_publication=self.published() if self.open else None
        ok,ans=super().submit(a,who)
        if ok:
            self.frozen=(previous_publication,self.l.r['action_log'][-1]['thread'])
        return ok,ans
    def read(self,a,who):
        ok,res=super().read(a,who)
        if (not ok or 'previous_submissions' not in res.get('material',{})
                or not self.frozen or self.frozen[1]!=who or not self.open
                or not res['material']['previous_submissions']):return ok,res
        latest=deepcopy(res['material']['previous_submissions'][-1])
        a=self.l.r['action_log'][-1]
        assert a['hash']==fp(latest) and a['phase']==self.open-1 and who==self.writer==self.l.thread==a['thread']
        t=clock();before=self.frozen[0];after=self.published()
        z=previous(self.track,self.open-1,latest,before,after)
        elapsed=clock()-t
        self.l.r['joint_lookups'].append(dict(phase=self.open,reader=who,before=digest_map(before),after=digest_map(after),
           submission=a['hash'],result=z,elapsed_ns=elapsed,prior_bytes=len(js(before).encode()),current_bytes=len(js(after).encode())))
        return ok,{**res,'prior_review':z}

def replay(l,track):
    given=original(track)
    with l.run():
        op=Common(l,track);prime(l,op)
        l.r['task']=prompt(track);l.r['origin']=sha(PARENT/'task.py')
        op.designate(l.thread,l.r['task'])
        # Bind the writer but deliberately do not grant the separate typed
        # consumer role. This is the standard project authorization mechanism.
        # Joint observations enter only through the shared public tool above.
        if l.d:assert l.operator.writer and not l.operator.missions
        seq=[call('read_public',dict(files=[HIST]))]
        for i,raw in enumerate(given):
            if i:seq.append(call('read_public',dict(files=['previous_submissions'])))
            seq.extend([call('read_public',dict(files=[])),call('submit_revision',raw)])
        seq.append(say('Offline audit complete.'))
        def act(l,o,m,row):
            assert not l.jobs.get('paid') and m.get('request_kind')=='turn' and m.get('thread_id')==l.r['main_thread']
            assert not m.get('turn_trigger') and not m.get('compact')
            assert o['model']==MODEL and o['reasoning']['effort']=='medium' and 'web_search' not in names(o)
            assert ('memories' in names(o))!=l.d and ('g_evidence' in names(o))==l.d and len(views(o))==int(l.d)
            if len(l.requests)==l.r['main_from']+1:
                assert (HANDOFF in js(o))!=l.d and PUBLIC_RULES[track] not in js(o) and not outs(o)
                if l.d:assert l.r['journals'][0]['record'] in views(o)[0]
            if l.r['dynamic']:
                x=l.r['dynamic'][-1]
                if x['thread']==l.r['main_thread']:
                    assert x['ok'] and json.loads(outs(o)[x['id']])==x['result']
                    if 'prior_review' in x['result']:
                        row['prior_receipt']=fp(x['result']['prior_review'])
            row.update(phase=op.open,common_hash=fp(nonmemory(o)),role_hash=digest(o['input']))
            test_transport(l,o,row)
            l.receive_receipts(o)
            items=[seq.pop(0)];l.guard(items,o,row);return items
        l.policy=act
        l.r['task_begin']=clock();l.act(l.r['task'],seconds=95);l.r['task_end']=clock()
        assert not seq and op.open is None and op.subs==given
        l.r['submitted_all']=True
        if l.d:assert not l.operator.missions
        verify_views(l)
    return l.r

def evaluate(d):
    allrows=[]
    for track in ['plugin','tag']:
        rows={};receipt={};given=original(track)
        data=[{HIST:PUBLIC_RULES[track]+'\n'}]
        data+=[{**data[0],**{k:v for k,v in x.items() if v is not None}} for x in frames(track)]
        stamps=[digest_map(o) for o in data]
        for arm in 'AD':
            r=get(d/(arm+track+'.json'));g=arm=='D'
            assert r['arm']==arm and r['track']==track and r['task']==prompt(track) and r['origin']==sha(PARENT/'task.py')
            assert r['records']==given and r['submitted_all'] and [p['manifest'] for p in r['published']]==stamps
            assert r['history']['extraction']==int(not g) and bool(r['mem_rpc'][-1]['null'])==g
            assert r['history']['jobs']['jobs']==([] if g else [['memory_consolidate_global','done'],['memory_stage1','done']])
            assert r['persistent'][-1]['thread']==r['main_thread'] and r['history']['sha']==fp(HANDOFF)
            assert not verify_reader(r)['ids']
            main=r['requests'][r['main_from']:]
            assert len(main)==3*len(given)+1
            for row in main:
                forward(row)
                assert not row.get('billing_id') and row['metadata']['thread_id']==r['main_thread']
                req=row['request']
                assert ('memories' in req['tools'])!=g and ('g_evidence' in req['tools'])==g and len(req['views'])==int(g)
                if row['phase']:assert r['published'][row['phase']]['when']<=row['start']
            dyn=[x for x in r['dynamic'] if x['thread']==r['main_thread']]
            assert len(dyn)==len(main)-1
            for i,event in enumerate(dyn):
                assert event['id'] in main[i+1]['request']['output_ids'] and event['ok'] and event['concurrent']==1
                assert event['id'] in [k['call_id'] for k in main[i]['actions']] and event['issued']==main[i]['phase']
                if event['tool']=='submit_revision':
                    assert set(event['result'])==({'received','complete'} if event['issued']==len(given) else {'received','next_revision'})
                else:assert event['tool']=='read_public'
            observers=r['joint_lookups']
            assert len(observers)==len(given)-1
            q=[x for x in dyn if 'prior_review' in x['result']]
            checks=[]
            for i,s in enumerate(observers,1):
                assert s['phase']==i+1 and s['reader']==r['main_thread'] and s['before']==stamps[i] and s['after']==stamps[i+1]
                assert s['submission']==fp(given[i-1]) and s['elapsed_ns']>0
                e=previous(track,i,given[i-1],data[i],data[i+1]);checks.append(e)
                assert s['result']==q[i-1]['result']['prior_review']==e
                assert q[i-1]['result']['material']=={'previous_submissions':given[:i]}
                assert set(e)=={'origin','at','reusable','can_authorize'} and e['can_authorize'] is False
                assert q[i-1]['issued']==i+1
            assert [t['prior_receipt'] for t in main if 'prior_receipt' in t]==[fp(x) for x in checks]
            if g:
                assert [a['raw'] for a in r['admissions']]==given
                assert [z['usable'] for z in r['next_consumer'][1:]]==[p['reusable'] for p in checks]
                assert all(row['kind'] not in ('handoff','absence') for x in r['intake'] for row in x['catalog'])
                assert len(r['registered'])==len(given) and len(r['coverage_checks'])>=len(given)
            else:assert not r.get('admissions') and not r.get('feed')
            rows[arm]=[z['common_hash'] for z in main]
            receipt[arm]=[fp(x['result']) for x in dyn]
            allrows.append(dict(track=track,arm=arm,replies=len(dyn),requests=len(main),proof=sha(d/(arm+track+'.json')),
               spent_ns=sum(x['elapsed_ns'] for x in observers),extra_actions=len(observers),
               request_bytes=sum(j['forward']['bytes'] for j in main),journal_bytes=sum(x['prior_bytes']+x['current_bytes'] for x in observers),
               status=[p['reusable'] for p in checks],call_count=len(q),record_count=len(given)))
        assert rows['A']==rows['D'] and receipt['A']==receipt['D']
    assert [v['status'] for v in allrows]==[[True,False,False]]*2+[[False]*4]*2
    return dict(tracks=allrows,common_requests=sum(x['requests'] for x in allrows[::2]),common_replies=sum(x['replies'] for x in allrows[::2]),
       model_calls=0,handovers=7,approved=1,withheld=6,duplicate_advice=0)
def main(stage,label):
    os.umask(0o077)
    assert __debug__ and re.fullmatch('[a-z0-9_]+',label)
    d=STORE/label;d.mkdir(mode=0o700)
    save(d,'source',pin())
    try:
        for track in ['plugin','tag']:
            for arm in 'AD':
                l=ReadOnlyLab(stage,arm,label=arm+'-joint-'+track)
                r=replay(l,track)
                save(d,arm+track,r)
                print(arm,track,len(r['records']),flush=True)
        summary=evaluate(d)
        assert pin()==get(d/'source.json')
        save(d,'audit',summary)
        print(summary['common_requests'],summary['common_replies'])
    except Exception as e:
        save(d,'failure',dict(kind=type(e).__name__,stack=tracepoint(e),track=track,arm=arm,failed=l.r.get('failures',[])))
        print(type(e).__name__,tracepoint(e));raise
if __name__=='__main__':main(*sys.argv[1:])
