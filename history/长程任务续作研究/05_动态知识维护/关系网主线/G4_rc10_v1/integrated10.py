"""Read only previously recorded maintenance proposals. No writing or scoring of tasks."""
from graph10 import *
from auto10 import measured
from lifecycle9 import historical,desk,read
from packet10 import review_packet
import json
def sample(t):
    g,d=historical(t);_,z,_=desk(t)
    n=Network10(Guard10.restore(g.snapshot()),d)
    s=n.prepare(z,3)
    pages=[json.loads(read(f/'try1/answer.json')['raw']['choices'][0]['message']['content'])['changes']
           for f in sorted((PRE/f'sol/T{t}/calls').glob('*-extract'))]
    return n,s,pages
def report():
    counter=measured();out={}
    for t in (2,6):
        n,s,pages=sample(t)
        job=n.review(s,pages)
        before=n.g.snapshot()
        result=n.apply(s,pages)
        require(not result['applied'] and n.g.snapshot()==before,'unguarded commit')
        proof=n.review_read(s,pages)
        require(not proof['unresolved'] and not proof['over'],'review incomplete')
        require(review_packet(n,s,pages,proof['needed']-1)['text']=='','clipped review')
        for i,ns in proof['view'].items():
            require(s.z.render({i:ns}) in proof['text'],'physical link')
        cost=0;known=set()
        for v,rows in zip(s.views,pages):
            cost+=tokens(v['text']+'\n已经提交过的事项键 '+fmt(sorted(known)))
            known.update(x['key'].strip() for x in rows)
            for c in rows:
                if c['key'].strip() in job['held']:require(fmt(c) in proof['text'],'lost proposal')
        base=counter[t]['old']
        # Two alternative modes. The separate read contains the missing rows.
        # Do not add the incremental supplemental text twice.
        totals={'refresh':cost+job['tokens'],'independent_review':cost+proof['needed'],
                'both_sent':cost+job['tokens']+proof['needed']}
        # Same conservative checks on a complete view for each page. Same
        # peer-visibility boundary as the partition. Never count this as a run.
        full=n.prepare(s.z,1)
        baseline=set(job['substitutions'])
        for j,rows in enumerate(pages,1):
            complete=replenish(full,1,rows,peers=sum(pages[:j],[]))
            require(not complete['invalid'] and not complete['over'],'full check failed')
            baseline.update(complete['pending'])
        require(baseline<=set(job['held']),'dropped review')
        prev=deepcopy(n.g.table)
        delta=n.commit_pending(s,pages)
        require(set(delta['held'])<=n.g.pending.keys(),'held proposal promoted')
        require(Network10.restore(n.checkpoint()).g.table==n.g.table,'cold restart')
        remaining={k:row['state'] for k,row in n.g.table.items() if k in known}
        modified=sorted(k for k in prev if k not in known and n.g.table[k]!=prev[k])
        out[str(t)]=dict(full_hold=len(baseline),extra_wait=sorted(set(job['held'])-baseline),graph_states=dict(Counter(remaining.values())),other_changes=modified,old=base,prepared=cost,delta=job['tokens'],proof=proof['needed'],
                n=len(known),blocked=len(job['held']),substitutions=job['substitutions'],
                new_review=len(proof['current']),prior=len(proof['prior']),view=proof['view'],
                review_sha=sha(proof['text']),totals=totals,
                savings={k:round(100-100*v/base,2) for k,v in totals.items()})
    return out
if __name__=='__main__':
    data=report()
    for k,r in data.items():print(k,{i:v for i,v in r.items() if i not in ('view','review_sha')})
    (ROOT/'joint_result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
