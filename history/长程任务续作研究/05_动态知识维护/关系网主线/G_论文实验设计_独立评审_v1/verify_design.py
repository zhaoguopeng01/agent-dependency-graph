"""Offline design validation only. No engine, external APIs or task execution."""
from pathlib import Path
from hashlib import sha256
import json, os, re, subprocess, sys
from urllib.parse import unquote, urlsplit
ROOT=Path(__file__).resolve().parent
A=ROOT/'任务与统计'
if not __debug__:
    raise SystemExit("Assertions are required")
def verify_hashlist(directory):
    manifest=directory/'SHA256SUMS'
    expected={}
    for line in manifest.read_text().splitlines():
        digest,name=re.split(r'\s+\*?',line,maxsplit=1)
        target=(directory/name).resolve()
        assert target.is_relative_to(directory)
        assert target not in expected and target.is_file()
        assert sha256(target.read_bytes()).hexdigest()==digest, target.name
        expected[target]=digest
    actual={p for p in directory.rglob('*') if p.is_file() and p!=manifest and p.name!='.DS_Store' and '__pycache__' not in p.parts}
    assert set(expected)==actual,actual^set(expected)
    return len(expected)
def links():
    local,remote=0,set()
    for doc in ROOT.rglob('*.md'):
        for dest in re.findall(r'\[[^\]]*\]\(([^)\n]+)\)',doc.read_text()):
            url=urlsplit(dest.strip('<>'))
            if url.scheme=='https':
                remote.add(dest)
                continue
            assert url.scheme=='' and not url.path.startswith('/'),dest
            path=(doc.parent/unquote(url.path)).resolve()
            assert path.is_relative_to(ROOT.parent) and path.is_file(),(doc.name,dest)
            local+=1
    return local,len(remote)
def run_local(file):
    env={'PATH':'/usr/bin:/bin','LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8'}
    subprocess.run([sys.executable,'-I','-B',str(file)],check=True,cwd=file.parent,env=env,
                   stdout=subprocess.DEVNULL,timeout=90)
def verify_plan():
    d=json.loads((ROOT/'预登记草案.json').read_text())
    t=json.loads((ROOT/'设计核验.json').read_text())
    assert not d['model_authorized'] and not d['executable'] and not d['qwen'] and d['real_runs']==0
    assert d['stages']['P0']['model_requests']==0
    p=d['stages']['P1']
    assert p['arms']==['G','J','S'] and p['approval']=='not_authorized'
    assert p['blocks_planned']*p['cells_per_block']*len(p['arms'])==sum(p['batches'])==p['first_actions_max']==t['pilot']['all_decisions']==48
    assert p['with_L_first_actions_max']==t['pilot']['if_l_added_before_start']==64
    assert p['front_requests_if_two_per_action']==t['pilot']['max_front_calls_at_two_per_decision']==96
    assert p['with_L_front_requests_if_two_per_action']==2*p['with_L_first_actions_max']
    assert d['stages']['P3']['test_gate_order'][:2]==['G>J:Y','G>J:Z']
    assert d['stages']['P3']['sample_size'] is None
    assert all(v is None for v in d['pending_freeze_before_execution'].values())
    assert t['identifiability']['min_sign_p_all_four_independent_blocks_won']==.0625
    assert [r['first_n80'] for r in t['power']['power_sensitivity']]==[249,112,61]
if __name__=='__main__':
    counts=(verify_hashlist(ROOT),verify_hashlist(A))
    nlocal,nurls=links()
    scripts=[A/x for x in ('inventory.py','session_inventory.py','verify_structure.py','design_power.py')]
    scripts.extend([ROOT/'dc_inventory.py',ROOT/'设计核验.py'])
    for script in scripts:
        run_local(script)
    verify_plan()
    assert counts==(verify_hashlist(ROOT),verify_hashlist(A))
    print(json.dumps(dict(verified=True,files=counts[0],nested_included=counts[1],scripts=len(scripts),
                          local_links=nlocal,external_urls_count_only=nurls,no_engine_or_tasks=True,
                          model_calls=0),ensure_ascii=False))

