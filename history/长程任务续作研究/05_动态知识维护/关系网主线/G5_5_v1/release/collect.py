"""Generate only release artifacts, never the blinded judgments or model inputs.
Use --generate before sealing. Later runs compare every archived byte."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,sys,tempfile,subprocess,json
ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'release'
OLD=ROOT.parent/'G5_4_v1'
def check(x,reason):
    if not x:raise AssertionError(reason)
def sh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inputs():
    pin={p:sh(p) for p in [ROOT/'g55.py',ROOT/'semantic55.py',ROOT/'compact55.py',*sorted((ROOT/'audit').glob('*'))] if p.is_file()}
    for row in (HERE/'before.sha256').read_text().splitlines():
        h,file=row.split('  ',1);check(sh(ROOT/file)==h,file)
    check(sh(ROOT.parent/'登记快照_v28.json')=='e13fe7e0739137fa676fd5c84579ee6ae31910fc3cb82f615e3177f6e096a620','v28')
    return pin
def run(spec):
    target,cmd=spec
    args=cmd.split();src=(ROOT/args[0]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        result=subprocess.run([sys.executable,'-I','-B','-S',str(src),*args[1:]],cwd=src.parent,capture_output=True,timeout=480,
            env={'HOME':tmp,'TMPDIR':tmp,'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LANG':'en_US.UTF-8'})
        check(result.returncode==0,(cmd,result.stderr.decode()[-650:],result.stdout.decode()[-450:]))
        raw=result.stdout
    if target:
        file=ROOT/target
        if '--generate' in sys.argv and file.parent==HERE:
            check(not (ROOT/'SHA256SUMS').exists(),'already sealed')
            file.write_bytes(raw)
        check(raw==file.read_bytes(),target+' differs from preserved record')
    return cmd
suite=[
 ('development55.json','verify55.py'),
 ('release/verified.json','supervision/verify_final55.py'),
 ('release/legacy55.json','release/inherit.py'),
 ('release/authorship.json','release/authorship.py'),
 ('release/frozen.json','release/frozen_check.py'),
 ('release/first.json','release/score.py'),
 ('release/dual.json','release/dual.py'),
 ('release/diagnostic.json','release/final_score.py final_g final_plain expanded'),
 ('release/expanded.json','release/expanded.py'),
 ('release/simulation.txt','simulation/run.py --check'),
 (None,'release/control.py'),(None,'release/packets.py'),(None,'release/axis.py'),
 (None,'release/joint_input.py'),(None,'../G5_4_v1/release/verify_all.py')]
if __name__=='__main__':
    before=inputs()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for name in pool.map(run,suite):print('ok',name,flush=True)
    check(before==inputs(),'source or model record drift')
