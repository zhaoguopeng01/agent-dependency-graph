"""Reproduce the interrupted intake on the first archived match. Original code snapshot."""
from pathlib import Path
import sys,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import codec8
sys.path.insert(0,str(D))
from observe8 import Observations,topics
from maintain8 import Archive,UseNet
assert Path(sys.modules['observe8'].__file__).parent==D
assert Path(sys.modules['maintain8'].__file__).parent==D
a=Observations()
doc=next(x for x in json.loads((D.parents[2]/'E_有效性维护_v1/data/asof.json').read_bytes()) if topics(x['title']))
p,o=topics(doc['title'])[0];g=a.net[p];old=g.policy
def fail(*args):raise RuntimeError('controlled fault')
g.policy=fail
try:a.ingest(doc)
except RuntimeError:g.policy=old
else:raise AssertionError
assert doc['id'] in a.bank.docs and not a.ingest(doc) and not g.record((o,'action'))
b=Archive();b.receive('a','01','title','body')
assert not b.receive('b','02','title','body',origin='a')
assert b.receive('b','03','title','different') and 'b' in b.alias and 'b' in b.docs
n=UseNet('demo',b,lambda k,r:('ok','valid'))
for t in ['02','01']:n.begin(t,t);n.put((t,'key'),True,['a']);n.commit()
assert n.trace[-1]['time']<n.trace[0]['time']
note=json.loads((D/'results/e/gw5.json').read_bytes())['notes'][0]
assert '272' in note and '平方度' not in note
print('Reproduced missing input after fault',doc['id'],'unit omission, alias reuse, nonmonotone time')
