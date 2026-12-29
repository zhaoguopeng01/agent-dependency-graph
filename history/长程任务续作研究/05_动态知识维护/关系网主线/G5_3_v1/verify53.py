"""Canonical read-only qualification. Never use a historical launch script."""
from pathlib import Path
import os,sys,json,subprocess,statistics,re,tempfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inherit53 import *
MANIFEST=ROOT/'SHA256SUMS'
LEDGER=LINE/'版本台账_G5.3.md'
REG=LINE/'登记快照_v26.json'
PY313=Path.home()/'miniforge3'/'bin'/'python3'
def run(path,*,cwd=ROOT,exe=PY312):
    # Deliberately exclude client settings, tokens, proxy and model selection.
    safe={'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LANG':'en_US.UTF-8','TMPDIR':'/private/tmp'}
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g53_check_') as d:
        r=subprocess.run([str(exe),'-I','-B',str(path)],cwd=cwd,env={**safe,'HOME':d},
                         capture_output=True,timeout=240)
    assert r.returncode==0,(str(path),r.stderr.decode()[-1800:],r.stdout.decode()[-400:])
    return r.stdout.decode().strip()

def heritage():
    result={}
    for tag,path,cwd,exe in [('v24','verify52.py',BASE,PY313),('v25','recovery/verify.py',SUP,PY312)]:
        out=run(path,cwd=cwd,exe=exe)
        if tag=='v24':
            assert out.endswith('G5.2 local verification passed')
            row=json.loads(out.rsplit('\n',1)[0])
            assert row['manifest']==851 and row['current']=='G5.2 / v4.r2'
            result[tag]=dict(manifest=851,passed=True)
        else:
            row=json.loads(out.splitlines()[-1])
            assert row['sealed']==193 and row['charged_nanoUSD']==161980350
            result[tag]=dict(manifest=193,passed=True,archived_charge=row['charged_nanoUSD'])
    return result

def totals():
    costs=read(ROOT/'evidence/cost.json')['cost'];totals={}
    for name in ('old_full','old_once','old_list_basis_full','current_once','strict_next','strict_cold','new_cold','new_next'):
        pair=[x['profiles'][name] for x in costs.values()]
        sums={k:sum(v['counts'][k] for v in pair) for k in pair[0]['counts']}
        assert sums['index']+sums['descriptor']+sums['replayed']==sums['visible_components']
        totals[name]=dict(sums,**{k:sum(v['maintenance'][k] for v in pair)
             for k in ('original_loads','original_bytes','commits','scans','graph_logical','database')})
    totals['delta_only']={k:sum(x['flat'][k] for x in costs.values()) for k in ('text','reply','reads','originals')}
    assert [totals[m]['reply'] for m in ['old_full','old_once','new_next','delta_only']]==[7368,3235,2595,1914]
    assert [totals[m]['originals'] for m in ['old_once','new_next','delta_only']]==[56,20,20]
    assert [totals[m]['visible_components'] for m in ['old_once','current_once','new_next']]==[82008,80892,78210]
    t=read(ROOT/'evidence/timings.json')
    assert t['trials']==7 and len(t['timings'])==8
    for k,v in t['timings'].items():
        assert len(v)==7 and t['medians_ns'][k]=={m:statistics.median(i[m] for i in v) for m in v[0]}
    return totals

def score():
    results={}
    for path in ('tests/batch1.py','tests/batch2.py','tests/cost53.py','transport/verify53.py',
                 'tests/batch3.py','review/gate_review.py','review/context_review.py',
                 'review/owner_context_review.py','review/transport_review.py'):
        out=run(path)
        if path.startswith('review/') or path.startswith('transport/'):
            results[path]=json.loads(out)
        else:results[path]=dict(passed=True)
    data=results['review/gate_review.py']
    assert sum(x['submitted'] for x in data['history'].values())==42
    assert sum(x['admitted'] for x in data['history'].values())==34
    assert sum(x['legacy'] for x in data['history'].values())==24
    assert sum(x['wrong_passed'] for x in data['history'].values())==0
    assert results['review/context_review.py']['reconstructed']==225
    assert results['review/owner_context_review.py']['denied']==24
    u=results['review/transport_review.py']
    assert u['ok'] and not u['denied'] and sum(u['paired_fault_checks'].values())==20
    s=results['transport/verify53.py']
    assert s['ok'] and s['tests']==21 and s['real_calls']==0 and s['frozen_comparison']
    entry=json.loads(run('review/entry_review.py'))
    assert entry['ok'] and entry['simulated'] and not entry['real_calls']
    results['review/entry_review.py']=dict(passed=True)
    return results

def document_links():
    bad=[]
    for p in [*ROOT.rglob('*.md'),LEDGER]:
        if not p.is_file():continue
        for v in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            k=unquote(v.strip('<>').split('#',1)[0])
            if not k or '://' in k:continue
            file=(p.parent/k).resolve()
            if not MANIFEST.exists() and file in (REG,ROOT/'evidence/final.json'):continue
            if not file.is_file():bad.append([p.name,k])
    assert not bad,bad

def seal():
    assert MANIFEST.is_file() and not MANIFEST.is_symlink()
    files={k.relative_to(ROOT).as_posix() for k in ROOT.rglob('*') if k.is_file()
           and k!=MANIFEST and k.name!='.DS_Store' and '__pycache__' not in k.parts}
    entries=MANIFEST.read_text().splitlines()
    for row in entries:
        d,n=row.split('  ',1);p=ROOT/n
        assert p.resolve().is_relative_to(ROOT) and not p.is_symlink() and sha(p)==d
        files.remove(n)
    assert not files,files
    v=read(REG)
    assert v['上一登记']=='登记快照_v25.json' and v['版本']=='G5.3' and v['接入版本']=='v4.r3'
    assert v['封存条数']==len(entries) and v['默认切换']==v['正式基准']==False
    assert v['本轮真实请求']==v['本轮实际计量_纳美元']==0
    assert v['累计计量_纳美元']==read(LINE/'登记快照_v25.json')['累计计量_纳美元']
    for n,k in v['核对'].items():assert sha(LINE/n)==k,n
    assert v['核对']['G5_3_v1/SHA256SUMS']==sha(MANIFEST)
    return len(entries)

def copy_without_entry(result):
    return {**result,'local':{k:v for k,v in result['local'].items() if k!='review/entry_review.py'}}

def main():
    if not (__debug__ and sys.dont_write_bytecode and sys.flags.isolated):raise SystemExit('Use -I -B')
    if sys.version_info[:3]!=(3,12,2):
        assert not PY312.samefile(sys.executable)
        os.execv(str(PY312),[str(PY312),'-I','-B',str(Path(__file__).resolve()),*sys.argv[1:]])
    assert sys.argv[1:] in ([],['--record'],['--preseal'])
    recording=sys.argv[1:]==['--record']
    if not sys.argv[1:]:seal()
    else:assert not MANIFEST.exists()
    os.umask(0o077)
    origin=validate()
    frozen=ROOT/'evidence/mechanism_freeze.json'
    assert sha(frozen)=='a90afd10e767fce241408e25aea30f260e9dcd97d2d9ea660fc33ed329bff600'
    for k,d in read(frozen)['files'].items():assert sha(ROOT/k)==d,k
    for k,d in read(ROOT/'evidence/step1_pins.json').items():assert sha(ROOT/k)==d
    with ThreadPoolExecutor(max_workers=2) as pool:
        previous=pool.submit(heritage)
        local=score()
        print('Current local and independent checks passed',flush=True)
        inherited=previous.result()
    assert origin==validate()
    document_links()
    result=dict(version=VERSION,local=local,cost=totals(),inherited=inherited,previous_seals=origin,
        official_pair_complete=False,submitted_for_D5=False,paid_model_calls=0,charge_nanoUSD=0,client_runs=0)
    prior=ROOT/'evidence/integration_initial.json'
    assert sha(prior)=='d778ddfd7bb8887d9f745517df9d42a1de6310300cfb763bd315f207d4485c0b'
    first=read(prior)
    same=copy_without_entry(result)
    assert first==same,'pre-repair evidence no longer reproduced'
    p=ROOT/'evidence/final.json'
    if recording:save(p,result)
    assert result==read(p),'unexpected evidence difference'
    print(json.dumps(dict(passed=True,version=VERSION,inherited=inherited,files=seal() if not sys.argv[1:] else 'pre-seal',
            current=sha(p),no_client=True,no_model=True),ensure_ascii=False))
if __name__=='__main__':main()
