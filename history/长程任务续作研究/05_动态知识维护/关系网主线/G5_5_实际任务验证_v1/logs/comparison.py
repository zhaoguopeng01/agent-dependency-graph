from pathlib import Path
import json,sys
from collections import Counter
home=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def compute(n):
 files=load(home/f'logs/cost-live-{n}.json')
 table=[];counts=Counter()
 for j in range(1,n+1):
  d=home/'run/live/G'/str(j)
  g=files['G'][j-1];r=files['R'][j-1]
  rs=g['roles']
  ins=load(d/'inspect.json')
  row=dict(phase=j,files=g['source_count'],rows=rs['write']['rows'],declared=rs['write']['decl'],referred=rs['write']['origins'],err=len(ins['errors']),R=r['visible'],G=g['visible'],author=rs['write']['visible'],action=rs.get('action',{}).get('visible',0),basis=rs.get('basis',{}).get('visible',0),other_author=r['roles']['write']['visible'])
  if j>1:
   delta=load(home/f'logs/delta{j}.json')
   v=load(d/'advice.json');z=v['queues']
   assert len(delta)==len(v['items'])
   changes=[s for s in delta if s['reference']=='change']
   wrong=[s for s in delta if not s['decision']]
   row.update(reviewed=len(delta),explicit_change=len(changes),change_found=sum(s['actual']=='change' for s in changes),extra_change=sum(s['actual']=='change' for s in wrong),deferred=len(z['uncertain']),same_action=sum(s['decision'] for s in delta),same_both=sum(s['same'] for s in delta),followup=len(z['review']),items_round2=0 if 'basis' not in rs else len(load(d/'basis/input.json')['packet']['items']),basis_conflicts=sum(v['items'][s]['reason']=='inconsistent replacement decision' for s in z['uncertain']))
  table.append(row);counts.update(row)
 del counts['phase'];del counts['files']
 return dict(stages=table,totals=counts)
if __name__=='__main__':print(json.dumps(compute(int(sys.argv[1])),indent=1))
