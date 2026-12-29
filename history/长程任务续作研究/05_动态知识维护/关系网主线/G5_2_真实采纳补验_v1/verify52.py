"""Local integrity and reproducibility check, no model, app, login or build needed."""
import sys,os,re,json,hashlib,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent
D=ROOT/'proof/05/settled'
sys.path[:0]=[str(ROOT),str(ROOT/'lab')]
def stable(x):
    if isinstance(x,dict):return {k:stable(v) for k,v in x.items() if k!='ticket'}
    if isinstance(x,list):return [stable(v) for v in x]
    return x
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
    assert s['上一登记']=='登记快照_v23.json' and s['接入版本']=='v4.r2'
    assert s['研究入口']=='G5_2_v1/r2/entry.py' and s['核心冻结'] and s['审核项数']==25
    assert get(ROOT/'proof/07/report.json')['paid_calls']==0
    assert s['本轮实际计量_纳美元']==get(ROOT/'proof/04/adoption.json')['account']['confirmed_nanoUSD']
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
    obj=get(ROOT/('independent/nl_'+D.name+'.json'))
    assert b.frozen(D/'pins.sha256')==obj['pins']
    observed=[]
    for case in data['cases']:
        results=b.run(G52,case['input'],[s['after'] for s in case['checks']])
        for step,raw in zip(case['checks'],results,strict=True):
            observed.append(dict(case=case['id'],suite=case['suite'],score=b.evaluate(case['input'],step,raw)))
    assert [{k:r[k] for k in ('case','suite','score')} for r in obj['results']]==observed
    summary={k:b.summary([x['score'] for x in observed if x['suite']==k]) for k in ('main','stress')}
    assert summary==obj['summary'] and len(observed)==30
    def counts(t):
        labels=('needed','hit','with_sources','all_need','points','material_pass','extra_lines','reads','whole','chars')
        return tuple(sum(block['total'][k] for block in t.values()) for k in labels)
    first=get(ROOT/'independent/nl_first.json')
    assert counts(first['summary'])[:6]==(43,42,23,22,30,29)
    assert counts(summary)==(43,43,23,23,30,30,36,40,40,926)
    assert sum(t['score']['kind']=='empty' for t in observed)==6 and sum(t['score']['kind']=='limit' for t in observed)==1
    assert sum(t['score']['hit'] for t in observed)==sum(t['score']['needed'] for t in observed)==43
    assert all(x['score']['material_pass'] and not x['score']['safety_errors'] for x in observed)
    assert sum(len(e['text']) for w in obj['results'] for e in w['raw']['result']['evidence'])==926
    z=json.loads(command('independent/nl_supervised_追加.py')[0])
    for q in [z,get(D/'nl_extra.json')]:
        assert len(q['turns'])==5 and len(q['fresh'])==4
        assert all(e['reopened']==e['expected_review'] and e['survives']!=e['expected_review'] for e in q['turns'])
        assert all(e['requested_conflict']==e['warning'] for e in q['fresh'])
    x=json.loads(command('independent/nl_scope_workflow.py')[0])
    assert stable(x)==stable(get(D/'nl_criteria.json'))
    assert all(len(d['probe']['items'])==3 and d['probe']['items'][-1]['state']=='insufficient'
        and not d['probe']['can_authorize'] for d in x['diagnostics'])
    return summary
def check_local():
    checks(['-m','unittest','discover','-s','tests','-v'],46)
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

def prior_checks():
    import verify_lab
    root=ROOT/'proof'
    # Each evidence snapshot has its own source. A later repair must not
    # silently become the cited implementation of an earlier recording.
    for k in ['qual4','final1','qual5']:
        prior=get(root/('03/'+k+'_pins.json'))
        for f,h in prior.items():
            old=root/'06/before'/f
            if k=='qual5':
                old=(root/'06/qual5_source'/Path(f).name if f in ['lab/controlled.py','lab/joint.py'] else ROOT/f)
            assert pin(old)==h,(f,k)
        y=verify_lab.campaign(k,current=False)
        assert y['cases']==28 and y['summary']['denials']==2 and not y['stderr']
        if k=='qual4':assert y==get(root/'04/dry.json')['checks']
        if k=='qual5':assert y==get(root/'06/qual5.json')['checks']
    assert manifest(root/'04/live_pins.sha256',ROOT)==7
    for order,archive in [('04/preflight.sha256',{'lab/verify_lab.py':root/'05/qualified/sources/verify_lab.py'}),
                          ('06/cutoff.sha256',{'proof/04/budget.jsonl':root/'06/first.jsonl'})]:
        for row in (root/order).read_text().splitlines():
            h,k=row.split('  ',1)
            assert pin(archive.get(k,ROOT/k))==h,k
    assert get(ROOT/'build/build.json')==get(D/'binary_check.json')==get(root/'07/binary-final.json')
    b=get(D/'binary_check.json')
    assert len(b['changed'])==4 and b['files']==11274 and b['archive']==pin(OLD/'G5_1_Codex源码接入_v2'/'codex-0.179.0-g51-source.tar.gz')
    assert b['patch']==pin(ROOT/'build/changes.patch') and b['changed']['codex-rs/core/src/g52.rs']['new']==pin(ROOT/'build/g52.rs')
    assert b['dep_archive_count']==1347 and all(m['signature_verified'] for m in b['binaries'].values())
    assert 'Verified G5.1' in (D/'parent.log').read_text()
    assert manifest(D/'pins.sha256',ROOT)>=25
    assert json.loads(command('baseline52.py')[0])==get(D/'old.json')
    assert get(D/'old.json')==get(root/'00/baseline.json')
    checks(['proof/04/check_meter.py'],5)
    checks(['repair/challenges.py'],18)
    assert manifest(root/'06/recovery.sha256',ROOT)==4
    sys.path.insert(0,str(ROOT/'repair'))
    import bench_restore
    trial=get(root/'06/recovery.json')
    assert not trial['contact_model'] and trial['comparison']==bench_restore.check(trial['raw'])
    assert not trial['comparison']['admit'] and trial['checks']==bench_restore.exercise()
    assert manifest(ROOT/'proof/06/paid-freeze.sha256',ROOT)==21
    assert manifest(ROOT/'proof/01/blind.sha256',ROOT/'proof/01/pre')==5
    docs=get(ROOT/'independent/nl_r1_review.json')
    assert all(pin(ROOT/k)==h for k,h in docs['pins'].items())
    assert len(docs['records'])==7 and all(not r['authorizes'] for r in docs['records'])
    assert [r['outcome'] for r in docs['records']].count('insufficient')==2

def request_endpoints(tag):
    import verify_lab as v
    from batch import freeze
    sys.path.insert(0,str(ROOT/'repair'))
    from audit_r1 import examine
    raw=v.campaign(tag)
    assert raw['cases']==28 and raw['summary']==dict(denials=2,cases=30,processes=53,requests=287,feeds=201) and not raw['stderr']
    assert raw['common']['tag']['common']==12 and raw['common']['plugin']['common']==10
    source=get(ROOT/'proof/03'/(tag+'_pins.json'))
    assert source==freeze()
    result=examine(tag)
    assert result['source_only']['overall']==get(ROOT/'proof/06/trace_qual5.json')['after']['overall']
    return raw,result

def doc_integrity(sealed=True):
    paper=(ROOT/'00_验收与决策.md').read_text()
    items=re.findall(r'^\|([GCV]\d\d) ',paper,re.M)
    assert items==[k+f'{i:02d}' for k,n in [('G',10),('V',6),('C',9)] for i in range(1,n+1)]
    assert len(re.findall(r'^\|\d+\. ',(ROOT/'03_复盘逐项落实.md').read_text(),re.M))==18
    for p in [*ROOT.glob('*.md'),OLD/'版本台账_G5.2.md']:
        if not p.exists():continue
        for name in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if name.startswith(('https://','#')):continue
            dst=p.parent/name.split('#')[0].strip('<>')
            if not sealed and dst.resolve() in (OLD/'登记快照_v24.json',ROOT/'SHA256SUMS',OLD/'版本台账_G5.2.md'):
                continue
            assert dst.exists(),(p.name,name)
    # No disclosure of path material in errors, only the artifact name.
    key=re.compile(rb'(?:sk-(?:proj-)?[a-zA-Z0-9_.-]{32,}|Authorization:\s*Bearer\s+[a-zA-Z0-9_\\.+/-]{20,})')
    for p in ROOT.rglob('*'):
        assert not p.is_symlink(),p.name
        if p.is_file() and p.name!='.DS_Store' and '__pycache__' not in p.parts:
            body=p.read_bytes()
            assert not key.search(body),p.name
            if p.suffix in ('.json','.jsonl') and ('proof' in p.parts or 'independent' in p.parts):
                assert not any(tag in body for tag in [b'OPENAI_API_KEY=',b'/private/tmp/g52key_',b'Bearer sk-']),p.name
def audit():
    import analyze52
    prior_checks()
    historical=heritage()
    natural_result=check_local()
    checks(['r2/test_lineage.py'],26)
    checks(['r2/test_scope.py'],17)
    assert manifest(ROOT/'independent/nl_r2_review.sha256',ROOT/'independent')>=20
    rollup=json.loads(command('repair/recheck_r2.py')[0])
    assert rollup==get(ROOT/'proof/07/report.json')
    assert rollup['qualification']['checks']['summary']==dict(denials=2,cases=30,processes=53,requests=287,feeds=201)
    assert rollup['views']==dict(emitted=187,malformed_tests=8)
    raw,final=request_endpoints('final2')
    for name in ('qual6',):
        other,original=request_endpoints(name)
        assert other['summary']==raw['summary'] and other['pins']==raw['pins'] and original['source_only']['overall']==final['source_only']['overall']
    assert final==get(D/'integrated.json')
    result=get(D/'report.json')
    arm='stopped' if result['live']['adopted'] is None else 'pair02'
    assert analyze52.stages('final2',D.name,arm)==result
    assert result['live']==get(ROOT/'proof/04/adoption.json')
    assert result['live']['account']['fee']['unresolved']==0
    if arm=='pair02':
        assert manifest(ROOT/'proof/06/paid-freeze.sha256',ROOT)>=9
        where=ROOT/'proof/04'/arm
        p=get(where/'publications.json')
        a,b=(get(where/(k+'.json')) for k in 'AD')
        assert p['completed']==(a['submitted_all'] and b['submitted_all'])
        assert p['A']==len(a['published'])-1 and p['D']==len(b['published'])-1
        assert p['full_match']==(p['A']==p['D']==5)
    return dict(previous=historical,unit=46,inherited=65,independent=83,work_lineage_and_scope=43,simulated_meter=5,receipt_tests=18,
       current='G5.2 / v4.r2',final_qualification=rollup['qualification']['checks']['label'],
       scope_probes=rollup['corrections'],equal_inputs=rollup['client']['equal']['common_requests'],
       equal_receipts=rollup['client']['equal']['common_replies'],review_attempts=rollup['client']['explicit_attempts']['observations'],
       confirmed=rollup['client']['explicit_attempts']['confirmed'],
       passages=sum(z['total']['hit'] for z in natural_result.values()),
       scenario_groups=raw['cases'],fresh=rollup['qualification']['checks']['summary'],readers=rollup['client']['controls']['commands'],
       actual_nanoUSD=result['live']['account']['confirmed_nanoUSD'],paired=arm=='pair02')

def main():
    if not __debug__:raise SystemExit('Verification requires assertions enabled.')
    assert sys.argv[1:] in ([],['--before-seal'])
    sealed=not sys.argv[1:]
    if sealed:n=freeze_info()
    result=audit()
    doc_integrity(sealed)
    if sealed:
        assert get(ROOT/'proof/04/cleanup.json')=={'temporary_key_removed':True,'private_container_removed':True}
        assert get(D/'cleanup.json')=={'build_dir_removed':True,'pinned_binaries_checked':True}
        assert freeze_info()==n
        result['manifest']=n
    print(json.dumps(result,ensure_ascii=False,indent=1))
    print('G5.2 local verification passed' if sealed else 'Pre-seal verification passed (release manifest not checked).')
if __name__=='__main__':main()
