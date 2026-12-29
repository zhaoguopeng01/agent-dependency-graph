"""Confirm exact user-level replay and blind use of every changed content set."""
import csv,json,hashlib
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent;C=D/'codex_review'
def read(p):return json.loads(p.read_bytes())
def json_eq(a,b):
    return json.dumps(a,ensure_ascii=True,sort_keys=True)==json.dumps(b,ensure_ascii=True,sort_keys=True)
def check():
    g=read(D/'evaluation/gold.json')
    c=read(C/'cohort.json')
    assert len(c['cases'])==42
    assert hashlib.sha256((C/'cohort.json').read_bytes()).hexdigest()=='7a287ec7e7c315ec8025602e1690de295e8e1b127f38d433d732ffa731204835'
    new=defaultdict(dict)
    orig=defaultdict(dict)
    table=[]
    for key in g:
        idx=read(D/'runs/0'/key/'index.json')
        for arm in ('A5','E5','F12'):
            fn=D/'runs/0'/key/'calls'/idx['outputs'][arm]
            dst=read(fn/'response.json')['answer']['message']['content']
            orig[key][arm]=int(json_eq(json.loads(dst),g[key]['expected']))
    differed={key for key in g if len(set(read(D/'runs/0'/key/'index.json')['outputs'][a] for a in ['A5','E5']))>1}
    failed={g[k]['project'] for k in g if not orig[k]['F12']}
    costs=Counter(); reasons=[]
    for r in c['cases']:
        k=r['key'];a=r['arm'];folder=C/('obs%02d'%r['seq'])
        req=read(folder/'request.json');res=read(folder/'result.json')
        src=read(D/r['prompt_file'])
        assert req['prompt']==src['messages'][0]['content'] and req['schema']==src['format']
        assert req['model']==c['model'] and req['reasoning']==c['effort']
        assert not res['tools_observed'] and res['auth']=='ChatGPT' and res['returncode']==0
        assert len(res['usage'])==1 and 'turn.completed' in res['event_types']
        costs.update(res['usage'][0]);reasons.append(res['usage'][0].get('reasoning_output_tokens'))
        try:ans=json.loads(res['answer'])
        except (TypeError,ValueError):ans=None
        if ans and set(ans)=={'report','queue'}:
            assert ans=={n:read(folder/(n+'.json')) for n in ['report','queue']}
        good=int(json_eq(ans,g[k]['expected']))
        assert a not in new[k] and orig[k][a]==r['passed']
        new[k][a]=good
        table.append(dict(seq=r['seq'],key=k,source=g[k]['project'],stage=g[k]['stage'],arm=a,local=orig[k][a],codex=good))
    assert len({(r['key'],r['arm']) for r in table})==42
    assert set(k for k in new if 'F12' in new[k])=={k for k in g if g[k]['project'] in failed}
    for arm in ['A5','E5']:assert {k for k in new if arm in new[k]}==differed
    pairs=[]
    for k in sorted(differed,key=lambda x:(g[x]['stage'],g[x]['project'])):
        pairs.append(dict(key=k,source=g[k]['project'],stage=g[k]['stage'],
                          before_local=orig[k]['A5'],after_local=orig[k]['E5'],
                          before_cli=new[k]['A5'],after_cli=new[k]['E5']))
    with (C/'matched.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(pairs[0]));w.writeheader();w.writerows(pairs)
    res=dict(cases_verified=len(table),same_user_message=True,total_usage=costs,
             duplicated_activity=0,distinct_units=len({r['source'] for r in table}),different_context_pairs=len(differed),
             no_tools_observed=True,min_reasoning=min(reasons),max_reasoning=max(reasons))
    (C/'verification.json').write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
    print(res)
if __name__=='__main__':check()
