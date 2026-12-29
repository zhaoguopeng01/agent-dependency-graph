"""Freeze one audited step. No writing to rating or run artifacts."""
from audit_e import *
def reviews(n,name):
 dest=P/f'check/{n}'
 rows=list(csv.DictReader((dest/(name+'.tsv')).open(encoding='utf-8-sig'),delimiter='\t'))
 assert len(rows)==len(get(dest/'orders.json'))
 assert {x['code'] for x in rows}=={a['code']for a in get(dest/'orders.json')}
 assert all(x['grade']in ('ok','review','harm','none')and x['note'] for x in rows)
 return {x['code']:x for x in rows}
def gate(n,note):
 assert note and n in range(1,7)
 for f,d in get('locks/initial.json')['files'].items():assert h((P/f).read_bytes())==d,f
 paths=['audit_e.py','gate_e.py','desk_pages.py','locks/initial.json','locks/page.json','docs/盲审.md']
 assert get('locks/page.json')['script']==h((P/'desk_pages.py').read_bytes())
 if n==1 or n==3 or n==6:
  for i in ({1:[1],3:[2,3],6:[4,5,6]}[n]):
   for name in ('one','two'):reviews(i,name);paths.append(f'check/{i}/{name}.tsv')
 if n>1:
  for f,d in get(f'locks/pass{n-1}.json')['files'].items():assert h((P/f).read_bytes())==d,f
  paths.append(f'locks/pass{n-1}.json')
 dest=P/f'check/{n}'
 rows=readcsv(dest/'cost.csv');assert len(rows)==10
 for r in allrows(n):
  assert r['tokens']==t.cap(r['bills'])
  for fp in r['trace']:
   paths.extend(f'calls/{fp}/'+f for f in ('usage.json','request.json'))
 for f in (P/f'results/{n}').rglob('*.json'):paths.append(str(f.relative_to(P)))
 for f in ['rows.csv','cost.csv','orders.json','usage.json']:paths.append(f'check/{n}/{f}')
 dump(f'locks/pass{n}.json',dict(note=note,at=g.utc(),files={f:h((P/f).read_bytes())for f in paths}))
 print('sealed',n,len(set(paths)))
if __name__=='__main__':gate(int(sys.argv[1]),sys.argv[2])
