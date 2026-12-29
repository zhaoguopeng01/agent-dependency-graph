"""Replay sealed observations, match the same prior files, verify tool isolation, and freeze actor outputs before scoring."""
from run import *
from allocate import save,INDEX
from office import ids,file_key
from collections import Counter
def test_case(k,redo=True):
 p=read(D/'allocation.json');t=p['tasks'][k]
 rows={arm:read(path(k,arm)/'final.json')for arm in ARMS}
 assert rows['full']['intro_sha']==rows['repeat']['intro_sha']
 assert rows['evidence']['attached']==[label(i)for i in t['packet']]
 assert rows['initial']['attached']==[label(t['initial'])]
 assert rows['fresh']['attached']==[] and not rows['fresh']['uses_history']
 assert all(rows[a]['uses_history'] for a in ['small','repeat','full','evidence'])
 prev=rows['initial']['answer']
 for a,r in rows.items():
    if redo:compute(k,a,0,True)
    assert not r['answer']['ops']
    assert r['turns']==1+len(r['trace'])
    allowed=ids(t,a,p['background'])
    assert r['records']==(len(allowed)if allowed is not None else 511962)
    home=path(k,a)
    use=set(r['attached'])
    for log in r['trace']:use.update(log['seen'])
    if allowed is not None:assert set(map(file_key,use))<=allowed
    if a=='initial':assert not set(t['packet'])&set(map(file_key,use))
    for j in range(r['turns']):
        loc=home/f'turn-{j+1:03d}'
        req=read(loc/'request.json')
        out=read(loc/'result.json')
        validate(out)
        assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
        text=req['messages'][0]['content']
        assert t['question']in text and req['model']==MODEL
        if r['uses_history']:
            assert ('Previous work in this case (retained verbatim):\n'+prev['memo']+'\n'+text_outputs(prev)['action.json'])in text
        if j==0:
            before=text.rsplit('\nRequest the next operations or deliver the complete files.',1)[0]
            assert hashlib.sha256(before.encode()).hexdigest()==r['intro_sha']
        if j==r['turns']-1:assert json.loads(out['choices'][0]['message']['content'])==r['answer']
 return sum(r['turns'] for r in rows.values())
def audit(seal=False,all_replay=False):
 lk=guard();st=status(lk)
 complete=st['complete']//6;keys=[k for k,a in lk['schedule']if a=='initial'][:complete]
 if seal:
    assert st['cursor']=='complete'
    assert checksum(INDEX)==read(D/'index.json')['sha256']
    assert len(keys)==27 and not list((D/'runs').rglob('*.part'))
 receipts=D/'sealed'/'verified'
 for k in keys:
    at=receipts/(k+'.json')
    if at.exists() and not all_replay:
        for f,h in read(at)['files'].items():assert checksum(D/f)==h
        continue
    n=test_case(k)
    files={str(f.relative_to(D)):checksum(f)for f in sorted((D/'runs'/k).rglob('*'))if f.is_file()}
    save(at,{'calls':n,'files':files})
 if seal:
    assert sum(read(receipts/(k+'.json'))['calls'] for k in keys)==st['issued']
    files={str(path(k,a).relative_to(D)/name):checksum(path(k,a)/name)for k,a in lk['schedule'] for name in ['memo.md','action.json','final.json']}
    save(D/'sealed'/'predictions.json',files)
    print('sealed',len(files),checksum(D/'sealed'/'predictions.json'))
 print('verified projects',len(keys),st)
if __name__=='__main__':audit('--seal'in sys.argv,'--all'in sys.argv)
