import json,sys
from pathlib import Path
from collections import Counter
base=Path(__file__).resolve().parents[1];n=int(sys.argv[1])
a=json.loads((base/'logs'/('cost-live-%d.json'%n)).read_text())
for arm,rs in a.items():
 role=[r for s in rs for r in s['roles'].values()]
 print(arm,'roles',len(role),'all',sum(r['visible'] for r in role),'byrole',{k:sum(s['roles'][k]['visible'] for s in rs if k in s['roles']) for k in ['action','basis','write']})
 print({k:sum(r[k] for r in role) for k in ['requests','read_tokens','query_tokens','answer_tokens','input_file_bytes','input_file_tokens','sec']})
 print({k:sum(s['roles']['write'][k] for s in rs) for k in ['rows','decl','origins']})
 print('CPU',round(sum(s['cpu'] for s in rs),4),'wall',round(sum(s['wall'] for s in rs),2),'state',rs[-1]['state_bytes'],'deliver',rs[-1]['deliver_bytes'])
 if arm=='G':
  print('all',sum(s['plan']['items'] for s in rs),'queues',sum([Counter(s['queues']) for s in rs if 'queues' in s],Counter()))
 print('unseen',[(j+1,s['roles']['write']['not_opened']) for j,s in enumerate(rs) if s['roles']['write']['not_opened']])
