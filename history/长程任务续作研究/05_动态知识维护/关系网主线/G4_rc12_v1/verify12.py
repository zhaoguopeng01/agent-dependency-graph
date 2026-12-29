"""Read-only checks for the local candidate. No new inference or delivery."""
import json,unittest,re
from local12 import *
import verify11
from subject11 import tr
def deny(*a,**k):raise RuntimeError('offline verification')
def inventory():
    return {p.relative_to(HERE).as_posix():pin(p) for p in sorted(HERE.rglob('*'))
          if p.is_file() and '__pycache__' not in p.parts and p.name not in ('.DS_Store','SHA256SUMS')}
def check_links():
    for path in HERE.glob('*.md'):
        for url in re.findall(r'\]\(([^)\n]+)\)',path.read_text()):
            if not url.startswith(('http:','https:','#')):
                require((HERE/url.split('#')[0]).is_file(),url)
def receipts():
    old={read(f)['thread'] for f in (P11/'runs').rglob('usage.json')}
    ids=set();total=0
    invalid=read(HERE/'runs/9/1/try1/unresolved.json')
    require(not invalid['events'] and invalid['error']=='CLI closed unexpectedly','transport')
    require(not list((HERE/'runs').rglob('answer.json')),'uncounted answer')
    accepted=read(P11/'old.lock.json')['client']
    for f in HERE.rglob('usage.json'):
        d=f.parent
        u=read(f);raw=read(d/'try1/answer.json')['raw'];a=raw['audit']
        require(raw['model']==accepted['name'] and a['effort']==accepted['effort'] and
            a['binary_sha256']==accepted['client'] and a['authentication']=='chatgpt','client changed')
        require(a['per_call_ephemeral'] and a['isolated_dynamic_tools'] and not a['inherited_sources']
                and not a['tools_requested'] and not a['developer_instructions'] and not a['base_instructions'],'isolation')
        require(u['thread'] not in old|ids and u['retries']==0 and u['events']==1 and u['stop']=='stop','reused thread')
        ids.add(u['thread']);total+=u['input']+u['output']
    require(len(ids)==len(list(HERE.rglob('answer.json')))==21 and total==44819,'cost')
    return [len(ids),total]
def check(sealed=True):
    require(__debug__,'do not disable checks')
    before=inventory()
    require(pin(HERE/'01_理论论证与验收约定.md')==(HERE/'gate.sha256').read_text().split()[0],'gate')
    tr.bridge.gpt_api.complete=deny
    tr.bridge.gpt_api.core.invoke=deny
    parent=HERE.parent
    n=sum(verify11.seals(parent/f'G4_rc{k}_v1') for k in ('4','5','6','7','8','8_S240422ed','9','10','11'))
    require(n==2050,'parent seal')
    require(pin(parent/'G4_rc8_S240422ed_v1/archive/brief.json')==read(P11/'版本记录.json')['原任务'],'changed task')
    for v in (12,13,14) if sealed else (12,13):
        manifest=read(parent/f'登记快照_v{v}.json')
        for k,h in manifest['核对'].items():require(pin(parent/k)==h,k)
    if sealed:
        listed={}
        for line in (HERE/'SHA256SUMS').read_text().splitlines():
            h,name=line.split('  ',1);require(name not in listed,'duplicate');listed[name]=h
        require(listed==before and len(listed)==manifest['封存条数'],'inventory')
    check_links()
    verify11.receipts()
    import audit_text12,audit_layout12,audit_reverse12,audit_dual12,audit_use12,audit_network12,oracle12
    print('parent',n,'inventory',len(before),'rc12 calls and tokens',receipts(),flush=True)
    suite=unittest.defaultTestLoader.discover(str(HERE),pattern='test_*12.py')
    result=unittest.TextTestRunner().run(suite)
    require(result.wasSuccessful() and result.testsRun>=78 and not result.skipped,'tests')
    for name,m in [('text',audit_text12),('layout',audit_layout12),('reverse',audit_reverse12),
            ('dual',audit_dual12),('use',audit_use12),('oracle',oracle12),('integrated',audit_network12)]:
        r=json.loads(json.dumps(m.report(),ensure_ascii=False))
        require(r==read(HERE/(name+'_result.json')),'drift '+name)
        print('recomputed',name,flush=True)
    require(inventory()==before,'changed during offline verification')
    print('passed', 'sealed' if sealed else 'preflight',flush=True)
if __name__=='__main__':check()
