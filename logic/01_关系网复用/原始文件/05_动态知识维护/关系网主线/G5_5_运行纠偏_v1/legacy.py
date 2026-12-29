"""Replay the prior 54 undeclared fixtures through exactly the host's review function."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from entry import _review,ROOT
sys.path.insert(0,str(ROOT/'G5_5_v1/release'))
from dual import get_axis
from packets import dataset,graph,previous_packet
from score import AUDIT,parse
from final_score import score

def main():
    p=json.loads((AUDIT/'inputs.json').read_bytes())['cases']
    q=json.loads((AUDIT/'g_axis.json').read_bytes())['cases']
    a=parse(AUDIT/'g.tsv',p)
    b=get_axis('axis_g.tsv',q)
    extras=get_axis('axis_g_unchanged.tsv',q,True)
    actual={};counts=[0,0]
    for row in dataset():
        tag=row[0]
        if tag in extras:
            assert row[1]==row[2]
            b[tag].update(extras[tag])
        def serve(req,expected,answer):
            start=req('start')
            assert start['items']==expected['items']
            if not start['changes']:assert start['coverage']
            for k,v in expected['evidence'].items():
                if v['text']:req('range',k)
            return answer
        def call(ctx,fn):
            reply=fn(ctx.request);ctx.finish(reply)
            return reply
        with graph(row) as g:
            packet,_,route,res,called,_,_=_review(g,'working','generic',dict(task=row[-1][0],rules=[]),
                lambda req:serve(req,p[tag],a[tag]),lambda req:serve(req,q[tag],b[tag]),call,64000)
            assert previous_packet(packet)==p[tag]
            assert not route['deferred'] and not res['authorizations']
            counts[0]+=len(called['action']);counts[1]+=len(called['basis'])
            actual[tag]={v['path']:v for v in res['items'].values()}
    sealed=json.loads((ROOT/'G5_5_v1/release/dual.json').read_bytes())['g']
    for tag,items in actual.items():
        assert items=={v['path']:v for v in sealed['decisions'][tag]['items'].values()}
    grade=score(actual)
    assert grade==sealed['accepted'] and grade['correct_sets']==54 and counts==[215,128]
    return dict(cases=len(actual),action=counts[0],basis=counts[1],all_equal=True,overall=grade['overall'])
if __name__=='__main__':print(json.dumps(main(),indent=1,ensure_ascii=False))
