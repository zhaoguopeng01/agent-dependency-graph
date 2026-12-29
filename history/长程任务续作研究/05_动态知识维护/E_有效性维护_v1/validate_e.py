"""Read-only integrity tests for the evaluation workspace. No model or service invoked."""
from combine_e import *
def main():
 for lock in [P/'locks/initial.json',*(P/f'locks/pass{i}.json'for i in range(1,7)),P/'locks/extra_final.json']:
  for f,d in get(lock)['files'].items():assert h((P/f).read_bytes())==d,(lock.name,f)
 vol=get('summary/volume.json');base=readcsv('summary/refsheets.csv')
 assert vol['calls']==len(base)==len({x['thread']for x in base})
 seen=set();ledger=[];identity=t.ident()
 for file in [*P.glob('calls/*/usage.json'),*P.glob('extra/calls/*/usage.json')]:
  b=get(file);assert b['thread']not in seen and b['request_sha256']==file.parent.name
  assert g.sha(g.fmt(get(file.parent/'request.json')))==file.parent.name
  assert b['window']==475000 and b['stop']=='stop'
  seen.add(b['thread']);ledger.append(b)
  (raw,)=file.parent.glob('try*/answer.json')
  assert get(raw)['raw']['audit']['binary_sha256']==identity['client']
 v0=get('extra/summary.json')
 assert len(seen)==vol['calls']+v0['new']
 assert vol['billed']+v0['spent']==sum(x['input']+x['output']for x in ledger)
 assert len(list(P.rglob('try*/start.json')))==len(seen)
 assert not list(P.rglob('unresolved.json'))
 print('Distinct physical requests',len(seen),'tokens',sum(x['input']+x['output']for x in ledger),'retries',sum(x['retries']for x in ledger))
 assert all(r['final']=='1' and not r['unseen_external'] for r in readcsv('summary/support.csv'))
 assert len(readcsv('summary/import.csv'))==855
 for p in P.glob('*.md'):
  for part in re.findall(r'\]\(([^)]+)\)',p.read_text()):
   if not part.startswith(('http','#')):assert (P/part.split('#')[0]).exists(),(p,part)
 print('OK')
if __name__=='__main__':main()
