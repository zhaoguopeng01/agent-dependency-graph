"""Offline. This file is never imported during predictions. No alterations to the recorded packets."""
from pathlib import Path
import sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiment import *
sys.path.insert(0,str(P.parent/'a'))
from full import Full
HERE=Path(__file__).resolve().parent

def label(outputs):
    s={r['action'] for r in outputs.values()}
    return 'PARTIAL' if len(s)>1 else next(iter(s),'NONE')

def replay(row,c,adjudicated):
    m=RUN/c['pair']/'G2'
    i=row['t'];t=c['base'] if i==0 else c['branches'][i-1]
    raw=g.read(m/str(i)/'out.json')
    assert sha(m/str(i)/'out.json')==row['sha']
    prior=(g.read(m/'0/out.json')['state']['details']['events'] if i else [])
    active={r['file']:r['id'] for r in (c['base']['docs'] if i else [])+t['docs']}
    active=set(active.values())
    annotation=adjudicated[c['pair']][i]
    def derive(items):
        _,_,diag=compile_g2(items,active,copy.deepcopy(prior))
        # Check every field by rebuilding the full history separately.
        reference=Full()
        for event in diag['events']:v,_=reference.step(event)
        assert v==diag['out']
        return dict(action=label(v),fields=v)
    gold=derive(annotation)
    assert gold['action']==row['expected'],(row,annotation,gold)
    result=dict(pair=row['pair'],t=i,expected=row['expected'],reader=row['action'],gold_injected=gold)
    if raw['state']:
        keys=raw['state']['state']
        original=derive(keys)
        assert original['fields']==raw['state']['details']['out']
        result['original']=original
        result['model_rows']=keys
        result['annotated_rows']=annotation
        result['all_referenced_ids_visible']=all(set(x['ban']+[s for seq in x['groups'] for s in seq])<=active for x in keys)
        # Only use one-action contracts for a one-component intervention. Preserve model bans.
        if len(keys)==len(annotation)==1:
            swaps=copy.deepcopy(keys);swaps[0]['groups']=annotation[0]['groups']
            result['only_groups']=derive(swaps)
            swaps=copy.deepcopy(keys);swaps[0]['ban']=annotation[0]['ban']
            result['only_bans']=derive(swaps)
            orig=[set(s) for s in keys[0]['groups']]
            official=[set(s) for s in annotation[0]['groups']]
            result['missing_paths']=[sorted(s) for s in official if s not in orig]
            result['unmatched_paths']=[sorted(s) for s in orig if s not in official]
    return result

def main(batch):
    audited=P/f'audit{batch}.json'
    q=g.read(P/f'qc{batch}.json')
    assert g.read(audited)['threads']==len(q['ledger'])
    annotations=g.read(HERE/'annotations.json')
    cases={c['pair']:c for c in g.read(BASE/'inputs.json')}
    rows=[replay(z,cases[z['pair']],annotations) for z in g.read(audited)['records'] if z['method']=='G2']
    assert len(rows)==18
    g.put(HERE/f'diag{batch}.json',dict(audit=sha(audited),annotation_sha=sha(HERE/'annotations.json'),records=rows))
    for i in rows:
        if i.get('original',{}).get('action')!=i['expected'] or i.get('missing_paths') or i.get('unmatched_paths') or not i.get('all_referenced_ids_visible'):
            print(i['pair'],i['t'],i['expected'],i.get('original',{}).get('action'),i.get('missing_paths'),i.get('unmatched_paths'))
    print('operator full equivalence; injected authorization',len(rows))
if __name__=='__main__':main(int(sys.argv[1]))
