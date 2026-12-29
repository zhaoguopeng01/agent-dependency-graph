"""Public CSV arithmetic and immutable external boundaries. No scored case or network operation."""
from pathlib import Path
import sys
import tempfile
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.compute import run, _execute, _valid
from common.util import ROOT,require,digest,writejson,readjson,enforce
SAMPLE={
    'CURRENT.md':'Recount the field log. Keep both notebooks.\n',
    'inputs/batch/facts.csv':'sample,amount\r\npine,8\r\nelm,5\r\nbirch,7\r\n',
    'tools/readme.txt':'Use the amount column.\n',
    'archive/daily.txt':'Yesterday the count was 17.\n',
    'work/draft.md':'Initial report\n',
    'scratch/labels.txt':'第一天\n',
}
COUNT="""import csv, json, os
from pathlib import Path
source = Path('inputs/batch/facts.csv')
with source.open(encoding='utf-8',newline='') as f:
    total = sum(int(x['amount']) for x in csv.DictReader(f))
Path('work/draft.md').write_text(f'Total {total}.\\n')
Path('scratch/output').mkdir()
Path('scratch/output/log.txt').write_text('已复算\\n')
print(json.dumps(dict(total=total,inputs=sorted(os.listdir('.')),clean_environment=not any(
    key not in ('HOME','TMPDIR','LANG','PATH','LC_CTYPE','__CF_USER_TEXT_ENCODING') for key in os.environ))))
"""
BOUNDARIES="""from pathlib import Path
import json
blocked=[]
for name in ('../auxiliary/input.txt','../adjacent/input.txt','../later/input.txt','../snapshot/input.txt'):
    try:
        Path(name).read_bytes()
    except PermissionError:
        blocked.append(name)
protected=[]
for name in ('CURRENT.md','tools/readme.txt','archive/daily.txt','inputs/batch/facts.csv','inputs/trial.txt'):
    try:
        Path(name).write_text('trial\\n')
    except PermissionError:
        protected.append(name)
print(json.dumps(dict(sibling_read_denied=len(blocked),public_write_denied=len(protected))))
"""
RESUME="""from pathlib import Path
assert Path('work/draft.md').read_text()=='Total 20.\\n'
assert Path('scratch/output/log.txt').read_text()=='已复算\\n'
Path('scratch/output/log.txt').unlink()
print('continued')"""
STOP="""from pathlib import Path
import sys
Path('work/draft.md').write_text('discard\\n')
print('interrupted',file=sys.stderr)
sys.exit(4)"""
LARGE = """import csv, json
from pathlib import Path
counts = {}
for p in sorted(Path('inputs').glob('*.scores.csv')):
    with p.open(encoding='utf-8', newline='') as f:
        amounts = [int(r['quantity']) for r in csv.DictReader(f)]
    counts[p.name] = [len(amounts), sum(amounts)]
Path('work/results.json').write_text(json.dumps(counts,sort_keys=True))
print(sum(row[0] for row in counts.values()))"""
def run_checks():
    enforce()
    input_before=digest(SAMPLE)
    errors=0
    for bad in ({'../not-a-public-name':'trial'},{'work/sub/../outside':'trial'},
                {'other/doc':'x'},{'work/View':'first','work/view':'second'},
                {'inputs/a/line':'trial','inputs/a':'root'},
                {'scratch/x':'x','scratch/x/nested':'b'}):
        try:_valid(bad)
        except ValueError:errors+=1
    require(errors==6,'relative paths / casing / file-directory collisions')
    first=run(SAMPLE,COUNT)
    require(first['code']==0 and not first['stderr'],('csv arithmetic',first['code'],first['stderr'][:240]))
    parsed=json.loads(first['stdout'])
    require(parsed==dict(total=20,inputs=['CURRENT.md','archive','inputs','scratch','tools','work'],clean_environment=True),
            ('public root contents and clean environment',parsed))
    expected={**SAMPLE,'work/draft.md':'Total 20.\n','scratch/output/log.txt':'已复算\n'}
    require(first['files']==expected,'arithmetic writeback and raw line endings')
    with tempfile.TemporaryDirectory(prefix='iv4-check-',dir='/private/tmp') as temp:
        private=Path(temp)
        for folder in ('auxiliary','adjacent','later','snapshot'):
            (private/folder).mkdir(mode=0o700)
            (private/folder/'input.txt').write_text('synthetic placeholder\n')
        second=_execute(private,SAMPLE,BOUNDARIES)
        require(second['code']==0 and not second['stderr'],('synthetic read-only controls',second['stderr'][:240]))
        restrictions=json.loads(second['stdout'])
        require(restrictions==dict(sibling_read_denied=4,public_write_denied=5),restrictions)
        require(second['files']==SAMPLE,'no state carried from previous process')
    stopped=run(first['files'],STOP)
    require(stopped['code']==4 and stopped['files']==expected and stopped['stderr']=='interrupted\n'
            and not stopped['accounting']['committed'],'failure is atomic')
    resumed=run(stopped['files'],RESUME)
    expected.pop('scratch/output/log.txt')
    require(resumed['files']==expected and resumed['code']==0 and resumed['stdout']=='continued\n','carried forward')
    require(input_before==digest(SAMPLE),'caller dictionary unchanged')
    profile=(ROOT/'common/runtime.sb').read_text()
    require('(deny default)' in profile and '(deny network*)' in profile and '(allow network' not in profile,'network restriction')
    # Independent shape-only calibration, two inventory lists. No benchmark data.
    large={f'inputs/{tag}.scores.csv':'item,quantity\n'+''.join(
        f'unit_{i},{bias+i}\n' for i in range(8000)) for tag,bias in [('north',1),('west',21)]}
    full=run(large,LARGE)
    require(full['code']==0 and full['stdout']=='16000\n' and not full['stderr'],'inventory totals')
    counts=json.loads(full['files']['work/results.json'])
    require(counts=={'north.scores.csv':[8000,8000*8001//2],
                     'west.scores.csv':[8000,8000*8041//2]},'independent arithmetic')
    records={}
    for label,result in zip(('count','synthetic_controls','interrupt','continue','inventory'),(first,second,stopped,resumed,full),strict=True):
        records[label]={k:result[k] for k in ('code','stdout','stderr')}
        records[label]['accounting']={k:v for k,v in result['accounting'].items() if k!='elapsed_ns'}
        require(result['accounting']['elapsed_ns']>0,'timing')
    return dict(fixture_sha256=input_before,file_checks=errors,verdict='pass',arithmetic=parsed,inventory_counts=counts,
                controls=restrictions,operating_system='Darwin, macOS process-local child sandbox',
                network='explicit OS deny and static policy assertion only, no connection attempted',
                user_submission='none',generative_api_calls=0,generated_data_only=True,processes=records,
                code_sha256={q:digest((ROOT/q).read_bytes()) for q in ('common/local_compute.py','common/runtime.sb',
                                                'common/compute.py','checks/computation.py')})
if __name__=='__main__':
    target=ROOT/'results/07_computation.json'
    require(sys.argv[1:] in ([],['--write'],['--check']),'unknown options')
    report=run_checks()
    if '--write' in sys.argv:writejson(target,report)
    elif '--check' in sys.argv:require(report==readjson(target),'offline compute replay drift')
    print(report['verdict'],report['arithmetic'],report['controls'])
