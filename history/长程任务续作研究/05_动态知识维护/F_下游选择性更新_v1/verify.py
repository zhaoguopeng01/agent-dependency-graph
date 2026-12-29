"""Run saved checks offline. This entry point never switches to a live solver."""
from pathlib import Path
import hashlib,sys,subprocess,csv,json,collections,re,statistics
p=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('do not use -O')
def run(*args):
 r=subprocess.run([sys.executable,'-B',*args],cwd=p,stdout=subprocess.PIPE,text=True)
 if r.returncode:
  print(r.stdout[-1500:]);r.check_returncode()
 print('OK',' '.join(args))
def hashes():
 f=p/'SHA256SUMS'
 if f.is_file():
  names=set()
  for line in f.read_text().splitlines():
   digest,name=line.split('  ',1);names.add(name)
   assert hashlib.sha256((p/name).read_bytes()).hexdigest()==digest,name
  assert names=={str(a.relative_to(p))for a in p.rglob('*')if a.is_file()and '__pycache__'not in a.parts and a.name not in ('SHA256SUMS','.DS_Store')}
  print('hashes',len(names))
def load(name):return json.loads((p/name).read_text())
def checks():
 for f in ['audit/gw/verify.py','gw/verify.py','audit/ref/reference.py','audit/ref/expected.py','audit/adverse/verify.py','audit/adverse/cheap.py','code/refine.py']:run(f)
 for k in ('pilot','1','2','3','4'):run('code/gate.py',k)
 run('code/sol.py','offline','all')
 run('code/report.py');run('code/followup.py');run('code/resolve.py')
 assert len(list((p/'calls').glob('*/try1/answer.json')))==len(list((p/'calls').iterdir()))==69
 assert not list((p/'calls').glob('*/try2'))
 assert {load(a)['raw']['model']for a in (p/'calls').glob('*/try1/answer.json')}=={'gpt-6.2-sol'}
 for nm in ('timing','fast_timing','route_time'):
  a=load('eval/'+nm+'.json')
  for m,seq in {**a['samples'],**({'common':a['common']}if 'common'in a else {})}.items():
   assert len(seq)==a['n']
   for f in seq[0]:
    v=round(statistics.median(z[f] for z in seq),4)
    assert v==(a.get('stats')or a['timing'])[m][f]['median']
 g=load('audit/ref/gold.json')
 a=load('eval/summary.json');r=load('eval/selective.json')['arms']
 assert not a['localwrong'] and not a['rollingerrors'] and not a['invalid']
 assert sum(a['sums'][k] for k in ('miss','distort','damage'))==0
 assert r['local']['ids']==r['history']['ids']
 assert a['fees']['input']+a['fees']['output']==a['sums']['tokens']==234187
 j=load('results/G2_journal.json');hist=load('results/G2.json')
 assert [z['patch']for z in j]==[z['patch']for z in hist]
 dirs={k:{} for k in ('board','live','todo')};last={k:{}for k in dirs}
 src={q['start']:q for q in g['rounds']}
 for c in j:
  for f,d in c['patch'].items():
   for k,v in d.items():
    if v is None:dirs[f].pop(k)
    else:dirs[f][k]=v
    last[f][k]=c['id']
 assert dirs==load('results/S_final.json')
 for f,v in dirs.items():
  a=list(csv.DictReader((p/'results'/f'{f}.csv').open(encoding='utf-8-sig')))
  assert len(a)==len(v)
  seen=set()
  for z in a:
   r=z['round'];k=z['provider'];key=r+'/'+k if f=='board' else k
   assert key not in seen;seen.add(key)
   assert last[f][key]==z['source']
   if f=='board':
    assert src[r]['candidates'][k]==z['candidate'] and z['status']==v[key]
    if z['version']:assert z['version']==src[r]['confirmed'][k]
   else:
    assert v[key]==r+'/'+z['value']
    if f=='live':assert src[r]['confirmed'][k]==z['value']
 assert dirs['live']['redis'].endswith('/4.2.0') and dirs['todo']=={'redis':'F24752/OUT'}
 assert collections.Counter(dirs['board'].values())=={'DRAFT':48,'LIVE':663,'OUT':15,'CANCEL':1}
 for f in p.rglob('*.md'):
  for name in re.findall(r'\]\(([^)]+)\)',f.read_text()):
   if name.startswith(('http','#')):continue
   assert (f.parent/name.split('#')[0]).exists(),(f,name)
 print('All three delivered tables and cited sources checked.')
if __name__=='__main__':hashes();checks();hashes()
