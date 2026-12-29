"""Read-only replay. Does not install a client, start a model or execute archive code."""
from pathlib import Path
import argparse
import sys
import json
import io
from contextlib import redirect_stdout
import trial3, panel3, judge3, preflight3, decision3, harness_audit, summary3, audit3, examine3, cases3
import harness_v2, tracks3, pairs3
from summary3 import HERE, QC, ORDER, REPORT, need, digest, read, ROLES

def main(last):
    tags=list(ORDER)[:list(ORDER).index(last)+1]
    def match(path,obj):
        need(path.is_file(),path)
        need(read(path)==json.loads(json.dumps(obj,allow_nan=False)),path)
    for t in tags:
        need((QC/(t+'.accepted.json')).is_file(),t+' is not sealed')
    with redirect_stdout(io.StringIO()):
        preflight3.synthetic(True)
    print('checked synthetic paging, sealed test and identity')
    for t in tags:
        with redirect_stdout(io.StringIO()):
            trial3.run(t,True)
            for role in 'HW':
                if t=='T1':
                    judge3.assess(t,role,True)
                panel3.launch(t,role,False)
            audit3.technical(t,True)
            decision3.decide(t,True)
        if t<='T2':
            early=harness_audit.audit(t)
            match(REPORT/t/'harness.json',early)
            again=harness_v2.audit(t)
            need(again['multi_message']==[],t)
            for k,v in early.items():
                if k!='script_sha256':need(v==again[k],(t,k))
        else:match(REPORT/t/'harness.json',harness_v2.audit(t))
        match(REPORT/t/'locator.json',{r+m:examine3.trace(t,r,m) for r in 'HW' for m in (ROLES if r=='H' else ROLES+'N')})
        agg=REPORT/('through_'+t+'.json')
        if agg.is_file() or t==last:match(agg,summary3.aggregate(t))
        if t=='T5':
            import contrast3
            match(REPORT/'T5-contrast.json',contrast3.attribution())
        if t=='T6':
            import account3, late3, tables3
            need((REPORT/'逐期对照.md').read_text()==tables3.tables(),'table check')
            match(REPORT/'T6-recheck.json',late3.observed())
            match(REPORT/'ledger_T6.json',account3.ledger(t))
        match(REPORT/('knowledge_'+t+'.json'),tracks3.bundle(t))
        paired=REPORT/('paired_'+t+'.json')
        if paired.is_file() or t==last:match(paired,pairs3.costs(t))
        if t=='T2':match(REPORT/'T1-T2-actions.json',cases3.early())
        if t=='T4':
            import counter3
            match(REPORT/'T4-crosscheck.json',counter3.follow())
        item=read(REPORT/t/'verdict.json')
        print(t,len(read(QC/(t+'.accepted.json'))['files']),'files',item['totals'],item['cost']['total'],'tokens')
    if last=='T6':
        import impacts3
        match(REPORT/'archive_checks.json',impacts3.reproduce())
    print('replayed',len(tags),'timepoints, offline. Scores follow saved adjudications.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag',choices=list(ORDER),default='T6',nargs='?')
    main(parser.parse_args().tag)
