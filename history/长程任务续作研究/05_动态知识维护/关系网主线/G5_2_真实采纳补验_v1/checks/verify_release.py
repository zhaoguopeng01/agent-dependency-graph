"""Final offline release verifier. No client, secret, or external call required."""
import re,sys,json,subprocess,os,hashlib
from pathlib import Path
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'checks'),str(H/'suppl')]
import verify_results as prior,assess,cutoff
from observe import get,sha
def required_files():
    selected=[]
    for f in H.rglob('*'):
        if f.is_symlink():raise AssertionError(f.name)
        if f.is_file() and '__pycache__' not in f.parts and f.name!='.DS_Store' and f!=H/'SHA256SUMS':
            selected.append(f.relative_to(H).as_posix())
    return sorted(selected)
def audit_docs():
    for p in [H/'01_补验事前判据.md',H/'02_接入与计费约定.md',H/'02a_中断处理与补充约定.md',H/'03_原始中断与逐期证据.md',H/'suppl/补充控制条件.md',H/'00_采纳验证与结论.md',H/'04_复验说明.md',H.parent/'版本台账_G5.2_采纳补验.md']:
        if not p.exists():continue
        for name in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if name.startswith(('https://','#')):continue
            dst=p.parent/name.split('#')[0].strip('<>')
            if dst.name in ('登记快照_v25.json','SHA256SUMS') and not (H/'SHA256SUMS').exists():continue
            assert dst.exists(),(p.name,name)
    check=re.compile(rb'sk-(?:proj-)?[a-zA-Z0-9_.-]{32,}|Authorization:\s*Bearer\s+[a-zA-Z0-9._+-]{20,}')
    for name in required_files():
        body=(H/name).read_bytes()
        assert not check.search(body),name
        if name.endswith(('.json','.jsonl','.log')):
            assert not any(x in body for x in [b'/Users/',b'/private/tmp/g52key_',b'/private/tmp/g52build_',b'Bearer sk-',b'OPENAI_API_KEY=']),name
def run():
    base=prior.check_source()
    cases=prior.tests()
    log=subprocess.run([sys.executable,'-I','-B','suppl/test_caps.py'],cwd=H,capture_output=True,check=True)
    assert b'Ran 8 tests in ' in log.stderr and b'\nOK' in log.stderr
    base['tests']=cases+8
    assert base['tests']==131
    check=cutoff.incident()
    assert check==get(H/'evidence/cutoff.json')
    s=check['A']['score']['summary']
    assert s['both_correct']==5 and s['strict_eligible']==4 and s['refs_covered']==s['refs_required']==13
    a=check['A']['observed'];assert a['readers']['denied']==2 and a['readers']['started']==0
    assert a['methods']['all public']==5
    assert [z['commit_request'] for z in a['periods']]==[5,7,9,11,13]
    assert any(z['request']==11 and 'actor.txt' in z['text'] and 'hold' in z['text'] for z in a['public_messages'])
    assert len(a['original_policy_queries'])==6 and all(not p['active_files_without_direct_read'] for p in a['periods'])
    assert a['periods'][3]['extra']==['archive/operations.md']
    result=assess.allchecks()
    if (H/'suppl/outcome.json').exists():assert get(H/'suppl/outcome.json')==result
    charge=result['account_prior_nanoUSD']
    if 'new_pair' in result:
        applied=result['new_pair']
        base['new_pair']=applied['publication']
        charge=applied['account']['total_nanoUSD']
        base['score']={k:applied['assessment'][k]['summary']['both_correct'] for k in 'AD'}
    base.update(account_nanoUSD=charge,pair02_full=False,pair02_A=s['both_correct'],
        shadow_previous=result['prior_opened_in_replay'],simulated_new_pair_requests=result['simulated_requests'])
    assert base['account_nanoUSD']<=3_000_000_000
    audit_docs()
    return base
def release():
    reg=get(H.parent/'登记快照_v25.json')
    assert reg['上一登记']=='登记快照_v24.json' and reg['版本']=='G5.2' and reg['接入版本']=='v4.r2'
    assert reg['核心冻结'] and not reg['默认切换'] and not reg['正式基准']
    for n,h in reg['核对'].items():assert sha(H.parent/n)==h,n
    assert get(H/'evidence/cleanup.json')==dict(key_removed=True,private_folder_removed=True,isolated_build_removed=True,identities_checked=True)
    assert (H/'suppl/outcome.json').is_file()
    assert (H/'00_采纳验证与结论.md').exists() and (H/'04_复验说明.md').exists()
    n=prior.manifest(H/'SHA256SUMS',H,True)
    assert n==reg['封存条数'] and n==len(required_files())
    return reg
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in ([],['preview'])
    if not sys.argv[1:]:release()
    overview=run()
    if not sys.argv[1:]:
        reg=release()
        assert reg['累计计量_纳美元']==overview['account_nanoUSD']
        overview['artifacts']=reg['封存条数']
    print(json.dumps(overview,ensure_ascii=False))

