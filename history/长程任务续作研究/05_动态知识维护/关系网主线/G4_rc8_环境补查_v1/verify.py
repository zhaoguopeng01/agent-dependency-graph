"""Read-only verification. No upstream code from either public dataset is run."""
from pathlib import Path
import csv,sys,subprocess,json,re,hashlib
from concurrent.futures import ThreadPoolExecutor
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parent/'G4_rc8_v1'))
import verify8

def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def seal():
    return ''.join(f'{digest(p)}  {p.relative_to(P).as_posix()}\n' for p in sorted(P.rglob('*')) if p.is_file()
                   and p!=P/'SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts)
def parents():
    for r in (P/'原始约定.sha256').read_text().splitlines():
        h,p=r.split('  ',1)
        assert digest(P/p)==h,p
    verify8.seal();verify8.audit()
    assert len(verify8.manifest().splitlines())==559
    print('G4-rc8.r1 559 parent files and original criteria OK')
def run(cmd):
    path=P/cmd[0]
    process=subprocess.run([sys.executable,'-B',str(path),*cmd[1:]],cwd=path.parent,text=True,capture_output=True)
    if process.returncode:raise RuntimeError((cmd,process.stdout[-350:],process.stderr[-900:]))
    print('OK',*cmd,flush=True)
def verify(fast=False):
    parents()
    paths=0
    for d in P.rglob('*.md'):
        for u in re.findall(r'\]\(([^)\n]+)\)',d.read_text()):
            if u.startswith(('https://','http://','#')):continue
            f=(d.parent/u.split('#')[0]).resolve()
            assert f.exists(),(d,u)
            paths+=1
    print('local links',paths)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,[['training/measure.py']+(['--fast'] if fast else []),['archive_screen.py'],['challenge/training_check.py'],['challenge/sky_check.py'],['exposure.py']]))
    def read(k):return json.loads((P/k).read_bytes())
    a=read('档案核对.json');b=read('training/measure.json');e=read('可得性与读量.json');z=read('challenge/training_check.json')
    assert len(a['windows'])==len(b)==len(z)==len(e['periods'])==6
    assert a['raw']==203 and a['matched']==90 and len(a['name_hits'])==19
    assert a['tests']['current_T6']==9 and len(a['tests']['invalid_from_T6'])==1
    assert a['examples']['4']['body_tokens']==1233
    assert b[-1]['total']['tokens']==20950229 and e['periods'][-1]['A_all_example']==91060
    lines=(P/'01_档案与查证成本.md').read_text().splitlines()
    table=(P/'challenge/training_反查.md').read_text().splitlines()
    for i,(x,y,d,k) in enumerate(zip(a['windows'],b,e['periods'],z),1):
        assert sorted(set(x['allow'])-set(a['windows'][i-2]['allow'] if i>1 else ()))==d['A_arrival']
        assert '|'+str(i)+'|'+str(x['new'])+' / '+str(x['all'])+'|'+'|'.join(f'{v:,}' for v in [
            x['tokens'],d['A_arrival_example'],d['A_with_direct_hits'],d['A_all_example'],d['B_latest_four_example'],
            y['total']['tokens'],y['total']['unique_tokens']])+'|' in lines
        assert f"|T{i}|{k['chron_script']} → {k['script']}|{k['last_log']}|{k['last_save']}|{max(k['full_done'])}|{k['files']['chronicles.md']:,}|{k['orig_tokens']:,}|" in table
    with (P/'原件清点.csv').open(encoding='utf-8-sig') as fp:
        r=list(csv.DictReader(fp));assert len(r)==90 and set(t['原件'] for t in r)==set(a['source'])
    keys=set(a['source'])
    for d in (P/'sky/科学核查.md',P/'challenge/sky_反查.md',P/'01_档案与查证成本.md',P/'00_准入把关.md'):
        assert set(re.findall(r'https://gcn.nasa.gov/circulars/(\d+)',d.read_text()))<=keys,d
    print('survey counts, daily inputs, eligibility links and reported tables OK')
if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    record=sys.argv[1:]==['--record']
    if not record:assert seal()==(P/'SHA256SUMS').read_text()
    verify(sys.argv[1:]==['--fast'])
    if record:
        with (P/'SHA256SUMS').open('x') as f:f.write(seal())
    assert seal()==(P/'SHA256SUMS').read_text()
    print('Survey seal OK:',len(seal().splitlines()),'files. No agent trials or new graph version.')

