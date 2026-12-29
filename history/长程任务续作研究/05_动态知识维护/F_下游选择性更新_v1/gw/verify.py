"""Recompute frozen outputs and verify CPU medians without retiming or model calls."""
from pathlib import Path
import subprocess,sys,hashlib,json,statistics
p=Path(__file__).resolve().parent
def take(file):return json.loads(file.read_bytes())
def check(t):
    for s in t.read_text().splitlines():
        code,path=s.split('  ',1)
        assert hashlib.sha256((t.parent/path).read_bytes()).hexdigest()==code,(path,'seal')
for f in ['FIRST_LOCK','SECOND_LOCK','MEASURED','v2/SOURCE_LOCK','CHECKSUMS']:check(p/f)
for root in (p,p/'v2'):
    for mode in ('dev','all'):
        for py in ('mechanism.py','grade.py'):
            subprocess.run([sys.executable,'-B',py,mode],cwd=root,check=True,stdout=subprocess.PIPE)
        d=take(root/(mode+'.json'));g=take(root/(mode+'_grade.json'))
        for a in ('event','reverse'):
            tr=g[a]['traces']
            assert all(z['route_ok'] and not z['alert'] for z in tr)
            assert len(d[a]['delivery']['history'])==g[a]['metrics']['reports']
            assert sum(len(x['checked']) for x in d[a]['log'])==d[a]['checked']
            assert sum(t['checked'] for t in tr)==d[a]['checked']
            assert not g[a]['errors'] or (root==p and mode=='all' and g[a]['errors']==[['36687','history','version',None,'2']])
        print(root.name,mode,g['reverse']['metrics']['pass_reports'],'of',g['reverse']['metrics']['reports'])
    for t in root.glob('*_cpu.json'):
        z=take(t)
        for a,rows in z['raw'].items():
            assert len(rows)==51 and all(sum(r[:-1])==r[-1] for r in rows)
            assert z['medians'][a]==dict(zip(z['fields'],map(statistics.median,zip(*rows))))
        assert z['paired_reverse_minus_event_ns']==statistics.median(
            b[-1]-a[-1] for a,b in zip(z['raw']['event'],z['raw']['reverse']))
subprocess.run([sys.executable,'-B','tests.py'],cwd=p/'v2',check=True)
d=take(p/'all.json');z=take(p/'v2/all.json')
for r in d['events']+[d[a]['delivery']['history']['36687'] for a in ('event','reverse')]:
    if r['id']=='36687':assert r['version'] is None;r['version']='2'
assert z==d
assert take(p/'dev.json')==take(p/'v2/dev.json')
print('All archived CPU and original reports checked. v2 only changes the one explicit version.')
