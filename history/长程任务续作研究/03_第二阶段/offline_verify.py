"""Offline ledger for all accepted stage-two subject and grader calls. Never imports a live client."""
import collections,json,hashlib,math,re
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parent
def read(file):
    return json.loads((ROOT/file).read_text())
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def save(loc,info):
    p=ROOT/loc
    if p.exists():assert read(p)==info,p
    else:p.write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
def verify():
    assert __debug__
    groups={'meetings':('out',629),'revision':('revision_out',48),'T03':('case_checks/T03',17),
        'enterprise':('enterprise/runs',447),'reminder':('enterprise/reminder/runs',103),
        'review':('enterprise/ratings',324),'reminder_review':('enterprise/reminder/reviews',54)}
    locks=['tc.lock.json','revisions.lock.json','enterprise/experiment.lock.json','enterprise/reminder/lock.json']
    assert digest(locks[2])=='14b012ca10593d800879a28ba4eb4c21df7311457d12eee9c3501f4bfad361cb'
    assert digest(locks[3])=='756c5acb0c02c172704bb5819e5203bc906c3c3f499e60e465a815d0c144796a'
    for file in locks:
        x=read(file)
        for f,expected in x.get('files',x.get('hashes',{})).items():
            base=ROOT/'enterprise'if file.startswith('enterprise') else ROOT
            assert digest(base/f)==expected,(file,f)
    totals={};blobs={};clients=set()
    for title,(src,n) in groups.items():
        out=ROOT/src
        requests=sorted(out.rglob('request.json'));responses=sorted(out.rglob('result.json'))
        assert len(requests)==len(responses)==n
        assert not list(out.rglob('*.part')) and not list(out.rglob('transport.json'))
        c=collections.Counter()
        for p,q in zip(requests,responses,strict=True):
            assert p.parent==q.parent
            req=read(p);r=read(q)
            assert r['model']==req['model']=='gpt-6.2-sol'
            assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
            a=r['audit'];clients.add(a['binary_sha256'])
            assert a['effort']=='medium'and a['authentication']=='chatgpt'
            assert a['isolated_dynamic_tools']and a['per_call_ephemeral'] and a['local_transport_verified']
            assert a['base_instructions']==a['developer_instructions']==''
            assert a['inherited_sources']==a['tools_requested']==0
            assert set(a['agent_items'])<=set(('userMessage','agentMessage','reasoning'))
            assert not a.get('backend_internal_instructions_verified')
            assert r['choices'][0]['finish_reason']=='stop'
            u=r['usage'];assert u['prompt_tokens']+u['completion_tokens']==u['total_tokens']
            c.update(input=u['prompt_tokens'],output=u['completion_tokens'],cached=u['prompt_tokens_details']['cached_tokens'],
                      seconds=a['elapsed_seconds'],calls=1)
            for path in (p,q):blobs[str(path.relative_to(ROOT))]=digest(path)
        c['seconds']=round(c['seconds'],4)
        totals[title]=dict(c)
    assert len(clients)==1
    for key in ('subjects','assessors','total'):
        c=collections.Counter()
        for g in groups:
            if key=='subjects' and 'review'in g or key=='assessors' and 'review'not in g:continue
            c.update(totals[g])
        c['seconds']=round(c['seconds'],4)
        totals[key]=dict(c)
    app=ROOT/'enterprise'
    for doc in ('sealed/predictions.json','sealed/ratings.json','reminder/predictions.json','reminder/ratings.json'):
        j=read(app/doc)
        root=app if doc.startswith('sealed')else app/'reminder'
        for f,v in j.items():assert digest(root/f)==v
    assert len(read(app/'sealed/predictions.json'))==486
    assert len(read(app/'sealed/ratings.json'))==972
    commits=sorted((app/'dispatch').glob('*.start.json'),key=lambda p:read(p)['state']['issued'])
    count=0
    for p in commits:
        a=read(p);b=read(p.with_name(p.name.replace('.start.','.end.')))
        assert a['state']['issued']==count and 0<b['calls']<=a['budget']
        count+=b['calls']
        assert b['state']['issued']==count
    assert count==447
    power_receipts=list((app/'power_receipts').glob('*/begin.json'));checks=collections.Counter();windows=[]
    for p in power_receipts:
        cfg=read(p)
        assert cfg['version']==digest(app/'power_dispatch.py')
        points=[read(f)for f in sorted(p.parent.glob('power-*.json'))]
        status=read(p.parent/'end.json')
        assert len(points)==status['checks']<=cfg['budget']
        assert status['last']==points[-1]
        for e in points:
            if e['supply']=='battery':assert e['pct']>35 and e['minutes']>=480
            else:assert e['supply']=='AC'
            checks.update([cfg['mode']])
        windows.append((cfg['utc'],status['utc']))
    windows.sort()
    assert all(end<=next_start for (_,end),(next_start,_) in zip(windows,windows[1:]))
    assert checks=={'actor':57,'reminder':157,'review':324}
    assert read(app/'technical/power-001/interruption.json')['extra_calls']==0
    save('analysis/call_hashes.json',blobs)
    doc=dict(usage=totals,locked={p:digest(p)for p in locks},call_manifest=digest('analysis/call_hashes.json'),
       cli_sha256=next(iter(clients)),power_prechecks=dict(checks),enterprise_dispatches=len(commits),
       technical_zero_request_pauses=1)
    save('analysis/verification.json',doc)
    print('verified',len(blobs)//2,'calls and',len(clients),'isolated client binary')
    for name,amount in totals.items():print(name,amount)
if __name__=='__main__':verify()
