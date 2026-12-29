"""Post-hoc workflow integration on real archived artifacts and isolated state tests."""
from itertools import combinations
from unittest.mock import patch
from local14 import *
from network14 import Network14,Graph14
import real14
import network13,inheritance13,integrated13, test_scope13,test_demand13
from unittest import defaultTestLoader,TestSuite,TestResult

def rerun():
    # Patch only imported class references in these local, offline fixtures.
    with patch.object(network13,'Network13',Network14),patch.object(test_scope13,'Network13',Network14),\
        patch.object(test_scope13,'ScopeGraph',Graph14),patch.object(test_demand13,'Network13',Network14),\
        patch.object(integrated13,'Network13',Network14):
        suite=TestSuite([defaultTestLoader.loadTestsFromModule(m) for m in (test_scope13,test_demand13)])
        res=TestResult();suite.run(res)
        require(res.wasSuccessful() and not res.skipped,str(res.failures+res.errors)[:1200])
        x=inheritance13.synthetic();h=inheritance13.historical()
        o=test_scope13.oracle();r=inheritance13.planner();s=integrated13.report()
    return dict(functions=x,migration=h,reused_tests=res.testsRun,bounds=o,queries=r['queries'],uses=r['uses'],
                accepted=sum(x['allowed'] for x in s['uses']),cases=len(s['uses']),point=s['point'])
def actual():
    docs,prior,edits,outputs,info=real14.replay()
    n=Network14()
    for key,text in docs.items():n.file(key,text)
    for k,text in prior.items():n.file('T5/'+k,text)
    explicit=0;loc=0
    for edit in edits:
        key=edit['file']
        r=n.record_edit(key,edit,base='T5/'+key,seen=info['seen'])
        require(n._body14(key)==outputs[key] and not r['can_authorize'],'replay mismatch')
        loc+=len(r['explicit']);explicit+=sum(map(len,r['explicit'].values()))
    require(explicit==19 and loc==13,'explicit references')
    candidates=n.cross_references()
    require(len(candidates)==1 and candidates[0]['target']=='data.md#54' and
        candidates[0]['source']=='36402' and candidates[0]['line']==9,'missing cross-file candidate')
    # Independent local verification against original artefact line. The mapping
    # is an assessment input, never consulted by the generator.
    proof=real14.measure(docs,outputs)
    require(proof['hfr_withdrawal']=='36402:9' and '2460426.590' in n._body14('data.md#54'),'bad interpretation')
    n.confirm_reference(candidates[0],reviewer='archived point check',
        reason='target, observation date, band and explicit withdrawal match the original sentence')
    require(not n.state_of('data.md')['current'],'dependent document not held')
    for edit in edits:
        if edit['file']=='data.md':n.record_edit('data.md',edit,base='T5/data.md',seen=info['seen'])
    n.file('review',fmt(proof),role='check',groups=[['record.md#7','data.md#54']])
    n=Network14.restore(n.checkpoint())
    require(n.state_of('data.md')['current'] and not n.cross_references(),'same-text loss')
    saved=n.checkpoint()
    before=n.source_changes(['36402'])
    n.file('36402',real14.without_correction(docs))
    def stale():return sorted(p for p in before if not n.state_of(p)['current'])
    held=stale()
    require('data.md#54' in held and 'record.md#7' in held and 'review' in held and
            'data.md#53' in held and 'data.md' in held,'incomplete propagation')
    q=n.line_review('data.md#53')
    require(not q['over'],'cannot review')
    n.confirm_lines(q,reviewer='local fixture',reason='independently checked that later measurements were untouched')
    after=stale()
    require(set(held)-set(after)=={'data.md#53'} and 'data.md#54' in after,'over-release')
    return dict(replayed_bytes=sum(len(v.encode()) for v in outputs.values()),
        sources=len(docs),explicit=explicit,rows=loc,assisted=candidates,proof=proof,descendants=before,
        held=held,after=after,version_recheck_tokens=q['needed'],checkpoint_bytes=len(fmt(saved).encode()),
        note='controlled local perturbation, revalidation given, not an independent task')
def oracle():
    n=Network14()
    for k in 'abcde':n.file(k,'input '+k)
    n.file('f','result','result',groups=[['a','b'],['c','d']],seen=['e'])
    n.file('h','checked','check',groups=[['f','e']])
    count=0
    for size in range(6):
        for removed in combinations('abcde',size):
            p=Network14.restore(n.checkpoint());a,b,c,d,e=[k not in removed for k in 'abcde']
            for k in removed:p.file(k,'changed')
            p=Network14.restore(p.checkpoint())
            for key,expected in [('f',a and b or c and d),('h',(a and b or c and d) and e)]:
                require(n.intervene(key,removed)==p.state_of(key)['current']==expected,'intervention mismatch')
                count+=1
    return count
def report():return dict(real=actual(),interventions=oracle(),parent=rerun())
if __name__=='__main__':print(str(report())[:1250])
