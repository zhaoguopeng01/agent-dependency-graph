"""Network-free qualification and metering checker. No use of temporary files or executables."""
from pathlib import Path
import json,sys,hashlib,os,subprocess,re
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'checks'),str(H),str(H/'lab'),str(H/'r2'),str(H/'repair')]
from observe import get,report,E,PAIR,sha
from verify_lab import campaign
import joint
BASE=H.parent/'G5_2_v1'
def manifest(path,root,entire=False):
    names=set()
    for line in path.read_text().splitlines():
        h,n=line.split('  ',1)
        assert n not in names and not (root/n).is_symlink() and sha(root/n)==h,n
        names.add(n)
    if entire:
        assert names=={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
                       and p!=path and p.name!='.DS_Store' and '__pycache__' not in p.parts}
    return len(names)
def check_source():
    assert sha(H.parent/'登记快照_v24.json')=='7385874cd8c705a98d6baf2362c39d4b02437ff5c9150b7f2ae9f0f605f042be'
    for k,v in get(H.parent/'登记快照_v24.json')['核对'].items():assert sha(H.parent/k)==v,k
    assert manifest(BASE/'SHA256SUMS',BASE,True)==851
    pc=get(E/'preflight.json')
    assert all(sha(H/k)==v for k,v in pc['original_records'].items())
    frozen=manifest(H/'proof/06/paid-freeze.sha256',H)
    release=get(H/'proof/07/qual6_r2.json')
    assert release==get(H/'proof/07/qual6_closed.json')
    assert release['pins']==get(E/'control_pins.json')
    predecessor=get(BASE/'proof/07/final3_r2.json')
    assert release['pins'].keys()==predecessor['pins'].keys()
    altered=[k for k,v in release['pins'].items() if v!=predecessor['pins'][k]]
    assert set(altered)<={'build/build.json'}
    for k,h in release['pins'].items():assert sha(H/k)==h
    old,b=get(BASE/'build/build.json'),get(H/'build/build.json')
    assert b==get(E/'new_build.json')
    assert {k:v for k,v in b.items() if k!='binaries'}=={k:v for k,v in old.items() if k!='binaries'}
    assert b['files']==11274 and b['dep_archive_count']==1347 and len(b['changed'])==4
    assert all(z['signature_verified'] for z in b['binaries'].values())
    assert b['binaries']['research']['sha256']!=b['binaries']['original']['sha256']
    checks=campaign('qual6')
    assert checks['cases']==28 and checks['summary']==dict(cases=30,processes=53,denials=2,requests=287,feeds=201) and not checks['stderr']
    m=H/'proof/06'
    assert joint.audit(m/'integration4')==get(m/'integration4/audit.json')
    for k in 'AD':
        v=joint.verify_reader(get(m/'readers2'/f'{k}.json'))
        assert v['approved']==v['started']==3 and v['denied']==2
    mock=get(m/'mock2.json')
    assert mock['simulated'] and mock['actual_ledger_unchanged'] and not mock['model_calls'] and mock['A']==mock['D']
    assert get(E/'replay_D.json')['supplement']['running_channel']=='LinkedChannel'
    assert not any('stopped' in get(E/f'replay_{k}.json') for k in 'AD')
    return dict(inputs=frozen,modifications=altered,controls=checks['summary'])
def calculate():
    data=report()
    assert get(E/'actions.json')==data
    before=(BASE/'proof/04/budget.jsonl').read_bytes()
    ledger=(H/'proof/04/budget.jsonl').read_bytes()
    assert ledger.startswith(before) and before==(H/'proof/06/first.jsonl').read_bytes()
    rows=list(map(json.loads,ledger.splitlines()))
    assert len(rows)%2==0
    fees={'old':0,'A':0,'D':0}
    counts={'old':0,'A':0,'D':0}
    seenD=False;agreements={};peak=0
    for seq,(a,b) in enumerate(zip(rows[::2],rows[1::2]),1):
        assert a['event']=='reserve' and b['event']=='finish' and a['id']==b['id']==seq
        assert a['arm']==b['arm'] and a['index']==b['index'] and a['utc']<=b['utc']
        if seq>1:assert rows[2*seq-3]['utc']<=a['utc']
        k='old' if seq<=3 else a['arm']
        if k=='D':seenD=True
        if seenD:assert k=='D'
        assert a['index']==counts[k]+(3 if k=='A' else 0)
        u=b['usage'];t=u['input_tokens'];cached=u['input_tokens_details']['cached_tokens'];out=u['output_tokens']
        assert 0<=cached<=t and u['total_tokens']==t+out
        assert b['model']=='gpt-5.4-mini-2026-03-17' and b['status']=='completed'
        actual=750*t-675*cached+4500*out
        assert actual==b['charge'] and actual<=a['max'] and a['max']==750*(a['bytes']+32768)+4500*3072
        if k!='old':assert fees[k]+a['max']<=1488559800
        peak=max(peak,sum(fees.values())+a['max'])
        assert peak<=3000000000
        fees[k]+=actual;counts[k]+=1
        agreements[seq]=a['sha']
    assert fees['old']==11440200 and max(counts.values())<=21 and counts['old']==3
    assert sum(fees.values())==data['reference']['account']['confirmed_nanoUSD']
    assert fees['A']==data['reference']['account']['A']['nanoUSD'] and fees['D']==data['reference']['account']['D']['nanoUSD']
    for k in 'AD':
        z=get(PAIR/f'{k}.json')
        assert z['arm']==k and z['cleanup'] and z['track']=='tag'
        active=z['requests'][z['main_from']:]
        assert len(active)==counts[k]
        assert all(q['forward']['wire_sha']==agreements[q['billing_id']] for q in active)
        assert not any(q.get('billing_id') for q in z['requests'][:z['main_from']])
        assert not z['failures'] and not z.get('stopped')
        assert all(x['code']==0 for x in z['exits'])
        assert not any(z.get('unexplained_after_reader_check') for z in z['exits'])
    return dict(counts=counts,fees_nanoUSD=fees,total=sum(fees.values()),max_including_reservation=peak,
                complete=data['publications']['completed'],all_releases_match=data['publications']['full_match'])
def tests():
    targets=[(['proof/04/check_meter.py'],5),(['-m','unittest','discover','-s','tests'],46),(['r2/test_lineage.py'],26),
             (['r2/test_scope.py'],17),(['repair/challenges.py'],18),(['checks/test_witness.py'],11)]
    total=0
    for target,n in targets:
        p=subprocess.run([sys.executable,'-I','-B',*target],cwd=H,capture_output=True)
        text=(p.stdout+p.stderr).decode()
        assert not p.returncode and re.search(r'Ran '+str(n)+r' tests? in ',text) and '\nOK' in text, (target,text[-900:])
        total+=n
    return total
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in ([],['local'],['before-seal'])
    summ={'setup':check_source(),'tests':tests()}
    if sys.argv[1:]!=['local']:summ.update(calculate())
    if not sys.argv[1:]:
        assert all(get(E/'cleanup.json').values())
        version=get(H.parent/'登记快照_v25.json')
        for k,v in version['核对'].items():assert sha(H.parent/k)==v,k
        assert version['上一登记']=='登记快照_v24.json' and not version['默认切换']
        assert version['累计计量_纳美元']==summ['total']
        summ['files']=manifest(H/'SHA256SUMS',H,True)
        assert summ['files']==version['封存条数']
    print(json.dumps(summ,ensure_ascii=False))

