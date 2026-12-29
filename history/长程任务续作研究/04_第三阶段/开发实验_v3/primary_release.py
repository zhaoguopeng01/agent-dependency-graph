"""Commit a batch only once all signed material, masked ratings and technical checks can be replayed."""
from primary import *
from masked_review import intake,prepare,fingerprint,MASK
from reading import reader_prompt
from incident import inspect_technical
def billcheck(folder,m):
    answers=list(folder.glob('try*/answer.json'))
    assert len(answers)==1
    a=answers[0];v=read(a);meta=read(a.parent/'start.json')
    q=read(folder/'request.json')
    data=read(folder/'usage.json')
    assert data['request_sha256']==meta['sha256']==sha(fmt(q))
    assert meta['identity']['name']==(LM if m=='Q' else GM)
    if m=='Q':assert meta['identity']['digest']==IDENT and meta['identity']['server']=='0.40.23'
    else:assert meta['identity']['client']==read(API/'.audit/runtime.json')['sha256']
    raw,reported=unwrap(m,v['raw'])
    assert all(reported[k]==data[k] for k in reported)
    exc=list(folder.glob('try*/transport.json'))
    assert len(exc)==data['retries']==int(a.parent.name[-1])-1<=1
    assert round(v['wall']+sum(read(p)['wall'] for p in exc),4)==data['wall']
    return data
def verified_files(n):
    codes={f'{d}{n:02d}' for d in 'ST'}
    roots=[OUT/m/c for m in 'QG' for c in codes]+[MASK/str(n),QC/str(n)]
    return {str(p.relative_to(ROOT)):sha(p.read_bytes()) for r in sorted(roots) for p in sorted(r.rglob('*.json')) if p.name not in ('release.json','sealed-files.json')}
def validate(n,mode):
    lk=verify_plan(n);base=QC/str(n);blind=MASK/str(n)
    expected=sum(len(seq) for seq in lk['schedule'][str(n)].values())
    if n>1:assert read(QC/str(n-1)/'release.json')['lock']==sha(LOCK.read_bytes())
    assert read(base/'masked-notes.json')['mask']==fingerprint(n)
    decisions=read(base/'decisions.json')
    assert decisions==prepare(n)
    report=read(blind/'report.json')
    assert report['pairs']==expected-4 and report['read_requests']==2*report['unique']
    idx=read(blind/'machine-private.json')
    assert len(idx)==expected and set(decisions)=={v['token'] for v in idx}
    assert {(r['model'],r['code'],r['key']) for r in idx}=={(m,c,k) for m in 'QG' for c,k in lk['schedule'][str(n)][m]}
    initial=read(base/'initial.json');first=read(base/'first.json');post=read(base/'post.json')
    assert len(post['items'])==expected and len(first['items'])==12 and len(initial['items'])==4
    assert all(i in post['items'] for i in first['items']) and all(i in first['items'] for i in initial['items'])
    checks={(r['subject'],r['case'],r['key']):r for r in post['items']}
    incidents=[];bills=[];readers=[];timing=[];labels=read(blind/'blind-documents.json')
    for row in idx:
        m,c,k=row['model'],row['code'],row['key'];p=pathfor(m,c,k)
        z=read(p/'final.json');item=checks[m,c,k]
        assert sha((p/'final.json').read_bytes())==item['sha256']==row['original_sha']
        t=row['token']
        assert labels[t]['signed']=={k:v for k,v in z['work'].items() if k.startswith('out/')}
        assert labels[t]['registered']==z['status'] and labels[t]['reply']==z['reply']
        gate(n,m,c,k,z)
        if z['status']!='done' or z['cost']['invalid']>0:incidents.append(inspect_technical(m,c,k))
        if mode=='full':assert json.loads(fmt(replay(m,c,k)))==item
        starts=[]
        for j in range(1,z['steps']+1):
            d=p/f'step{j:03d}'
            starts.append(read(d/'try1/start.json')['utc'])
            bills.append(billcheck(d,m))
        assert starts==sorted(starts) and z['finished']>=max(starts)
        timing.append((m,c,k,min(starts),z['finished']))
    for m in 'QG':
        moments=sorted((a,b,c,k) for w,c,k,a,b in timing if w==m)
        assert [[c,k] for a,b,c,k in moments]==lk['schedule'][str(n)][m]
        assert all(a[1]<=b[0] for a,b in zip(moments,moments[1:]))
        for row in read(blind/'pack.json'):
            dest=blind/m/row['stamp']
            prompt,scheme=reader_prompt(row['domain'],row['text'])
            assert request(m,prompt,scheme,1500)==read(dest/'request.json')
            readers.append(billcheck(dest,m))
    assert len(bills)==post['counts']['calls'] and len(readers)==report['read_requests']
    assert post['counts']['invalid']==sum(len(i['bad']) for i in incidents)
    stats=dict(calls=len(bills),readers=len(readers),transport_failures=sum(i['retries'] for i in bills+readers),
        malformed=post['counts']['invalid'],interrupted=sum(v['status']!='done' for v in incidents),
        unresolved=sum(decisions[r['token']]['delivered'] is None for r in idx),pairs=expected-4,agree=report['agree'],text_agree=report['note_agree'])
    return stats,incidents
def commit(n):
    stats,incident=validate(n,'full')
    base=QC/str(n);manifest=base/'sealed-files.json'
    put(manifest,verified_files(n))
    note=dict(priority=sha(CORE.read_bytes()),next=n+1 if n<6 else None,lock=sha(LOCK.read_bytes()),revision=sha(REV.read_bytes()),batch=n,
        history=sha((QC/str(n-1)/'release.json').read_bytes()) if n>1 else None,
        catalogue=sha(manifest.read_bytes()),checks=stats,incidents=incident,
        scripts={k:sha((ROOT/k).read_bytes()) for k in ('masked_review.py','incident.py','primary_release.py','primary.py')})
    if not (base/'release.json').exists():put(base/'release.json',dict(utc=utc(),**note))
    r=read(base/'release.json')
    assert all(r[k]==v for k,v in note.items())
    print('batch',n,'sealed',len(read(manifest)),'files',fmt(stats),'next',r['next'])
def all_valid(last=6):
    verify2();prev=None
    assert read(CORE)['signature']==plan_digest()
    for n in range(1,last+1):
        p=QC/str(n);r=read(p/'release.json')
        assert r['priority']==sha(CORE.read_bytes()) and r['history']==prev and r['lock']==sha(LOCK.read_bytes()) and r['revision']==sha(REV.read_bytes())
        f=p/'sealed-files.json'
        assert r['catalogue']==sha(f.read_bytes()) and read(f)==verified_files(n)
        prev=sha((p/'release.json').read_bytes())
    return prev
if __name__=='__main__':
    if sys.argv[1]=='check':print('verified chain',all_valid(int(sys.argv[2])))
    else:commit(int(sys.argv[1]))
