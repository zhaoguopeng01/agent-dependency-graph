from pathlib import Path as P
import json,hashlib,sys,tempfile,subprocess
sup=P(__file__).resolve().parent
base=sup.parent
arc=base.parent/'G4_rc8_S240422ed_v1'
def load(f):return json.loads(f.read_bytes())
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(t):return hashlib.sha256(t.encode()).hexdigest()
def packet(p):
    receipt=load(p/'receipt.json')
    for name,file in [('input','input.json'),('answer','answer.tsv'),('views','reads.jsonl')]:
        assert receipt[name]==h(p/file),p/file
    reads=[json.loads(x) for x in (p/'reads.jsonl').read_text().splitlines()]
    assert any(x['cmd']==['start'] for x in reads)
    assert float((p/'READY').read_text())<=min(x['time'] for x in reads)<=max(x['time'] for x in reads)<=receipt['at']
    with tempfile.TemporaryDirectory(dir=sup) as td:
        f=P(td)/'input.json'
        f.write_bytes((p/'input.json').read_bytes())
        for x in reads:
            response=subprocess.check_output([sys.executable,'-I','-B','-S',str(base/'control/reader.py'),*x['cmd']],cwd=td)
            assert response==x['result'].encode(),(p,x['cmd'])
    return {'path':str(p.relative_to(base)),'reads':len(reads),'visible_bytes':sum(len(x['result'].encode()) for x in reads),'receipt':receipt}
def check():
    pins=load(base/'task/lock.json')
    for name,value in pins.items():assert h(base/name)==value,name
    reg={n:v for v,n in [x.split('  ',1) for x in (arc/'SHA256SUMS').read_text().splitlines()]}
    text=''.join((arc/f'conditions/B{i}.md').read_text() for i in [1,2,3])
    for s in (base/'task/rubric.md').read_text().splitlines():assert s in text,s
    for name in [f'conditions/B{i}.md' for i in range(1,4)]+[f'archive/T{i}.json' for i in range(1,7)]+['archive/brief.json']:
        assert reg[name]==h(arc/name),name
    ids=set(); prev=''
    for i,n in enumerate([23,21,13,15,14,4],1):
        a=load(arc/f'archive/T{i}.json');assert len(a['arrival'])==n
        for r in a['arrival']:
            assert r['id'] not in ids and prev<r['utc'][:10]<=a['through']
            ids.add(r['id'])
        prev=a['through']
    path=base/'probes'
    for m in [path/'SHA256SUMS',*path.glob('attempt-*/SHA256SUMS')]:
        for row in m.read_text().splitlines():
            v,n=row.split('  ',1);assert h(m.parent/n)==v,n
    new=path/'attempt-zgkuryo0'
    summ=load(new/'summary.json')
    assert h(path/'probe55.py')==summ['script_sha256']==h(new/'probe55.py.snapshot')
    checks=[]
    for key in summ['scenarios']:
        checks+=load(new/f'{key}.json')['checks']
    assert len(checks)==77 and all(v['passed'] and v['expected']==v['observed'] for v in checks)
    d=base/'run/pre/G'
    roles=[packet(d/f) for f in ['1/write','2/action','2/basis','2/write']]
    for t in ['1','2']:
        s=d/t
        out=(s/'record.md').read_text()
        assert load(s/'end.json')['result']['text']==out==load(s/'draft.json')['text']
        assert digest(out)==load(s/'inspect.json')['head']
        assert load(s/'seal.json')['stage']==int(t)
        assert len(load(s/'inspect.json')['uses'])==2 and all(not u['confirmed'] for u in load(s/'inspect.json')['uses'])
    plan=load(d/'2/plan.json'); assert plan['complete'] and not plan['gaps']
    a=load(d/'2/action/input.json')['packet']
    assert plan['packets']==[a]
    assert load(d/'2/basis/input.json')['packet']==dict(a,items=a['items'][1:])
    x=load(d/'2/advice.json')
    assert x['ticket']==plan['ticket'] and x['requests']==2 and not x['authorizations']
    assert x['queues']['change']==['d1'] and x['queues']['keep']==['d2'] and x['items']['d2']['basis']['mode']=='stable'
    w=load(d/'2/write/input.json')
    assert w['history']==[(d/'1/record.md').read_text()] and len(w['notes'])==2
    assert '81%' in w['notes'][0] and '白样可继续使用' in (d/'2/record.md').read_text() and '蓝样不可继续使用' in (d/'2/record.md').read_text()
    return dict(lock=h(base/'task/lock.json'),lock_entries=len(pins),sources=len(ids),roles=roles,probes=len(checks),probe_manifest=h(path/'SHA256SUMS'),pre_snapshot={str(f.relative_to(d)):h(f) for f in sorted(d.rglob('*')) if f.is_file()})
if __name__=='__main__':print(json.dumps(check(),ensure_ascii=False,indent=1))
