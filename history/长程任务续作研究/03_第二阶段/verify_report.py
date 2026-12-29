"""Check report tables and local navigation against the sealed machine-readable results."""
from pathlib import Path
from offline_verify import ROOT as D,read,digest
import json, re, math,statistics, csv
def check():
    assert __debug__
    names=list(D.glob('*.md'))+[D.parent/'立项书.md']+list((D/'analysis').glob('*.md'))+list((D/'enterprise').glob('*.md'))+list((D/'enterprise/analysis').rglob('*.md'))+list((D/'enterprise/reminder').glob('*.md'))
    n=0
    for doc in names:
        for ref in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
            if ref.startswith(('https://','http://','#')):continue
            path=doc.parent/ref.split('#')[0]
            assert path.exists(),(doc,ref)
            if '交接核查.html#' in ref:
                assert (D/'enterprise/analysis/cases'/(ref.split('#')[1]+'.md')).is_file()
            n+=1
    t=read('analysis/tc_summary.json')
    assert t['n']==24 and t['stable_ids']==[]
    assert all(t['arms'][k]['ok']==23 and t['arms'][k]['latest']==24 for k in ['short','full','repeat','evidence'])
    assert t['evidence_vs_full']['ok']==dict(n=24,wins=0,losses=0,ties=24,delta=0,p=1)
    assert read('analysis/steps.json')['full']['later_anchor']==9
    assert read('analysis/tc_diagnostics.json')['arms']['full']['more_than_five_body']==17
    med=read('analysis/searchability.json')['median']
    assert med['full']==186 and med['short']==33.5 and med['extra_files']==147
    rev=read('analysis/revision_summary.json')
    assert rev['n']==8 and len(rev['arms'])==6
    assert all(v['ok']==8 and v['n_correct']==38 for v in rev['arms'].values())
    assert round(rev['arms']['archive']['inputs']/rev['arms']['live']['inputs'],2)==2.43
    report=(D/'enterprise/企业交接验证报告.md').read_text()
    totals=read('analysis/verification.json')['usage']
    overall=(D/'第二阶段研究结论.md').read_text()
    for k in ['calls','input','output']:assert f"{totals['total'][k]:,}" in overall
    base=read('enterprise/analysis/results.json')
    ext=read('enterprise/analysis/mechanism.json')
    raw=read('enterprise/analysis/items.json')+read('enterprise/reminder/items.json')
    for g in ('update','process'):
        assert len(base[g]['stable_candidates'])==3
        paired=base[g]['paired']['evidence_vs_full']['ok']
        if g=='update':assert paired['wins']==4 and paired['losses']==1 and paired['p']==.375 and base[g]['holm']==.75
        else:assert paired['wins']==paired['losses']==0 and paired['p']==base[g]['holm']==1
        for a,arm in ext[g]['arms'].items():
            if a=='initial':continue
            name={'small':'小档案','full':'完整档案','repeat':'同输入重做','fresh':'去除前序','evidence':'直接附原件','reminder':'一句复核提醒'}[a]
            num=[arm[key]for key in ['final_raw_new','core_only','correct','practical','ok']]
            vals=[name,*num,'%.1f%%'%(100*arm['mean_facts']),arm['no_ops']]
            s='| '+' | '.join(str(v)for v in vals)+' |'
            assert s in report.replace('**',''),s
            if a!='repeat':
                costname='附原件' if a=='evidence'else name
                line='| %s · %s | %d | %s | %.1f | %.1f |'%('更新'if g=='update'else'流程',costname,arm['turns'],format(arm['tokens'],','),arm['seconds'],arm['tool_seconds'])
                assert line in report,line
            subset=[r for r in raw if r['family']==g and r['arm']==a]
            assert len(subset)==base[g]['n'] and sum(r['ok']for r in subset)==arm['ok']
    for group,part in [('enterprise',raw[:162]),('reminder',raw[162:])]:
        assert totals[group]['input']==sum(r['input'] for r in part)
        assert totals[group]['output']==sum(r['output'] for r in part)
    repro=read('analysis/reproduction_checks.json')
    assert len(repro)==32 and not any(r['exit']for r in repro)
    doc=dict(local_links=n,markdown_files=len(names),enterprise_quality_rows=12,enterprise_cost_rows=10,offline_commands=len(repro),checked_model_calls=totals['total']['calls'])
    print(doc)
    main=['README.md','第二阶段研究结论.md','研究决策与验证条件.md','会议交接实验证据.md','修订历史补充试验.md','运行修订记录.md','analysis/verification.json','analysis/reproduction_checks.json','enterprise/企业交接验证报告.md','enterprise/analysis/交接核查.html','enterprise/analysis/来源与失分复核.md','enterprise/analysis/逐案复核.md','enterprise/analysis/results.json','enterprise/analysis/mechanism.json','enterprise/reminder/results.json','enterprise/analysis/design_limits.json','enterprise/README.md']
    doc['files']={p:digest(p)for p in main}
    (D/'analysis/report_checks.json').write_text(json.dumps(doc,indent=1,ensure_ascii=False)+'\n')
if __name__=='__main__':check()
