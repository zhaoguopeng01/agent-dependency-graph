"""Offline parity check for the unmodified and switched paths."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def record(s):
    return json.loads((ROOT/'records'/(s+'.json')).read_bytes())
def audit(x):
    assert x['cleaned'] and x['subprocess_exit']==0 and not x['auth_file_created']
    assert all(x['isolation'][k] for k in ['deny_sibling_read','deny_sibling_write','deny_user_read','deny_other_listener','write_inside'])
    assert x['isolation']['version']=='0.179.0'
    assert x['rpc'][0]['method']=='turn/started' and x['rpc'][-1]['method']=='turn/completed'
    assert x['rpc'][0]['tid']==x['turn']==x['rpc'][-1]['tid'] and x['rpc'][-1]['status']=='completed'
    assert all(e['tid'] in (None,x['turn']) and e['method'] not in ('error','model/rerouted','hook/started') for e in x['rpc'])
    assert sum(e['kind']=='userMessage' and e['method']=='item/completed' for e in x['rpc'])==1
    assert len(x['commands'])+1==len(x['requests'])
    for i,q in enumerate(x['requests']):
        assert q['index']==i and len(q['outputs'])==i and not q['native_blue']
        if x['arm']!='D':assert not q['views']
        if x['track'] in ('memory','guard'):
            assert x['native_read']==q['native_red']==('memories' in q['tool_names'])==(x['arm']!='D')
        else:assert not q['native_red'] and 'memories' not in q['tool_names']
def compare(left,right):
    a=record(left);d=record(right);audit(a);audit(d)
    assert a['commands']==d['commands'] and a['end_files']==d['end_files']
    assert a['turn']!=d['turn'] and a['thread']!=d['thread']
    assert [[(e['kind'],e['status'],e['exit']) for e in o['rpc']] for o in [a]][0]==[(e['kind'],e['status'],e['exit']) for e in d['rpc']]
    for x,y in zip(a['history'],d['history']):assert x['visible_hashes']==y['visible_hashes'] and x['mutations']==y['mutations']
    delta={}
    for x,y in zip(a['requests'],d['requests']):
        assert x['outputs']==y['outputs']
        fields=[k for k in x['payload_fields'].keys()|y['payload_fields'].keys() if x['payload_fields'].get(k)!=y['payload_fields'].get(k)]
        if x['input_signature']!=y['input_signature']:
            fields.extend('item'+str(i)+'-'+u[0] for i,(u,v) in enumerate(zip(x['non_g'],y['non_g'])) if u!=v)
            if len(x['non_g'])!=len(y['non_g']):fields.append('item_count')
        for k in fields:delta[k]=delta.get(k,0)+1
    print(left,right,'same',len(a['requests']),'requests except',delta)
    assert not (set(delta)-{'client_metadata','prompt_cache_key'}),delta
    return delta
if __name__=='__main__':compare(*sys.argv[1:])
