# Auxiliary routines for anonymized scoring. Exclude method metadata.
from pathlib import Path
import hashlib,json,sys,secrets
base=Path(__file__).resolve().parents[1]
root=base/'run/live'
def load(p):return json.loads(p.read_text())
def put(p,obj):
 with p.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=1)
def phase(n):
 b=base/f'score/B{n}';b.mkdir(parents=True)
 lines=(base/'task/rubric.md').read_text().splitlines()
 first=n*2-1
 chosen=[r for r in lines if r.startswith('**T'+str(first)+'*') or r.startswith('**T'+str(first+1)+'*') or r.startswith('**每一期') or (n==3 and r.startswith('**V'))]
 (b/'rule.md').write_text('\n\n'.join(chosen))
 mask=['R','G'];secrets.SystemRandom().shuffle(mask)
 keys=dict(zip('XY',mask))
 put(base/f'logs/blind{n}.json',keys)
 for j in range(1,first+2):
  a=root/'R'/str(j);g=root/'G'/str(j)
  assert load(a/'write/input.json')['packet']==load(g/'write/input.json')['packet']
  if j>=first:
   for k,text in load(a/'write/input.json')['packet']['files'].items():
    f=b/str(j)/k;f.parent.mkdir(exist_ok=True,parents=True);f.write_text(text)
  for alias,c in keys.items():
   d=root/c/str(j)
   target=b/alias;target.mkdir(exist_ok=True)
   (target/f'T{j}.md').write_bytes((d/'record.md').read_bytes())
   (target/f'T{j}.tsv').write_bytes((d/'write/answer.tsv').read_bytes())
def lock():
 arc=base.parent/'G4_rc8_S240422ed_v1/archive'
 src=list((base/'control').glob('*.py'))+[base/'task/设计.md',base/'task/rubric.md',arc/'brief.json']+[arc/f'T{j}.json' for j in range(1,7)]+[base.parent/'G5_5_v1'/a for a in ('g55.py','semantic55.py','SHA256SUMS')]+[base.parent/'登记快照_v29.json']
 import os
 put(base/'task/lock.json',{os.path.relpath(f,base):hashlib.sha256(f.read_bytes()).hexdigest() for f in src})
if __name__=='__main__': lock() if sys.argv[1]=='lock' else phase(int(sys.argv[1]))
