"""Read-only acceptance. Recompute from frozen receipts. The model entrypoint is disabled."""
import sys,subprocess,unittest
from local11 import *
from subject11 import tr

def deny(*a,**k):raise RuntimeError('offline only')
tr.bridge.gpt_api.complete=deny
tr.bridge.gpt_api.core.invoke=deny

def same(f,x):
    require(json.loads(json.dumps(x,ensure_ascii=False))==read(ROOT/f),f+' result drift')
    print('ok',f,flush=True)
def seals(root):
    entries=(root/'SHA256SUMS').read_text().splitlines()
    listed=set()
    for row in entries:
        h,f=row.split('  ',1)
        require(f not in listed and pin(root/f)==h,f+' checksum')
        listed.add(f)
    if root==ROOT:
        actual={f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()
          and '__pycache__' not in f.parts and f.name not in ('SHA256SUMS','.DS_Store')}
        require(listed==actual,'inventory')
    return len(listed)

def receipts():
    threads=set();amount=0
    for m in ('old','new','focus'):
        y=read(ROOT/(m+'.lock.json'))
        for path,h in y.get('files',y.get('code')).items():require(pin(ROOT/path)==h,'frozen code')
        client=y.get('client',y.get('identity'))
        request=y.get('req',y.get('requests'))
        for k in ('9','wrong2','13'):
            for j in range(1,4):
                base=ROOT/'runs'/m/k/str(j)
                u=read(base/'usage.json');raw=read(base/'try1/answer.json')['raw'];a=raw['audit']
                require(raw['model']==client['name']=='gpt-6.2-sol' and a['effort']==client['effort']=='medium','drift')
                require(a['binary_sha256']==client['client'] and a['authentication']=='chatgpt','client')
                require(a['per_call_ephemeral'] and a['isolated_dynamic_tools'] and not a['inherited_sources']
                   and not a['tools_requested'] and not a['developer_instructions'] and not a['base_instructions'],'isolation')
                require(u['thread'] not in threads and request[k]==u['request_sha256'] and u['retries']==0,'usage')
                require(not read(base/'checked.json')['invalid'],'failure')
                threads.add(u['thread']);amount+=u['input']+u['output']
    require(len(threads)==27 and amount==63437 and len(list((ROOT/'runs').rglob('usage.json')))==27,'count')
    tech=read(ROOT/'transport/initial-pilot/try1/unresolved.json')
    require(not tech['events'] and not (ROOT/'transport/initial-pilot/try1/answer.json').exists(),'initial failure')
    print('receipts',len(threads),amount,flush=True)

def check():
    require(__debug__,'do not disable assertions')
    old=sum(seals(ROOT.parent/('G4_rc'+k+'_v1')) for k in ['4','5','6','7','8','8_S240422ed','9','10'])
    require(pin(ROOT.parent/'G4_rc8_S240422ed_v1/archive/brief.json')==read(P10/'版本记录.json')['原任务'],'brief')
    print('previous sealed files',old,flush=True)
    for v in (12,13):
        snap=ROOT.parent/f'登记快照_v{v}.json'
        if not snap.exists() and v==13 and not (ROOT/'SHA256SUMS').exists():continue
        for name,h in read(snap)['核对'].items():require(pin(ROOT.parent/name)==h,name)
    if (ROOT/'SHA256SUMS').exists():
        total=seals(ROOT)
        require(total==read(ROOT.parent/'登记快照_v13.json')['封存条数'],'sealed count')
        print('rc11 inventory',total,flush=True)
    receipts()
    import assess11,compare11,blind11,readback11,strata11,typed11,verified11
    import checklayout11,test_selective11,order11
    suite=unittest.defaultTestLoader.discover(str(ROOT),pattern='test_*11.py')
    r=unittest.TextTestRunner().run(suite)
    require(r.wasSuccessful(),'tests')
    same('layouts.lock.json',checklayout11.frozen())
    same('layout_result.json',checklayout11.report())
    same('order_result.json',order11.result())
    same('selective_result.json',test_selective11.report())
    same('sol_result.json',assess11.report())
    same('compare_result.json',compare11.report2())
    same('mask11.json',assess11.union_blind())
    same('mask_extra.json',compare11.additional())
    same('pincheck.json',readback11.build())
    same('blind_result.json',blind11.measure())
    same('strata_result.json',strata11.readout())
    same('typed_result.json',typed11.report())
    same('integrated_result.json',verified11.measure())
    print('all passed',flush=True)
if __name__=='__main__':check()
