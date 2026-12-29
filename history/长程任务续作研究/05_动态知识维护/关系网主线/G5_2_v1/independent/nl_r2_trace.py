"""Recheck the two stored handovers. No model, client, or live task run."""
import hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))
from g52 import fp
def rec(p):return json.loads((R/p).read_bytes())
def sha(p):return hashlib.sha256((R/p).read_bytes()).hexdigest()
base='proof/07/'
old=rec(base+'linked1/D.json')
new=rec(base+'returned1/D.json')
impl=rec('independent/nl_r2_edges_1.json')['pins']
for f in ['r2/lineage.py','r2/runtime52.py','r2/test_lineage.py']:
    assert impl[f]==rec(base+'returned1_r2.json')['pins'][f]
assert not old['failures'] and not new['failures']
assert [(v['head'],v['name'])for v in old['edits']]==[(v['head'],v['name'])for v in new['edits']]
assert old['linked']['readers'][-1]['output']==new['linked']['readers'][-1]['output']
assert not old['edits'][-1].get('work_returns') and not old['edits'][-1]['anchors']
assert not new['edits'][-1]['certified']
meta=new['v4r2'];out=[]
for event in meta['returned']:
    d=next(t for t in new['dynamic'] if t['id']==event['call'])
    r=new['requests'][event['ordinal']]
    assert d['ok'] and d['turn']==event['turn'] and d['thread']==event['reader']
    assert d['result']['state']=='verified' and event['response']==fp(d['result'])
    assert event['request']==r['request']['input_hash'] and event['call'] in r['request']['output_ids']
    assert event['returned']==fp(d['result']['basis']) and event['length']==len(d['result']['basis'])
    assert event['read_id']==fp({k:v for k,v in event.items() if k not in ('ordinal','read_id')})
    assert d['end']<=r['start']
    out.append(dict(ordinal=event['ordinal'],name=d['args']['op'],read=event['read_id'],phrase=d['result']['basis'],rev=event['head'],by='id' if 'rev' in d['args'] else 'path'))
assert len(out)==4 and len(meta['obligations'])==1 and len(meta['missed'])==0
o=meta['obligations'][0];w=new['edits'][-1];u=new['edits'][-2]
witness=next(e for e in meta['returned'] if e['read_id']==o['read_id'])
q=new['requests'][witness['ordinal']]
assert q['done']<w['recorded']==o['recorded'] and any(a['name']=='exec_command' for a in q['actions'])
assert witness['head']==o['source']==u['head'] and o['head']==w['head'] and w['custodian']==witness['reader']
assert o['binding']=='review' and w['work_returns'][0]['read_id']==witness['read_id']
actual='接班记录。'+next(t['phrase'] for t in out if t['read']==witness['read_id'])
i,j=o['location']
assert fp(actual)==new['linked']['readers'][-1]['output'] and fp(actual[i:j])==witness['returned']
assert not any(t['name']==w['name'] for t in new['trusted_reviews'])
print(json.dumps(dict(files={p:sha(base+p+'/D.json')for p in ['linked1','returned1']},version=impl,receipts=out,
       current=actual,location=[i,j],output_sha=fp(actual),status=o['binding'],timings=meta['timings'],
       linked1=False,returned1=True,approved=False),ensure_ascii=False,indent=1))
