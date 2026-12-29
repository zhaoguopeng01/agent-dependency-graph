from pathlib import Path
import hashlib,json,sys
b=Path(__file__).resolve().parents[1]
def check(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
for k,h in load(b/'task/lock.json').items():assert h==check(b/k)
for n in range(1,int(sys.argv[1])+1):
 path=b/f'run/live/G/{n}'
 r=b/f'run/live/R/{n}'
 for k in ('new','task','files'):
  assert load(path/'scope.json')[k]==load(r/'scope.json')[k]
 for a in (path,r):
  v=load(a/'write/input.json')
  assert v['history']==[(a.parent/str(j)/'record.md').read_text() for j in range(1,n)]
  assert (a/'record.md').read_text()==load(a/'draft.json')['text']==load(a/'end.json')['result']['text']
  assert check(a/'write/answer.tsv')==load(a/'write/receipt.json')['answer']
  assert all(hashlib.sha256(s.encode()).hexdigest()==load(a/'scope.json')['files'][k] for k,s in v['packet']['files'].items())
  assert not v['notes'] or a==path
 p=load(path/'plan.json')
 assert p['complete'] and not p['gaps']
 if n>1:
  ad=load(path/'advice.json')
  assert p['ticket']==ad['ticket'] and ad['authorizations']==0
  assert ad['since']==n-1 and len(ad['items'])==len(load(path/'write/input.json')['notes'])
  assert all(i['text'] in (path.parent/str(n-1)/'record.md').read_text() for i in p['packets'][0]['items'])
  print(n,len(p['packets'][0]['changes']),len(p['packets'][0]['items']),ad['requests'])
print('consistent')
