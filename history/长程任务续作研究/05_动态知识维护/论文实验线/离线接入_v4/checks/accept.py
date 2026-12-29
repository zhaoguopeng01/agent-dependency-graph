"""Final offline gate. Writes only if --write. Never launches a scored case or an external client."""
from pathlib import Path
import sys,subprocess,tempfile,collections,math
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import *
from checks.frozen_cases import materials,rubric,P,freeze
def inventory(folder,pin=None):
    m=folder/'SHA256SUMS'
    if pin:require(digest(m.read_bytes())==pin,'manifest changed')
    rows=m.read_text().splitlines()
    for ln in rows:
        h,p=ln.split('  ',1);z=folder/p
        require(z.resolve().is_relative_to(folder) and not z.is_symlink() and digest(z.read_bytes())==h,p)
    return len(rows)
def sub(script,*args,venv=False):
    prefix=[str(ROOT/'.local/env/bin/python'),'-I','-B'] if venv else [sys.executable,'-I','-B','-S']
    run=subprocess.run(prefix+[str(ROOT/script),*args],capture_output=True,timeout=160)
    require(not run.returncode,str((script,run.stderr.decode()[-700:])))
    print(script,'OK',flush=True)
    return run.stdout.decode()
def counts(records,need):
    t=collections.Counter();d=materials()
    for k,items in records.items():
        for i,p in enumerate(P):
            r=items['drafts'][p];t['total']+=1
            key='need' if i in rubric()[k][2] else 'other'
            t[key]+=1
            if r['visible']=='changed':t['prompted_'+key]+=1
            if r['check']=='insufficient':t['insufficient']+=1
            for e in r['evidence']:
                text=''.join(d[k]['v2'][e['path']].splitlines(keepends=True)[e['lo']-1:e['hi']])
                require(e['excerpt']==text and e['authorize'] is False,'evidence mismatch')
                t['excerpts']+=1
    require(t['total']==t['insufficient'] and t['need']==need,'denominators')
    return dict(t)
def graph_cases():
    require(readjson(ROOT/'records/i5_preflight.json')==freeze(),'prior definition')
    main=readjson(ROOT/'results/02_g_observations.json');r=main['trace'][0]
    require(main['all_stats_equal'] and len(main['trace'])==3,'replicates')
    summary=main['summary']['cases']
    for k in r:
        for p,row in r[k]['drafts'].items():
            require(set(row['links'])==set(materials()[k]['v1']),'background links')
    outputs=[counts(row,13) for row in main['trace']]
    require(outputs.count(outputs[0])==3 and outputs[0]['prompted_need']==11 and outputs[0]['prompted_other']==21,'primary')
    sensitivity=readjson(ROOT/'results/03_g_sensitivity.json')
    q=sensitivity[0]['trace'][0]
    for k in r:
        for p,row in r[k]['drafts'].items():
            for key in ['links','dirty','visible','evidence']:require(q[k]['drafts'][p][key]==row[key],'nonread change')
    no_citation={k:v for k,v in r.items() if rubric()[k][0]!='inline'}
    alternative={k:v for k,v in r.items() if k not in ('08','16')}
    diff=readjson(ROOT/'results/05_g_pages.json')
    require(not diff['mismatch_changed'] and diff['counts']==dict(pages=160,visible=48,fresh_sources=15,fresh_byte_changes=15,hit=9,other=12),'paging')
    pairs=readjson(ROOT/'results/09_lineage.json')
    for k,v in pairs['by_mode'].items():
        require(v['trials']==4 and v['verbatim']==(4 if k.startswith('open') else 0) and
           not(v['other'] or v['total'] or v['restated']),'lineage')
    expanded=sensitivity[2]['trace'][0]
    require(sensitivity[2]['spec']==dict(noise=124,consume='small'),'scale')
    e=sensitivity[2]['summary']['cases']
    return dict(registered=outputs[0],without_explicit_path=counts(no_citation,8),exclude_whole_08_16=counts(alternative,11),
                exact_cases=[k for k,x in summary.items() if x['prompted']==x['expect_review']],
                missed_primary=[[k,i] for k,x in summary.items() for i in x['expect_review'] if i not in x['prompted']],
                missed_at128=[[k,i] for k,x in e.items() for i in x['expect_review'] if i not in x['prompted']],
                paging=diff['counts'],unchanged_if_no_read=True,paired=pairs['by_mode'])
def joint():
    x=readjson(ROOT/'results/08_host.json')
    mac=readjson(ROOT/'results/07_computation.json')
    for pin in [x['code'],mac['code_sha256']]:
        for p,v in pin.items():require(digest((ROOT/p).read_bytes())==v,'stale '+p)
    require(x['compute'] and mac['verdict']=='pass','no OS checks')
    require(len(set(z['host_id'] for z in x['runs']))==4 and {z['arm'] for z in x['runs']}==set('RFMG'),'scopes')
    keys=['starting','public','indexed','preview','final']
    unique=[]
    for i in range(3):
        for k in keys:
            one={z['stages'][i][k] for z in x['runs']}
            require(len(one)==1 and all(z['stages'][1]['prior_task'] for z in x['runs']),'scope drift')
            unique.append(one.pop())
    require(len({digest(z['first_receipts']) for z in x['runs']})==1,'same outputs')
    n=0
    for z in x['runs']:
        prev=z['host_id']
        for pos,event in enumerate(z['audit']):
            require(event['previous']==prev and pos==event['i'] and digest({k:v for k,v in event.items() if k!='hash'})==event['hash'],'hash chain')
            prev=event['hash'];n+=1
        require(set(z['first_receipts'])=={'1','3'} and not z['actual_experiment_usd'],'receipt billing')
        failures=[(e['stage'],e['detail']['action']) for e in z['audit'] if e['kind']=='failure']
        require(failures==[(1,'read')]*4+[(1,'submit'),(1,'write'),(2,'read')]+([(2,'review')] if z['arm']=='M' else [])+[(3,'submit'),(3,'write')],'unexpected failure')
        require(z['counters']['computation']==1 and z['counters']['received']==2,'coverage')
    F=next(r for r in x['runs'] if r['arm']=='F')['extras']['retrieval']
    require(F['degraded']==F['calls']['entity']==11 and not F['errors'],'fixed unresolved')
    return dict(hash_chained_entries=n,independent_processes=4,stage_cells=12,first_receipts=8,deliberate_missing=4,view_equalities=len(unique),
           expected_denials=sum(z['counters']['failure'] for z in x['runs']),negative_receipt_F_unresolved=F['degraded'],
           replay_receipt_chars=x['guardrails']['replay_sizes'],test_ledger_only=True)
def main():
    enforce()
    prep=ROOT.parent/'准备_v3_待审'
    h=inventory(prep,'8d3872a4aafa2ea70b8d78916c7c4d5bc6fcd8a729de75abd400e5955eb208e2')
    require(h==199,'preparation lock')
    sub('../准备_v3_待审/内部核验/只读核对冻结版.py')
    frozen=readjson(prep/'内部核验/冻结版清单.json')['trees']
    n=inventory(ROOT/'graph');sub('common/prepare_public.py')
    sub('retrieval/check.py');sub('mage/verify.py','--check')
    r=json.loads(sub('review/control_recheck.py'))
    require(r==readjson(ROOT/'retrieval/history/v4_2/independent_after.json'),'final deadline')
    sub('graph/verify_evidence.py');sub('graph/test_i5.py');sub('checks/lineage_pair.py')
    sub('checks/cost.py');sub('checks/positions.py')
    with tempfile.TemporaryDirectory() as tmp:
        name=str(Path(tmp)/'qa.json')
        sub('checks/encoder_qa.py','--save',name,venv=True)
        a,b=readjson(name),readjson(ROOT/'results/01_encoder.json')
        for o in (a,b):o['model'].pop('load_ms')
        require(a==b,'real encoder repeat')
    sub('checks/positive.py',venv=True)
    data=dict(phase='offline only, no generative calls or delivery scores',prep_files=h,
        g_lock={k:v['checked'] for k,v in frozen.items()},graph_adapter_files=n,graph=graph_cases(),host=joint(),
        arm_code={k:digest((ROOT/k/'adapter.py').read_bytes()) for k in ['retrieval','graph','mage']},
        sources={p.name:digest(p.read_bytes()) for p in sorted((ROOT/'results').glob('[01][0-9]_*.json')) if not p.name.startswith('11_')})
    path=ROOT/'results/11_acceptance.json'
    if '--write' in sys.argv:writejson(path,data)
    else:require(data==readjson(path),'final data drift')
    print('OK',data['host'],data['graph']['without_explicit_path'])
if __name__=='__main__':main()
