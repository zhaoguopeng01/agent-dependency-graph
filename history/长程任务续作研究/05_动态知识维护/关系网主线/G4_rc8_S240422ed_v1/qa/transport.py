"""Cross-period, read-only proof of model identity, independent calls, ordering and visible support."""
from pathlib import Path
import sys,datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiment_s import *
from retrieval_s import Desk
def when(val):return datetime.datetime.fromisoformat(val)
def collect(n):
    assert __debug__ and n in range(1,7)
    identity_checked=tr.identity()
    begin=end=None;names=set();separate=set();unique=set();dupes=[];billing=0;tries=0;events=0
    periods=[]
    for t in range(1,n+1):
        p=stage(t);sealed=read(p/'quality_pass.json')
        assert sealed['ok'] and sealed['stage']==t and sealed['lock']==pin(lockname(t))
        assert sealed['sealed']=={k:v for k,v in resources(p).items() if k!='quality_pass.json'}
        start=when(read(lockname(t))['utc'])
        previous=end
        if t%2 and end:assert start>end
        completed=when(read(p/'run_time.json')['utc'])
        if previous:assert completed>previous
        times={};owners=defaultdict(list)
        for m in ARMS:
            report=table(t,m);assert report['lock']==pin(lockname(t))
            msg=read(p/m/'handoff.json')
            assert pin(p/m/'handoff.json')==read(p/'handoffs.json')[m]==report['packet']
            clock=max(start,previous) if previous else start
            docs,new,day=sources(t)
            z=Desk(t,docs,new,day,history(t,m),read(P/'archive/brief.json')['task'])
            assert z.visible==msg['desk']
            for sid in msg['shown']:assert z.db[sid]['utc']<=z.epoch
            for bill in report['model']:
                k=bill['key'];d=p/'calls'/k
                req=read(d/'request.json');u=read(d/'usage.json')
                fingerprint=read(d/'visibility.json')
                assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
                assert req['model']=='gpt-6.2-sol' and req['reasoning_effort']=='medium'
                assert all(bill[q]==v for q,v in u.items())
                assert u['request_sha256']==tr.bridge.sha(tr.bridge.fmt(req))==fingerprint['request']
                assert bill['role']==fingerprint['role']
                assert fp([t,bill['role'],fingerprint['request'],fingerprint['visible']])==k
                begun=read(d/'try1/start.json')
                reply,=list(d.glob('try*/answer.json'))
                raw=read(reply);last=read(reply.parent/'start.json')
                assert begun['identity']==last['identity']==identity_checked
                assert begun['sha256']==last['sha256']==u['request_sha256']
                a=when(begun['utc']);e=when(raw['utc'])
                assert a>=start and (not previous or a>=previous) and a<=e<=completed
                if k not in times:assert a>=clock
                clock=e
                assert times.setdefault(k,(a,e,bill['role']))==(a,e,bill['role'])
                owners[k].append(m)
                if k in unique:continue
                unique.add(k);assert u['thread'] not in separate;separate.add(u['thread'])
                tries+=len(list(d.glob('try*')))
                assert not list(d.glob('try*/unresolved.json'))
                assert len(list(d.glob('try*')))==1+u['retries']
                assert raw['raw']['model']==identity_checked['name']
                audit=raw['raw']['audit'];names.add(audit['client'])
                assert audit['binary_sha256']==identity_checked['client']
                assert audit['authentication']=='chatgpt' and audit['effort']=='medium'
                assert audit['per_call_ephemeral'] and audit['isolated_dynamic_tools']
                assert audit['base_instructions']==audit['developer_instructions']==''
                assert audit['tools_requested']==audit['inherited_sources']==0
                assert audit['local_transport_verified'] and not audit['backend_internal_instructions_verified']
                assert audit['agent_items'].count('userMessage')==1 and set(audit['agent_items'])<=set(['userMessage','reasoning','agentMessage'])
                assert raw['public_usage'][-1]['thread']==u['thread'] and u['window']==475000
                events+=len(raw['public_usage']);billing+=u['input']+u['output']
        assert set(owners)=={f.name for f in (p/'calls').iterdir() if f.is_dir()}
        assert len(owners)==sealed['unique_calls']
        assert all(len(v)==len(set(v)) for v in owners.values())
        for k,users in owners.items():
            if len(users)>1:dupes.append(dict(t=t,role=times[k][2],users=sorted(users),key=k))
        if not begin:begin=min(a for a,e,r in times.values())
        pre=[e for a,e,r in times.values() if r=='extract']
        post=[a for a,e,r in times.values() if r=='write']
        if pre and post:assert max(pre)<=min(post)
        end=completed;periods.append(dict(t=t,start=min(a for a,e,r in times.values()).isoformat(),end=end.isoformat(),calls=len(owners)))
    return dict(subject=identity_checked,client=sorted(names),orders=periods,unique=len(unique),threads=len(separate),
         attempts=tries,events=events,identical_reuse=dupes,charge=billing,first=begin.isoformat(),last=end.isoformat())
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect','show')
    n=int(sys.argv[2]);r=collect(n)
    if sys.argv[1]!='show':
        assert n==6
        check(P/'method/transport.json',r,sys.argv[1]=='save')
    print('calls',r['unique'],'attempts',r['attempts'],'reused',len(r['identical_reuse']),'paid',r['charge'],r['client'])
