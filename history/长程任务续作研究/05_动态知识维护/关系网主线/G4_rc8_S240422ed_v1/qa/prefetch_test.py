"""B2 only. Evaluate prefetch volume without a judgement, generation or replay of grades."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from paged_s import *
def study(t,m):
    assert t in (3,4) and m in ('H','G')
    assert (P/'judge/B2/comparison.json').exists()
    past=read(stage(t-1)/m/'state.json')
    z,area,gap=cover(t,*sources(t),history(t,m),read(P/'archive/brief.json')['task'])
    model=table(t,m)['model']
    bills=[c for c in model if c['role']=='extract']
    sent=read(stage(t)/m/'handoff.json')['extraction']
    def lines(k,pts):
        good={i for i,s in enumerate(z.db[k]['body'].splitlines(),1) if s.strip()}
        return good if pts is None else good&set(pts)
    def units(x):
        return {(k,s) for k,v in x.items() for s in lines(k,v)}
    before=units(sent['older']|sent['current'])
    focus=area.base&set(area.new)
    main=units(dict.fromkeys(focus))
    required=set()
    # Only the evidence locations used in the actual accepted pages, no expected outcomes.
    from state_s import parsed
    page=read(stage(t)/m/'handoff.json')
    if page['opening']:
        for c in bills:
            text=read(next((stage(t)/'calls'/c['key']).glob('try*/answer.json')))['raw']['choices'][0]['message']['content']
            parsed_rows,_,_=parsed(z,json.loads(text),sent['older']|sent['current'])
            for r in parsed_rows.values():required|=units(r['pins'])
    opts=[]
    for bound in (8192,12288,16384):
        proposal=evidence(area,past,dict(seed_volume=bound))
        if bound==16384:assert proposal==sent
        base=seed_prompt(area,past,proposal)
        covered=units(proposal['older']|proposal['current'])
        opts.append(dict(cap=bound,base=tokens(base),new=len(proposal['current']),old=len(proposal['older']),
             baseline_preserved=len(before&covered),focus_preserved=len(main&covered),
             used_preserved=len(required&covered),loss_sources=sorted({a for a,b in required-covered})))
    return dict(t=t,m=m,actual_total=table(t,m)['spend'],real_pages=len(bills),
        current=len(area.new),all_focus_lines=len(main),baseline_lines=len(before),actual_anchored_lines=len(required),
        choices=opts)
if __name__=='__main__':
    items=[study(t,m) for t in (3,4) for m in ('H','G')]
    assert sys.argv[1] in ('save','inspect','show')
    if sys.argv[1]!='show':check(P/'qa/prefetch.json',items,sys.argv[1]=='save')
    print(fmt(items[0])[:800],fmt(items[2])[:800])
