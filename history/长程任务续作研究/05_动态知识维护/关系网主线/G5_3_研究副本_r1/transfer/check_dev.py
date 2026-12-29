import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import *
a=['independent','independent_b']
samples={s:json.loads((HERE/s/'stream.json').read_bytes()) for s in a}
e=Encoder(samples[a[0]]+samples[a[1]])
for sub in a:
    outputs={v['case']:observe(e,v) for v in samples[sub]}
    metrics=evaluate(outputs,json.loads((HERE/sub/'gold.json').read_bytes()))
    print(sub,metrics)
    path=DIR/(sub+'_diagnostic.json')
    if not path.exists():write(path,dict(scores=metrics,observations=outputs))
    else:require(metrics==json.loads(path.read_bytes())['scores'],'replication failed')
