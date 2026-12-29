"""Independent no-semantic reconstruction, action vs pointers, leave-one-out stress check."""
from revise7 import *
def diagnose(first):
    q=read(LOCK if first else PIN)
    s=read(H/('scores.json' if first else 'r1.scores.json'))
    compare={};arms={};out=[];rows=deepcopy(s['direction']['items']);diff=[]
    for k in TRIALS:
        # Do not retain semantic cues on pairs also identified by rules.
        d,n=prior(k);fn=evaluate if first else infer
        pure=fn(d,[])[0]
        v=q['positions'][str(k)];z=v['plan'];nodes=z['nodes']
        reach={(e['src'],e['dst']) for e in pure['plan']['arcs'] if e['state']=='复核'}
        pairs={(e['src'],e['dst']):e for e in z['arcs']}
        assert set(pure['selected'])=={x['key'] for x in s['details']['primary'] if x['k']==k and x['rule']}
        if k in REAL:
            h=q['jobs'][str(k)]['G'];emitted=[]
            for x in rows:
                if x['k']!=k:continue
                i,j=x['src'],x['dst']
                e=pairs[i,j]
                msg=str(nodes[i]['span'][0])+'→'+str(nodes[j]['span'][0])+' '+'/'.join(e['used'])
                x['pure']=(i,j) in reach
                x['sent']=msg in h['notes']
                if x['sent']:emitted.append(msg)
                if x['pure']!=x['rule']:diff.append([k,i,j,x['label']])
                assert x['G']==(x['sent'] or msg in h['skipped'])
                x['both_locations']={i,j}<=set(h['selected'])
            assert sorted(emitted)==sorted(h['notes'])
        # Suppress one direct trigger only. Preserve all other events and text.
        for b,vb in nodes.items():
            if not vb['direct']:continue
            r=relations6.infer(d);r['seeds'].remove(b)
            p=compile_plan(d,r,archive(k))
            if not first:p=revise(p)
            found=b in apply(p)
            assert found==any(e['state']=='复核' and e['dst']==b for e in z['arcs'])
            out.append((k,b,found))
    for key in ['primary','second']:
        idx={(x['k'],x['key']):x['label'] for x in s['details'][key]}
        trials=[f for k,b,f in out if idx[k,b]=='应复查']
        compare[key]=dict(eligible=len(trials),restored=sum(trials))
    for k in REAL+('sum',):
        arms[str(k)]={a:cp([r for r in rows if k=='sum' or r['k']==k],a) for a in ('pure','sent','both_locations','G')}
    wrong={k:{x['id']:x for x in rows if x['k']==k} for k in REAL[-2:]}
    a,b=wrong.values()
    assert set(a)==set(b)
    variants={c:[i for i in a if a[i][c]!=b[i][c]] for c in ('G','sent','label','M')}
    m={(x['k'],x['key']):x['label'] for x in s['details']['second']}
    diffs=[[x['k'],x['key'],x['label'],m[x['k'],x['key']]] for x in s['details']['primary'] if m[x['k'],x['key']]!=x['label']]
    return dict(pure_vs_mixed=diff,measures=arms,leave_one_out=compare,switched=variants,position_disagreement=diffs,rows=rows)
def audit():
    return dict(rc7=diagnose(True),r1=diagnose(False))
if __name__=='__main__':
    a=audit();put(H/'audit.json',a)
    for k,d in a.items():print(k,d['measures']['sum'],d['leave_one_out'],len(d['position_disagreement']),d['switched'])
