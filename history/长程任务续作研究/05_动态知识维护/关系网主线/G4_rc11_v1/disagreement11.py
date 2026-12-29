"""Track changes in independent readings; never conflate them with evidence edits."""
from local11 import *
from copy import deepcopy

def states(result):
    out={}
    for x in result['edges']:
        if x['tier']=='context':continue
        sem=x['reason'].get('semantic')
        out[x['src'],x['dst']]=[x['tier'],sem[0][0] if sem else 'rule']
    return out

def update(prior,parts,output,bindings,name,event):
    # A new source version never inherits a semantic verdict on the basis of offsets.
    mark=fp([parts,bindings])
    now=states(output)
    previous=prior.get('drift',{}) if prior else {}
    old={(a,b):v for a,b,v in previous.get('last',())}
    queue={(x['src'],x['dst']):deepcopy(x) for x in previous.get('queue',[])}
    archived=[]
    if previous and previous['mark']!=mark:
        archived=deepcopy(previous['queue'])
        queue={}
    elif previous:
        for a,b in sorted(set(old)|set(now)):
            if old.get((a,b))==now.get((a,b)):continue
            item=queue.setdefault((a,b),dict(src=a,dst=b,mark=mark,can_authorize=False,changes=[]))
            item['changes'].append([previous['version'],output['version'],old.get((a,b)),now.get((a,b))])
    # Rebind all open items to this occurrence, including unchanged questions
    # after another document revision or after a new observation time.
    for (a,b),item in queue.items():
        item['ticket']=fp([name,a,b,mark,output['stamp'],event,item['changes']])
    return dict(last=[[a,b,v] for (a,b),v in sorted(now.items())],queue=list(queue.values()),
                mark=mark,version=output['version']),archived

def read_deltas(network,name,limit=4096):
    require(type(limit) is int and limit>=0,'invalid budget')
    draft=network.drafts[name]
    diag=network.outstanding[name]['drift'];todo=diag['queue']
    require(diag['version']==draft['version'] and diag['mark']==fp([draft['parts'],draft['bindings']]),'stale delta')
    keys={x[f] for x in todo for f in ('src','dst')}
    # Only an index of issues; it cannot substitute for a full contextual review.
    coords=draft['coords']
    lines=[[k,s,b,h] for k,s,b,h in coords if k in keys]
    changed=[[x['src'],x['dst'],x['changes'][0][2],x['changes'][-1][3],len(x['changes'])] for x in todo]
    body='' if not todo else '同文抽取有分歧，按原稿复查 '+diag['mark'][:16]+'\n'+fmt(changed)+'\n'+fmt(lines)
    n=tokens(body)
    items=[dict(src=x['src'],dst=x['dst'],ticket=x['ticket']) for x in todo] if n<=limit else []
    return dict(count=len(todo),items=items,ticket=fp([diag,body]),over=n>limit,needed=n,
                tokens=n if n<=limit else 0,text=body if n<=limit else '',can_authorize=False)
