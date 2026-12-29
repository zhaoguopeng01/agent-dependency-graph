"""Score the pilot without inference. Only --include-history opens historical controls."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
API = ROOT.parent/'02_模型接口'
ARCHIVE = ROOT.parent/'99_历史对照'
STEPS = [
    ('audit_input.py',), ('runner.py','verify'), ('analysis.py',),
    ('extra_dense.py','score'), ('diagnostics.py',), ('rule_replay.py','compare'),
    ('crosscheck.py',), ('score_iso.py',), ('selector_audit.py',), ('casebook.py',),
]
HISTORY_STEPS = [
    ('score_c1.py',), ('check_codex.py',), ('score_gpt_agent.py',),
    ('compare_interfaces.py',), ('evidence_rows.py',),
]
RESULTS = [
    'evaluation/independent.json','evaluation/statistics.json','evaluation/predictions.csv',
    'audit/dense_predictions.csv','audit/rank_per_checkpoint.csv','audit/recall_counts.csv',
    'audit/program/comparison.csv','audit/independent_scoring.json',
    'isolated_gpt/summary.json','isolated_gpt/predictions.csv',
    'audit/selection_check.csv','audit/case_data.json',
]
HISTORY_RESULTS = [
    'codex_review/scored.csv','codex_review/verification.json',
    'gpt_agent/summary.json','gpt_agent/predictions.csv','audit/interfaces.json',
    'audit/interfaces_outcomes.csv','audit/interfaces_match.csv','audit/comparison_data.json',
]
CHILD = """
import runpy,sys
def guard(event, args):
    if event.startswith(('socket.','subprocess.','os.exec','os.spawn','os.posix_spawn')) or event=='os.system':
        raise RuntimeError('Offline scoring blocked '+event)
sys.addaudithook(guard)
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
"""

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def stage_history(copy):
    """Stage only archived records and offline graders. Never extract or run old clients."""
    c1=json.loads((ARCHIVE/'codex_review/cohort.json').read_text())
    plan=ROOT/'gpt_agent/plan.json'
    c2=json.loads(plan.read_text())
    snapshots=ARCHIVE/'源码快照.zip'
    assert digest(snapshots)=='061ec477b176af12289cac31f6dd653bd6b0ac8277260abd3769f75107f0c8a5'
    with zipfile.ZipFile(snapshots) as z:
        assert all(name.endswith('.txt') for name in z.namelist())
        def archived_sha(name):
            return hashlib.sha256(z.read(name+'.txt')).hexdigest()
        assert archived_sha('codex_local.py')==c1['adapter_hash']
        assert archived_sha('codex_review.py')==c1['script_hash']
        for name,expected in c2['code'].items():
            if name in ('codex_local.py','gpt_agent.py'):
                assert archived_sha(name)==expected
            else:
                assert digest(copy/name)==expected
    # Only the frozen assignment schedule lives in the original pilot directory.
    (copy/'gpt_agent').mkdir()
    shutil.copy2(plan,copy/'gpt_agent/plan.json')
    shutil.copytree(ARCHIVE/'gpt_agent/run',copy/'gpt_agent/run')
    (copy/'codex_review').mkdir()
    shutil.copy2(ARCHIVE/'codex_review/cohort.json',copy/'codex_review/cohort.json')
    for row in c1['cases']:
        key='codex_review/obs%02d'%row['seq']
        shutil.copytree(ARCHIVE/key,copy/key)
    for filename, in HISTORY_STEPS:
        shutil.copy2(ARCHIVE/'复算'/filename,copy/filename)
    assert not any((copy/f).exists() for f in ('codex_local.py','codex_review.py','gpt_agent.py','cli_preflight.py'))

def run(include_history=False):
    if not __debug__:
        raise RuntimeError('Enable Python assertions')
    locks=json.loads((ROOT/'experiment.lock.json').read_text())['hashes']
    if not all(digest(ROOT/file)==sha for file,sha in locks.items()):
        raise RuntimeError('Original input or protocol hash mismatch')
    steps=STEPS+(HISTORY_STEPS if include_history else [])+[('runner.py','verify')]
    expected={f:digest(ROOT/f) for f in RESULTS}
    if include_history:
        expected.update({f:digest(ARCHIVE/f) for f in HISTORY_RESULTS})
        baseline=json.loads((ARCHIVE/'清理前复算记录.json').read_text())
        assert expected==baseline['results_sha256']
    with tempfile.TemporaryDirectory(prefix='pilot-offline-') as tmp:
        copy=Path(tmp)/ROOT.name
        def ignore_result(folder,names):
            omit={'__pycache__','.git','gpt_agent','codex_review','offline_verification.json','current_verification.json'}
            return [name for name in names if name in omit or
                    (Path(folder)/name).relative_to(ROOT).as_posix() in RESULTS+HISTORY_RESULTS]
        shutil.copytree(ROOT,copy,ignore=ignore_result)
        shutil.copytree(API,Path(tmp)/API.name,ignore=shutil.ignore_patterns('.runtime','__pycache__','pinned-schema'))
        if include_history:
            stage_history(copy)
        else:
            assert not (copy/'codex_review').exists() and not (copy/'gpt_agent').exists()
        for args in steps:
            result=subprocess.run([sys.executable,'-B','-c',CHILD,*args],cwd=copy,
                                  capture_output=True,text=True,timeout=150)
            if result.returncode:
                raise RuntimeError(str(args)+' failed. '+result.stderr[-1400:])
        actual={f:digest(copy/f) for f in expected}
        failed=[f for f in expected if expected[f]!=actual[f]]
        if failed:
            raise RuntimeError('Bytes differ: '+repr(failed))
        report=dict(utc=datetime.now(timezone.utc).isoformat(),passed=True,
                    scope='S1 and C3 offline scoring'+(' with separate C1/C2 controls' if include_history else ''),
                    included_history=include_history,python=sys.version.split()[0],steps=steps,
                    inputs=digest(ROOT/'experiment.lock.json'),results_sha256=actual,script_sha256=digest(Path(__file__)))
        receipt='offline_verification.json' if include_history else 'current_verification.json'
        (ROOT/'audit'/receipt).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print('Offline scoring passed.',len(steps),'steps,',len(expected),'outputs identical. History:',include_history)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-history',action='store_true',help='Also score the archived C1 and C2 controls offline')
    run(parser.parse_args().include_history)
