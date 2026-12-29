"""Inspect meeting record sections and prepare candidate evidence locators before testing."""
from pathlib import Path
import re,sys,collections,json,hashlib
D=Path(__file__).resolve().parent
MEET=D/'sources/notes/meetings'
def getnotes():
 items=[]
 for f in sorted(MEET.glob('*/*.md')):
  if f.name.lower().startswith('readme') or not re.search(r'[-_]([0-9]{1,2})[a-z]*\.md$',f.name):continue
  x=f.read_text().splitlines()
  day=int(re.search(r'[-_]([0-9]{1,2})[a-z]*\.md$',f.name).group(1))
  month=f.parent.name
  items.append((month+'-%02d'%day,f,x))
 for dt,f,lines in sorted(items):
  heads=[i for i,s in enumerate(lines) if re.match(r'^##(?!#)\s+\S',s)]
  for start,end in zip(heads,heads[1:]+[len(lines)]):
   title=lines[start].lstrip('# ').strip()
   pos=[i for i in range(start+1,end) if re.match(r'#{2,5}.*(?:onclu|onsens|ummary|esolution|utcome|ecision)',lines[i],re.I)]
   non=[j for j in range(start+1,end) if lines[j].strip()]
   if not non:continue
   n=non[-1]
   yield dict(id=dt[2:].replace('-','')+'_'+str(start+1),day=dt,f=str(f.relative_to(D/'sources/notes')),head=title,start=start+1,end=n+1,sect=[z+1 for z in pos],raw=lines[start:n+1])
def scan(rx,a='2020',b='2026'):
 for r in getnotes():
  if not (a<=r['day']<b and re.search(rx,r['head'],re.I)): continue
  L=r['raw'];start=r['start'];t=r['head'].split('](https:')[0]
  idx=r['sect'][-1]+1 if r['sect'] else max(r['end']-1,start+1)
  s=[(i+start,l.strip())for i,l in enumerate(L)if l.strip() and i+start>=idx]
  if s:print(r['id'],t[:46], '|',str(s[0][0]),' '.join(x[1] for x in s)[:111])
if __name__=='__main__':
 if len(sys.argv)>1:scan(*sys.argv[1:])
 else:
  rows=list(getnotes());print(len(rows),len({a['day'] for a in rows}),len({a['f'] for a in rows}))
  done={a['f'] for a in rows}
  print([f.name for f in MEET.glob('*/*.md') if 'readme' not in f.name.lower() and str(f.relative_to(D/'sources/notes')) not in done])

