"""Recheck sealed artifacts + replay. No live readers, network calls or credentials."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).parent.resolve()))
from collect import *
from concurrent.futures import ThreadPoolExecutor

def validate():
    idx=ROOT.parent/'登记快照_v29.json'
    reg=json.loads(idx.read_bytes())
    for name,h in reg['核对'].items():
        file=ROOT.parent/name
        check(file.resolve()==file and file.is_relative_to(ROOT.parent) and sh(file)==h,name)
    inventory={}
    for row in (ROOT/'SHA256SUMS').read_text().splitlines():
        h,name=row.split('  ',1)
        file=ROOT/name
        check(file.resolve()==file and file.is_relative_to(ROOT) and file.stat().st_nlink==1
              and name not in inventory and sh(file)==h,name)
        inventory[name]=h
    check(len(inventory)==reg['封存条数'] and reg['版本']=='G5.5','release count')
    check((HERE/'verified.json').read_bytes()==(ROOT/'supervision/17_verified.json').read_bytes(),'supervision')
    chk=json.loads((HERE/'verified.json').read_bytes())
    check(chk['passed']==chk['total']==53 and chk['unchanged'],'tests')
    for fname,h in chk['hashes'].items():check(h==inventory[fname],fname)
    a=json.loads((HERE/'dual.json').read_bytes())
    for stem in ('g','plain'):
        measured=a[stem]['accepted']
        check(measured['correct_sets']==54 and measured['overall']['total']==215 and not measured['differences'],stem)
    check(all(not v['unrecovered'] and not v['final_extra'] for v in a['changes'].values()),'triage')
    d=json.loads((HERE/'diagnostic.json').read_bytes())
    check(not d['expanded']['accepted']['differences'],'expanded regression')
    follow=json.loads((HERE/'frozen.json').read_bytes())
    check(follow['scored']['overall']['total']==39 and not follow['scored']['differences'],'recheck')
    actions=follow['author']
    check(actions['6']['queues']['replace']==['d1'] and actions['7']['queues']['change']==['d1']
          and all(not x['queues']['basis_open'] and 'd2' in x['queues']['keep'] for x in actions.values()),'authored actions')
    return dict(design=sh(idx),count=len(inventory),pin=sh(ROOT/'SHA256SUMS'))
if __name__=='__main__':
    check(len(sys.argv)==1,'read-only invocation')
    before=validate()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for name in pool.map(run,suite):print('ok',name,flush=True)
    check(before==validate(),'drift')
    print('PASS',len(suite),before)
