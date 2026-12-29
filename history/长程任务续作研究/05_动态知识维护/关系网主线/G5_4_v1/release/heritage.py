"""Separate compatibility check. No Codex bridge, launcher, external account or model."""
import sys,tempfile,subprocess,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source_check import check,prior,OLD,V4
prior()
for file in ('gate_review','context_review','owner_context_review'):
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g54_base_') as tmp:
        proc=subprocess.run([str(V4/'.local/env/bin/python3'),'-I','-B',str(OLD/'review'/(file+'.py'))],
             cwd=OLD,capture_output=True,timeout=150,
             env={'HOME':tmp,'TMPDIR':'/private/tmp','PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LANG':'en_US.UTF-8','TIKTOKEN_CACHE_DIR':str(V4/'.local/cache/bpe')})
        check(proc.returncode==0,proc.stderr.decode()[-800:])
        data=json.loads(proc.stdout)
        if file=='gate_review':
            hist=data['history']
            check(sum(v['admitted'] for v in hist.values())==34 and sum(v['wrong_passed'] for v in hist.values())==0,'gate')
            print('old task-specific path',len(hist),'trajectories, admitted 34, wrong 0')
        elif file=='context_review':
            check(data['reconstructed']==225,'reconstruction')
            print('original context reconstruction',data['reconstructed'])
        else:
            check(data['denied']==24,'review rejection')
            print('original owner-context rejection',data['denied'])
