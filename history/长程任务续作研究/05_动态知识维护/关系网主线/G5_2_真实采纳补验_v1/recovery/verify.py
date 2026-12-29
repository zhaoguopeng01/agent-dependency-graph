"""Canonical offline verification of *incomplete* pair03 plus all prior trials.
No model, client, credential, new score, restart or remote operation.
"""
import os,sys,json,re,subprocess,hashlib
from pathlib import Path
H=Path(__file__).resolve().parents[1]
R=H/'recovery'
if __name__=='__main__' and sys.version_info[:3]!=(3,12,2):
    python=Path('/Library/Frameworks/Python.framework/Versions/3.12/bin/python3')
    if not python.is_file() or python.samefile(sys.executable):
        raise SystemExit('Full admission signature replay requires the original Python 3.12.2.')
    os.execv(str(python),[str(python),'-I','-B',str(Path(__file__).resolve()),*sys.argv[1:]])
sys.path[:0]=[str(H/'checks'),str(H/'suppl')]
import verify_release as base
from observe import get,sha,write
REG=H.parent/'登记快照_v25.json'
TRACK=H.parent/'版本台账_G5.2_采纳补验.md'
def execute(name,n=None):
    result=subprocess.run([sys.executable,'-I','-B',*name.split()],cwd=H,capture_output=True)
    text=(result.stdout+result.stderr).decode()
    assert not result.returncode,(name,text[-1100:])
    if n is not None:
        assert f'Ran {n} tests in ' in text and '\nOK' in text,(name,text[-450:])
    return n or 0
def trial_summary():
    earlier=base.assess.offline()
    cut=base.cutoff.incident()
    assert cut==get(H/'evidence/cutoff.json')
    prior=cut['A']['score']['summary']
    assert prior['both_correct']==5 and prior['strict_eligible']==4 and prior['refs_covered']==prior['refs_required']==13
    assert cut['D']['submitted']==0 and not cut['D']['executed']
    assert not cut['paired'] and cut['account']['confirmed_nanoUSD']==67622550
    assert base.prior.manifest(H/'suppl/prelive.sha256',H)>0
    assert base.prior.manifest(R/'prelive.sha256',H)==17
    execute('recovery/audit.py check')
    execute('recovery/diagnostic.py check')
    result=get(R/'result.json')
    summary={k:result['pair03']['assessment'][k]['summary'] for k in 'AD'}
    assert [summary[k]['both_correct'] for k in 'AD']==[5,4]
    books=result['all_books']
    assert books['totals']['turn_requests']==43 and books['unresolved']==0
    assert books['pair03_requests']=={'A':13,'D':12}
    return dict(original_controls=earlier,interrupted_before_search=result['pair03_initial'],
       last_real_attempt=result['pair03']['publication'],paired_completion=False,original_rubric=summary,
       prior_included=True,amount_nanoUSD=books['totals']['nanoUSD'],api_responses=books['totals']['turn_requests'],
       entry='recovery/verify.py',detail='recovery/result.json',diagnostic='recovery/diagnostic.json',
       interrupted_arm='D',restarted_after_commit=False,original_score_changed=False)
def verify(save=False):
    assert sys.version_info[:3]==(3,12,2) and __debug__
    source=base.prior.check_source()
    n=base.prior.tests()
    assert n==123
    for name,expected in [('suppl/test_caps.py',8),('recovery/test_bounds.py',11),('recovery/test_final.py',14)]:
        n+=execute(name,expected)
    assert n==156
    outcome=trial_summary()
    assert outcome['amount_nanoUSD']==161980350 and not outcome['paired_completion']
    path=H/'suppl/outcome.json'
    if save:write(path,outcome)
    assert get(path)==outcome
    assert get(H/'evidence/cleanup.json')==dict(key_removed=True,private_folder_removed=True,isolated_build_removed=True,identities_checked=True)
    assert get(H/'evidence/credential_closed.json')==dict(key_removed=True,private_folder_removed=True,identity_checked=True)
    base.audit_docs()
    for p in [R/'续跑约定.md',H/'05_逐期证据与成本.md']:
        if not p.exists():continue
        for name in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if not name.startswith(('https://','#')):assert (p.parent/name.split('#')[0].strip('<>')).exists(),(p.name,name)
    return dict(python='3.12.2',test_count=n,offline=source['controls'],previous_inputs=source['inputs'],
        controlled_arm_changes=source['modifications'],completed_pair=False,
        submitted={'A':5,'D':4},original_pass={'A':5,'D':4},strict={'A':0,'D':0},
        all_api_calls=43,charged_nanoUSD=outcome['amount_nanoUSD'],pair03_used={'A':13,'D':12},
        residues=0,terminal='local byte gate D T5',disposal=True)
def seal():
    assert not REG.exists() and not (H/'SHA256SUMS').exists()
    required=['00_采纳验证与结论.md','04_复验说明.md','05_逐期证据与成本.md','recovery/result.json','recovery/diagnostic.json',
      'recovery/verify.py','recovery/prelive.sha256','suppl/prelive.sha256','suppl/outcome.json','evidence/cleanup.json',
      'recovery/live/runA1/A.json','recovery/live/runD1/D.json','suppl/pair03/A.json',
      'proof/04/budget.jsonl','suppl/pair03/budget.jsonl','recovery/live/runA1/budget.jsonl','recovery/live/runD1/budget.jsonl']
    assert all((H/n).exists() for n in required) and TRACK.is_file()
    names=base.required_files()
    with (H/'SHA256SUMS').open('x') as f:
        for name in names:f.write(sha(H/name)+'  '+name+'\n')
    pinned=[H.parent/'登记快照_v24.json',H.parent/'版本台账_G5.2.md',H.parent/'G5_2_v1/SHA256SUMS',TRACK,H/'SHA256SUMS']+[H/n for n in required]
    check={k.relative_to(H.parent).as_posix():sha(k) for k in pinned}
    obj={'上一登记':'登记快照_v24.json','版本':'G5.2','核心冻结':True,'接入版本':'v4.r2','默认切换':False,'正式基准':False,
      '研究候选':'G5_2_v1/g52.py','研究入口':'G5_2_v1/r2/entry.py','评审':H.name+'/00_采纳验证与结论.md',
      '本次实验复核':H.name+'/recovery/verify.py','封存条数':len(names),'累计计量_纳美元':161980350,
      '相对v24新增_纳美元':150540150,'续跑新增_纳美元':88282800,'实际请求含历史':43,'补验完整配对':False,
      '工作范围':'独立 Codex 0.179.0，G5.2 v4.r2。保留四次中断。最后 A 交五期，D 交四期，第五期本地请求超过上限，未重跑。','核对':check}
    write(REG,obj)
def main():
    assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
    os.umask(0o077)
    assert sys.argv[1:] in ([],['prepare'],['preview'],['seal'])
    if not sys.argv[1:]:base.release()
    checks=verify(save=sys.argv[1:]==['prepare'])
    if sys.argv[1:]==['seal']:seal()
    if sys.argv[1:] in ([],['seal']):
        reg=base.release()
        assert reg['累计计量_纳美元']==checks['charged_nanoUSD']
        assert reg['相对v24新增_纳美元']==checks['charged_nanoUSD']-11440200
        assert reg['续跑新增_纳美元']==checks['charged_nanoUSD']-73697550
        checks['sealed']=reg['封存条数']
    print(json.dumps(checks,ensure_ascii=False))
if __name__=='__main__':main()

