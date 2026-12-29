from pathlib import Path
import json,sys
root=Path(__file__).resolve().parents[1]/'run/live/G'
for n in sys.argv[1:]:
 d=root/n
 a=json.loads((d/'advice.json').read_bytes())
 rows=sorted(a['items'].values(),key=lambda z:z['first'])
 for i in rows:print(n,i['first'],i['status'],i['basis']['mode'],i['reason'][:62])
