# Separate announced human-readable coding of reference labels from actual suggestions.
from pathlib import Path
import json
b=Path(__file__).resolve().parents[1]
keys={'C':'change','S':'stable','F':'refreshed','P':'replace','R':'rule','U':'uncertain'}
for path in sorted((b/'logs').glob('labels?.json')):
 t=path.stem[-1];labels=json.loads(path.read_text())
 a=json.loads((b/'run/live/G'/t/'advice.json').read_text())
 rows=a['items'];assert len(rows)==len(labels['main'])
 z=[]
 for i,k in enumerate(labels['main'],1):
  v=rows['d'+str(i)];actual=v['status'];desired=keys[k]
  if actual=='keep':actual=v['basis']['mode']
  def job(x):return 'keep' if x in ['stable','refreshed','rule'] else x
  z.append(dict(item='d'+str(i),line=v['first'],reference=desired,actual=actual,decision=job(actual)==job(desired),same=actual==desired))
 print(t,len(rows),sum(i['decision'] for i in z),sum(i['same'] for i in z),[(i['item'],i['reference'],i['actual']) for i in z if not i['same']])
 p=b/'logs'/f'delta{t}.json'
 if not p.exists():p.write_text(json.dumps(z,ensure_ascii=False,indent=1))
 else:assert json.loads(p.read_text())==z
