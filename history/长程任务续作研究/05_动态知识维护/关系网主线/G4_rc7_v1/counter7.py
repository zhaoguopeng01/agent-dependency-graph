"""Post-hoc falsification: what is lost if the activation guard sees document-wide context
instead of a directional edge? No reference labels in selection. No live requests."""
from revise7 import *
def deny_topology(d):
    v=d['input'];fr=freeze6.frames(v,d['conditions'],d['refs'])
    t=freeze6.directive(v);b,_=fields5.compute(v,act5.decode(d),'scan')
    status=relations6.choose(fr,[],b,t)
    nodes={f['key']:dict(text=f['span'][2],stop=exemption(f['span'][2],v,b['events'])) for f in fr}
    alerts={k for k,x in nodes.items() if k in status['seeds'] and not x['stop']}
    s=dict(direct=bool(alerts),text='\n'.join(nodes[k]['text'] for k in sorted(alerts)))
    return sorted(alerts|{k for k,x in nodes.items() if actionable(s,x,b['events'])})
def check():
    pred={str(k):deny_topology(prior(k)[0]) for k in TRIALS}
    scores=read(H/'r1.scores.json')
    arms={};diff=[]
    for key in ['primary','second']:
        z=scores['details'][key]
        for x in z:
            x['flat']=x['key'] in pred[str(x['k'])]
            if key=='primary' and x['flat']!=x['G']:diff.append([x['k'],x['key'],x['flat'],x['G']])
        arms[key]=mark(z,['flat'])
    pairs=read(H/'audit.json')['r1']['rows']
    for x in pairs:
        sel=pred[str(x['k'])]
        x['flat_pair']=x['src'] in sel and x['dst'] in sel
    return dict(pred=pred,marks=arms,position_diff=diff,pairs_given=cp(pairs,'flat_pair'),
       pair_diff=[[x['k'],x['id']] for x in pairs if x['flat_pair']!=x['G']])
if __name__=='__main__':
    t=check();put(H/'counter.json',t);print({k:v for k,v in t.items() if k!='pred'})
