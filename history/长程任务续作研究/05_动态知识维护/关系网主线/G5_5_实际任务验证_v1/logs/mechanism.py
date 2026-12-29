from pathlib import Path
import sys,json
from collections import Counter
b=Path(__file__).resolve().parents[1]
def get(p):return json.loads(p.read_text())
def main(n):
 a=[];total=Counter()
 for i in range(1,n+1):
  d=b/'run/live/G'/str(i)
  ins=get(d/'inspect.json');rv=get(d/'alerts.json');plan=get(d/'plan.json')
  r={k:len(ins[k]) for k in ['reads','uses','support','links','refs','errors']}
  r['origins']=sum(len(x['origins']) for x in ins['uses'])
  r['paths_used']=len({o['path'] for x in ins['uses'] for o in x['origins']})
  r.update({k:len(rv[k]) for k in ['native','union','candidates','events']})
  if i>1:
   updates=get(d/'advice.json')
   r.update({k:len(v) for k,v in updates['queues'].items()})
   a0=get(d/'action/input.json')['packet'];r['first']=len(a0['items'])
   r['second']=len(get(d/'basis/input.json')['packet']['items']) if (d/'basis').is_dir() else 0
   r['new']=len(get(d/'scope.json')['new'])
   r['formerly_declared']=sum(len(o.get('declared',[])) for o in a0['items'])
   r['former_origins_exact']=sum(sum(bool(w.get('evidence') and w.get('same_text_now')) for w in o.get('declared',[])) for o in a0['items'])
   r['old_rows']=len((d.parent/str(i-1)/'record.md').read_text().splitlines())
   r['covered_lines']=len(set(k for v in plan['index'].values() for k in range(v['first'],v['last']+1)))
   assert r['covered_lines']==r['old_rows']
  total.update(r);a.append(r)
 return dict(by_stage=a,total=dict(total))
if __name__=='__main__':print(json.dumps(main(int(sys.argv[1])),indent=1))
