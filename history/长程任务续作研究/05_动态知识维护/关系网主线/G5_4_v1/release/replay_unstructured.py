"""Old texts for regression only, with stage restart. No annotations in the caller."""
import sys,tempfile,json
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source_check import prior,R1,ROOT,check
prior()
sys.path.insert(0,str(ROOT))
from g54 import G54
def run(row):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        g=G54(root)
        try:
            g.publish(1,row['sources'],'Prepare the working records.')
            for path in row['reads']:check(row['sources'][path]==g.read(path),'unexpected source')
            for path,v in row['drafts'].items():g.write(path,v)
            seal=g.end_stage();g.close()
            g=G54.resume(root,seal)
            g.publish(2,{**row['sources'],**row['changes']},'Review the new release and check current decisions.')
            report=g.review()
            check(not report['authorizations'] and set(report['native'])<=set(report['union']),'unverified suppression')
            for path,text in row['drafts'].items():
                check(g.read(path)==text,'unrequested rewrite')
            g.end_stage()
            return {k:sorted(report[k]) for k in ('native','union')}
        finally:g.close()
def regression():
    summaries={}
    for branch,source,old in [('A','independent','evidence/first.json'),('B','independent_b','second/pred_b.json'),('C','independent_c','transfer/pred.json')]:
        data=json.loads((R1/source/'stream.json').read_bytes())
        results={r['case']:run(r) for r in data}
        labels=json.loads((R1/source/'gold.json').read_bytes())
        prior_results=json.loads((R1/old).read_bytes())
        c=Counter();missing={};mixed=[]
        for k,res in results.items():
            before=(prior_results[k] if branch!='C' else prior_results['rows'][k]['observations'])['native']
            check(set(res['native'])==set(before),'old baseline changed '+k)
            needs,safe,uncertain=(set(labels[k][x]) for x in ('need','safe','uncertain'))
            c['needed']+=len(needs);c['safe']+=len(safe);c['unknown']+=len(uncertain)
            for mode in ('native','union'):
                marked=set(res[mode])
                c[mode+'_hit']+=len(marked&needs)
                c[mode+'_extra']+=len(marked&safe)
                c[mode+'_undetermined']+=len(marked&uncertain)
            final=set(res['union'])
            if needs-final: missing[k]={'omitted':sorted(needs-final),'flagged':sorted(final)}
            if final&needs and final&safe:mixed.append(k)
        summaries[branch]=dict(c,cases=len(results),omissions=missing,mixed=mixed)
    return summaries
if __name__=='__main__':print(json.dumps(regression(),indent=2,sort_keys=True))
