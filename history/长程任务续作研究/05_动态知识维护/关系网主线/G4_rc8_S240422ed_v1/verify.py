"""Offline local audit. No web requests, live clients, new grades, answer changes, or regenerated timings."""
import sys,subprocess,hashlib,json,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from collections import Counter
P=Path(__file__).resolve().parent
G=P.parent
def pin(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(f):return json.loads(f.read_bytes())
def manifest():
    files=[x for x in sorted(P.rglob('*')) if x.is_file() and x!=P/'SHA256SUMS' and x.name!='.DS_Store' and '__pycache__' not in x.parts]
    assert not any(x.is_symlink() or x.name.endswith('.pending') for x in files)
    return ''.join(pin(f)+'  '+str(f.relative_to(P))+'\n' for f in files)
def program(spec):
    cmd=spec.split()
    out=subprocess.run([sys.executable,'-B',*cmd],cwd=P,text=True,capture_output=True)
    if out.returncode:raise AssertionError((spec,out.stdout[-520:],out.stderr[-1500:]))
    return (spec,out.stdout.strip().splitlines() or ['OK'])
def audit_judges():
    for i in (1,2,3):
        b=P/f'judge/B{i}';s=read(b/'decision.json')
        assert s['ok'] and s['stages']==[i*2-1,i*2]
        assert all(pin(P/k)==v for k,v in s['files'].items())
        lock=read(b/'blind_lock.json')
        assert all(pin(P/k)==v for k,v in lock['files'].items())
        for key in ('V','A'):
            rows=[read(b/f'{key}_{who}.json') for who in ('one','two')]
            common=read(b/'final_blind.json')[key];ref=read(b/'public/index.json')[key]
            assert sorted(common)==ref==sorted(rows[0])==sorted(rows[1])
            assert len(ref)==lock['agreement'][key+' total']
            a=sum(rows[0][x]['pass']==rows[1][x]['pass'] for x in ref)
            assert a==lock['agreement'].get(key+' agreement',0)
            for k in ref:
                answer=common[k]
                assert answer['stage']==read(b/f'public/{key}/{k}.json')['stage']==rows[0][k]['stage']==rows[1][k]['stage']
                assert answer['why'] and type(answer['pass'])==bool
                if key=='A' and answer['stage']=='T6':
                    assert all(type(r[k]['F'])==bool for r in [common,*rows])
    assert all(pin(P/k)==v for k,v in read(P/'conditions/B3.json')['review'].items())
def cpu():
    data=read(P/'method/paired_cpu.json')
    assert data['through']==6 and data['measured_pairs']==8 and data['measured_order']==['HG','GH']*4
    assert [s['stage'] for s in data['stages']]==list(range(1,7))
    ti=[]
    for q in data['stages']:
        t=q['stage'];g,h=[q['arms'][m] for m in 'GH']
        for m,a in zip('GH',[g,h]):
            path=P/'runs'/f'T{t}'/m
            assert a['status']==read(path/'result.json')['status']
            assert a['state_bytes']==(path/'state.json').stat().st_size
            assert len(a['thread_cpu_ns'])==8
            for r in a['thread_cpu_ns']:
                assert min(r.values())>=0 and r['total']==sum(r[k] for k in r if k!='total')
            for k,v in a['median_ms'].items():
                assert median(x[k] for x in a['thread_cpu_ns'])/1e6==v
        for k,v in q['paired_median_G_minus_H_ms'].items():
            assert median(a[k]-b[k] for a,b in zip(g['thread_cpu_ns'],h['thread_cpu_ns']))/1e6==v
        ti.append(round(q['paired_median_G_minus_H_ms']['total'],2))
    print('paired local CPU ms, G minus H',ti)
def links():
    count=0
    for doc in [p for p in P.rglob('*.md') if 'runs' not in p.parts]+[G/'版本台账.md',G.parent/'阶段进度.md',G.parent.parent/'README.md']:
        for name in re.findall(r'\]\(([^)\n]+)\)',doc.read_text()):
            if name.startswith(('https://','http://','#','mailto:')):continue
            target=(doc.parent/name.split('#')[0]).resolve()
            assert target.exists() and G.parent.parent in target.parents,(doc,name)
            count+=1
    print('local links',count)
def run():
    checks=['qa/precheck.py','qa/page_test.py','qa/span_check.py','qa/prefetch_test.py inspect','qa/transport.py inspect 6',
        'lineage_s.py inspect 3','access_s.py inspect 3','metrics_s.py inspect 3','photometry_s.py inspect 6','anchors_s.py inspect 3','economics_s.py inspect','same_history_s.py inspect 3','packing_s.py inspect','qa/display_risk.py inspect','qa/check_report.py']
    checks+=['grade_s.py check '+str(i) for i in (1,2,3)]
    checks+=['diagnosis_s.py inspect 1','diagnosis2_s.py inspect 2','diagnosis2_s.py inspect 3']
    checks+=[('monitor_s.py' if t<=2 else 'monitor3_s.py')+' inspect '+str(t) for t in range(1,7)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for spec,out in pool.map(program,checks):
            print('OK',spec,out[-1][:89],flush=True)
    audit_judges();cpu()
    rep=read(P/'method/results.json')
    assert len(rep['period'])==6 and all(set(q)==set('RHG') for q in rep['period'].values())
    assert rep['paid']['total']==read(P/'method/transport.json')['charge']
    assert sum(v['total'] for v in rep['groups']['all'].values())==rep['independent']
    assert rep['paid']['total']+rep['shared_saved']==rep['independent']
    print('3 batches, 6 periods, 18 method-timepoints; all receipts and release materials agree.')
def confirmseal():
    assert (P/'SHA256SUMS').read_text()==manifest()
    marker=read(G/'登记快照_v10.json')
    assert all(pin(G/k)==v for k,v in marker['核对'].items())
    print('project seal',len(manifest().splitlines()))
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in ([],['--pre'],['--seal-only'])
    if '--pre' not in sys.argv:confirmseal()
    if '--seal-only' not in sys.argv:run()
    if '--pre' not in sys.argv:links();confirmseal()
