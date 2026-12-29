"""Compute original line overlap between roles, excluding blank lines and the heading.
Counts deduplicated across requests by GCN and line within a role."""
from pathlib import Path
import sys,json,re
b=Path(__file__).resolve().parents[1]
def lines(role):
 e=json.loads((role/'input.json').read_bytes())['packet']
 docs={Path(k).stem:(Path(k).stem,v) for k,v in e['files'].items()} if 'files' in e else {k:(Path(v['path']).stem,v['text']) for k,v in e['evidence'].items()}
 z=set()
 for row in map(json.loads,(role/'reads.jsonl').read_text().splitlines()):
  cmd,*arg=row['cmd']
  for key,(num,s) in docs.items():
   if not num.isdigit() or not s:continue
   if cmd=='doc':
    for a in arg:
     k,_,r=a.partition(':')
     if k!=key:continue
     lo,hi=map(int,r.split('-')) if r else (1,len(s.splitlines()))
     z.update((num,i) for i,l in enumerate(s.splitlines(),1) if lo<=i<=hi and l.strip() and i>1)
   if cmd=='find':z.update((num,i) for i,l in enumerate(s.splitlines(),1) if i>1 and l.strip() and re.search(arg[0],l,re.I))
 return z
def main(n):
 a=[]
 for j in range(1,n+1):
  d=b/'run/live/G'/str(j)
  sets=[lines(d/k) if (d/k).exists() else set() for k in ('action','basis','write')]
  x,y,w=sets;r=lines(b/'run/live/R'/str(j)/'write')
  a.append(dict(stage=j,action=len(x),basis=len(y),write=len(w),seen_twice_or_more=len((x&y)|(x&w)|(y&w)),triple=len(x&y&w),distinct=len(x|y|w),r=len(r),basis_seen_in_action=len(y&x),author_seen_in_review=len(w&(x|y))))
 return a
if __name__=='__main__':print(json.dumps(main(int(sys.argv[1])),indent=1))
