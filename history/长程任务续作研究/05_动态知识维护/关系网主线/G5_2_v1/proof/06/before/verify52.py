"""Local integrity and reproducibility check, no model, app, login or build needed."""
import sys,os,re,json,hashlib,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent
D=ROOT/'proof/05/final'
def get(p):return json.loads(p.read_bytes())
def pin(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
            and '__pycache__' not in p.parts and p.name!='.DS_Store' and p!=root/'SHA256SUMS'}
def manifest(p,root,closed=False):
    seen=set()
    for row in p.read_text().splitlines():
        digest,name=row.split('  ',1);current=root/name
        assert name not in seen and current.is_file() and not current.is_symlink(),name
        if closed:assert current.resolve().is_relative_to(root.resolve())
        assert pin(current)==digest,name
        seen.add(name)
    if closed:assert seen==files(root),seen^files(root)
    return len(seen)
def heritage():
    total=0
    for name,info in get(ROOT/'proof/00/parents.json').items():
        p=OLD/name
        assert pin(p/'SHA256SUMS')==info['manifest']
        n=manifest(p/'SHA256SUMS',p)
        assert n==info['count']
        total+=n
    for i in range(17,24):
        snapshot=get(OLD/f'登记快照_v{i}.json')
        assert snapshot['上一登记']==f'登记快照_v{i-1}.json'
        assert all(pin(OLD/k)==v for k,v in snapshot['核对'].items())
    assert total==324
    assert manifest(ROOT/'proof/00/plan.sha256',ROOT)==3
    return total
def freeze_info():
    n=manifest(ROOT/'SHA256SUMS',ROOT,closed=True)
    s=get(OLD/'登记快照_v24.json')
    assert n==s['封存条数'] and not s['默认切换'] and s['版本']=='G5.2'
    assert s['上一登记']=='登记快照_v23.json'
    for k,v in s['核对'].items():assert pin(OLD/k)==v,k
    return n
def command(*args):
    result=subprocess.run([sys.executable,'-I','-B',*args],capture_output=True,cwd=ROOT,check=True)
    return result.stdout.decode(),result.stderr.decode()
def checks(target,expected):
    out,err=command(*target)
    assert re.search(r'Ran '+str(expected)+r' tests? in ',out+err) and '\nOK' in out+err,target
def natural():
    sys.path.insert(0,str(ROOT/'independent'))
    from g52 import G52
    import nl_blind as b
    data=get(ROOT/'independent/nl_holdout.json')
    obj=get(ROOT/'independent/nl_final.json')
    assert b.frozen(D/'pins.sha256')==obj['pins']
    observed=[]
    for case in data['cases']:
        results=b.run(G52,case['input'],[s['after'] for s in case['checks']])
        for step,raw in zip(case['checks'],results,strict=True):
            observed.append(dict(case=case['id'],suite=case['suite'],score=b.evaluate(case['input'],step,raw)))
    assert [{k:r[k] for k in ('case','suite','score')} for r in obj['results']]==observed
    summary={k:b.summary([x['score'] for x in observed if x['suite']==k]) for k in ('main','stress')}
    assert summary==obj['summary'] and len(observed)==30
    assert sum(t['score']['hit'] for t in observed)==sum(t['score']['needed'] for t in observed)==43
    assert all(x['score']['material_pass'] and not x['score']['safety_errors'] for x in observed)
    assert sum(len(e['text']) for w in obj['results'] for e in w['raw']['result']['evidence'])==926
    z=json.loads(command('independent/nl_supervised_追加.py')[0])
    for q in [z,get(D/'nl_extra.json')]:
        assert len(q['turns'])==5 and len(q['fresh'])==4
        assert all(e['reopened']==e['expected_review'] and e['survives']!=e['expected_review'] for e in q['turns'])
        assert all(e['requested_conflict']==e['warning'] for e in q['fresh'])
    x=json.loads(command('independent/nl_scope_workflow.py')[0])
    assert x==get(D/'nl_criteria.json')
    assert all(len(d['probe']['items'])==3 and d['probe']['items'][-1]['state']=='insufficient'
        and not d['probe']['can_authorize'] for d in x['diagnostics'])
    return summary
def check_local():
    checks(['-m','unittest','discover','-s','tests','-v'],38)
    for script,n in [('audit_core',25),('audit_admission',17),('audit_integration',39),('audit_integration_replay',2)]:
        checks(['independent/'+script+'.py'],n)
    first,log=command('gate1.py')
    assert 'Ran 43 tests' in log and 'Ran 22 tests' in log and json.loads(first)==get(D/'legacy.json')
    replay=json.loads(command('gate2.py')[0])
    old=get(D/'recorded.json')
    for k,run in replay['runs'].items():
        assert run['rows']==old['runs'][k]['rows'] and run['metrics']['watch']==old['runs'][k]['metrics']['watch']
    assert json.loads(command('independent/audit_core_cost.py')[0])==get(D/'pointer_cost.json')
    cost=json.loads(command('independent/audit_integration_cost.py')[0])
    for k in ('old_pass','new_pass','affected','original_d_changed_files','original_d_republish_all'):
        assert cost[k]==get(D/'external_cost.json')[k]
    return natural()
