"""Post-hoc G0 control flow only. No inference, altered history or scoring."""
from trial import *
def check(save):
    path=RUN/'T2/G0/result.json'
    digest=sha(path)
    s=g.read(path)['state']
    t=g.read(P/'inputs/T2.json')
    t=dict(id='T2',goal=t['goal'],scope=t['scope'])
    edges=[x for x in s['links']if x['rel']=='冲突']
    assert {(x['a'],x['b'])for x in edges}=={('2D17a','2D21a'),('2D17a','1D12a')}
    out=[]
    for dropped in [[],['1D12a'],['2D21a'],['1D12a','2D21a']]:
        l=copy.deepcopy(s['links'])
        for x in l:
            if x['rel']=='冲突' and x['b']in dropped:x['rel']='表述分歧'
        q=g.retrieve(copy.deepcopy(s['nodes']),l,t,'command2')
        if not dropped:assert q==s['details']['final']
        assert bool(q['hold'])==(len(dropped)<2)
        out.append(dict(reclassified=dropped,hold=q['hold'],selected_excluding_task=len([k for k in q['selected']if k!='command2'])))
    assert sha(path)==digest
    stable(P/'hold_test.json',dict(parent=digest,decisions=out),save)
    print(out)
if __name__=='__main__':check('--build'in sys.argv)
