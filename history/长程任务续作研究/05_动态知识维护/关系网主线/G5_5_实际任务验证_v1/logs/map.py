"""Build an audit view from the anonymous, unchanged draft plus cited original spans."""
from pathlib import Path
import sys,json
base=Path(__file__).resolve().parents[1]
b=int(sys.argv[1]);d=base/'score'/('B'+str(b))
for j in [2*b-1,2*b]:
 for a in 'XY':
  s=[]
  for i,row in enumerate((d/a/f'T{j}.tsv').read_text().splitlines(),1):
   line,refs=row.split('|');s.append(f'{a}{j}.{i} {line} | {refs}')
   if refs.strip()!='-':
    for r in refs.split(','):
     key,span=r.strip().split(':');lo,hi=map(int,span.split('-'))
     v=(d/str(j)/'inputs'/(key+'.txt')).read_text().splitlines()
     s.extend(f'{key}.{n} {v[n-1]}' for n in range(lo,hi+1) if v[n-1].strip())
  text='\n'.join(s)
  with (d/a/f'T{j}_support.txt').open('x') as f:f.write(text)
  print(j,a,len(text))
