"""Verify after the run without invoking a model."""
from pathlib import Path
import sys,json,hashlib,subprocess,os
b=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(*a):
 return subprocess.run(a,cwd=b,check=True,capture_output=True,text=True).stdout
def read(p):return json.loads(p.read_bytes())
def main():
 index=read(b.parent/'登记快照_v30.json')
 for k,v in index['核对'].items():assert digest(b.parent/k)==v,k
 entries=(b/'SHA256SUMS').read_text().splitlines()
 names=[]
 for l in entries:
  h,k=l.split('  ',1);file=b/k
  assert file.resolve()==file and file.is_relative_to(b) and file.is_file() and digest(file)==h,k
  names.append(k)
 assert len(names)==len(set(names))==index['封存条数']
 assert set(names)==set(str(f.relative_to(b)) for f in b.rglob('*') if f.is_file() and f!=b/'SHA256SUMS')
 for j in range(1,4):
  mapping=read(b/f'logs/blind{j}.json')
  assert set(mapping.values())=={'G','R'}
  assert (b/f'supervision/go{j}.txt').read_text().startswith('GO')
  for mask,a in mapping.items():
   for t in range(1,2*j+1):
    d=b/f'run/live/{a}/{t}';y=b/f'score/B{j}/{mask}/T{t}'
    assert digest(d/'record.md')==digest(y.with_suffix('.md'))
    assert digest(d/'write/answer.tsv')==digest(y.with_suffix('.tsv'))
 py=[sys.executable,'-I','-B','-S']
 call(*py,'logs/check.py','6')
 call(*py,'logs/validity.py')
 call(*py,'supervision/00_check_origin.py','--check')
 for k in ['footprint','mechanism','comparison']:
  assert json.loads(call(*py,'logs/'+k+'.py','6'))==read(b/f'logs/{k}6.json')
 counter=b.parents[1]/'论文实验线/离线接入_v4/.local/env/bin/python3'
 call(str(counter),'-I','-B','logs/count.py','live','6')
 assert json.loads(call(str(counter),'-I','-B','logs/repetition.py','6'))==read(b/'logs/repeat6.json')
 print('PASS',len(entries),'sealed files / 6 stages / 12 deliverables / all role exchange digests and public costs')
if __name__=='__main__':main()
