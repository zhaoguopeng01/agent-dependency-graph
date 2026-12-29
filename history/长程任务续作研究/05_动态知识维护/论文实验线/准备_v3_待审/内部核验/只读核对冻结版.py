"""Read file checksums only. Do not import the research or client modules."""
from pathlib import Path
import json,hashlib,argparse
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]/'关系网主线'
LOCK=HERE/'冻结版清单.json'
PINS={
'G5_3_v1':'206711f60c396b55374a5b16f381273ff54089aa4d1fbbb377ac1fd13fe8cba4',
'G5_2_v1':'5d29536c20864bdc4a800c41e678b740da446c73423e2af1a57d1ad3f78a527a',
'G5_1_v1':'48b456ccd5c91bfa0203130d5911816c93b42f1505ffa6710b60e5e4bd5a7141',
'G5_独立局部验证_v1':'a39c9b2e85da8ae2edb586f639a257023f7cb8d715446a8e50a0e9962ac33ba0',
'G5_v1':'a8ab8fc313bc320dc07a8ca4adf59afc2d2b17571b9bfd7ef6601b7623028939',
'G4_rc14_v1':'a13e3a89d92a301c7ffcaa898dde4f7434f4bae4ac4b09145570e3c81dfcb646'}
REG='84e8983c55c23ddf350897d8625679e2c01493bdcfdb40eca7c5dc92ac6471b3'
def check(p,h):
    if p.is_symlink() or not p.resolve().is_relative_to(ROOT.resolve()) or hashlib.sha256(p.read_bytes()).hexdigest()!=h:
        raise ValueError(str(p))
def read():
    record=ROOT/'登记快照_v26.json'
    check(record,REG)
    data=json.loads(record.read_bytes())
    checks={}
    for name,code in PINS.items():
        target=ROOT/name
        manifest=target/'SHA256SUMS'
        check(manifest,code)
        files={}
        for line in manifest.read_text().splitlines():
            h,k=line.split('  ',1)
            if name!='G5_3_v1' and not k.endswith('.py'):continue
            if k in files or not (target/k).resolve().is_relative_to(target.resolve()):raise ValueError('path mismatch')
            check(target/k,h)
            files[k]=h
        if name=='G5_3_v1':
            available={p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file() and p!=manifest and p.name!='.DS_Store' and '__pycache__' not in p.parts}
            if available!=set(files) or len(files)!=45 or data['核对'][name+'/SHA256SUMS']!=code:raise ValueError('core inventory changed')
        checks[name]={'manifest':code,'checked':len(files),'scope':'all 45 entries' if name=='G5_3_v1' else 'listed .py only'}
    return dict(research_version='G5.3',registry_v26=REG,action='read only, no module execution',trees=checks)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--create',action='store_true')
    a=ap.parse_args();result=read()
    if a.create:
        with LOCK.open('x') as f:json.dump(result,f,indent=2,ensure_ascii=False);f.write('\n')
    elif json.loads(LOCK.read_text())!=result: raise ValueError('changed')
    print({k:v['checked'] for k,v in result['trees'].items()})
