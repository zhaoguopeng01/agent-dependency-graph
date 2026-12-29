"""Hindsight feasibility witness only. No decision rule or rewritten prompt is tested."""
from trial import *
def check(save):
    res=[]
    for i in [1,2]:
        w=g.read(P/f'trace_{i}.json')['common']['witness']
        for a in ORDER:
            p=g.read(RUN/f'T{i}'/a/'result.json')
            if p['issue']!='over_packet':continue
            q=p['state']['packet']
            targets=set(w)
            ids={x['id']for x in q['docs']}
            if '2D19a'in targets and '2D19a'not in ids:
                targets.remove('2D19a')
                targets.add('1D11a')
            chosen=[x for x in q['docs']if x['id']in targets]
            assert set(x['id']for x in chosen)==targets
            length=count(dict(note='',docs=chosen))
            assert length==[9282,10543][i-1]
            res.append(dict(stage=i,method=a,original=p['packet_tokens'],witness=sorted(targets),
                empty_note_size=length,within=length<=16384,over_by=p['packet_tokens']-16384))
    assert len(res)==8 and all(x['over_by']>0 for x in res)
    stable(P/'coverage.json',res,save)
    print('retrospective witnesses',len(res))
if __name__=='__main__':check('--build'in sys.argv)
