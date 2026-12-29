"""External offline acceptance. Assesses the public entry after each restart, without graph internals."""
import csv,hashlib,io,json,sys,tempfile,importlib.util
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source_check import check,verify,prior,pin,R1,ROOT,V4
prior()
verify(HERE,'acceptance.sha256')
sys.path.insert(0,str(ROOT))
from g54 import G54
import fixtures

def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()
def scan(jobs,docs,prev,links):
    """Independent scan of last read sets. No material from the checker goes to G."""
    current={**docs,**prev};results={};ran=[];checks=0
    for p,(op,arg) in jobs.items():
        def lookup(path,identifier,column):
            rows=[r for r in csv.DictReader(io.StringIO(current[path])) if r['id']==identifier]
            check(len(rows)==1,'ambiguous record')
            return rows[0][column]
        old=links.get(p,[])
        dirty=not old
        for a,b,c,v in old:
            checks+=1
            if lookup(a,b,c)!=v:
                dirty=True
                break
        if dirty:
            usage=[]
            def get(a,b,c):
                v=lookup(a,b,c)
                usage.append([a,b,c,v])
                return v
            current[p]=op(get,arg)
            links[p]=usage
            ran.append(p)
        results[p]=current[p]
    return results,ran,checks

def run_chain(cases,jobs,expected,label):
    trace=[];last={};scanned={};links={}
    with tempfile.TemporaryDirectory(prefix='release54_') as td:
        folder=Path(td).resolve()
        g=G54(folder)
        try:
            for i,docs in enumerate(cases,1):
                if i>1:g=G54.resume(folder,seal)
                g.publish(i,docs,'Execute the current approved release, order '+str(i))
                result=g.run(jobs)
                executed=list(result['executed'])
                flags=g.review()
                check(not flags['pending_calculations'] and not flags['authorizations'],'unresolved calculation or privilege')
                check(set(flags['checked_with_alert'])==set(jobs)&set(flags['union']),'semantic alert lost or disguised')
                actual={k:g.read(k) for k in jobs}
                receipts={k:g.inspect(k)['receipt'] for k in jobs}
                check(all(r and r['reads'] for r in receipts.values()),'missing provenance')
                for k,r in receipts.items():
                    check(r['digest']==fingerprint(actual[k]) and r['current_check'],'calculation receipt mismatch')
                    for x in r['validated']:
                        path=x['path']
                        data=docs[path] if path in docs else actual[path]
                        check(x['version']==fingerprint(data),'unvalidated parent digest')
                        check(k in g.dependents(path),'missing reverse witness')
                    if k in executed:
                        check(r['stage']==i,'calculated output without receipt')
                        for x in r['reads']:
                            path=x['path']
                            body=docs[path] if path in docs else actual[path]
                            check(x['version']==fingerprint(body),f'wrong source version for {k}')
                seal=g.end_stage()
                g.close()
                # The evaluator and the scan reference only run AFTER the public graph is closed.
                truth=expected(i,docs)
                scanned,seq,tested=scan(jobs,docs,scanned,links)
                check(actual==truth and scanned==truth,(label,i,'not full reference',actual,truth))
                changes=sorted(k for k,v in truth.items() if last.get(k)!=v)
                check(set(changes)==set(result['changed']) and set(changes)<=set(executed),'lost or phantom change')
                check(len(executed)==len(set(executed)) and set(executed)<=set(jobs),'execution broken')
                if label=='archived':
                    if i==6:
                        main=receipts['work/main.csv']
                        check('work/main.csv' not in changes and main['stage']==6 and
                            {x['identifier'] for x in main['reads'] if x['path']=='inputs/eval.csv'}=={'east'},'failed equal source change')
                    if i==7:check('release' in actual['work/notice.md'] and len(changes)==4,'operator action not repaired')
                elif i==3:
                    check(receipts['work/node0.csv']['stage']==i and not changes,'same-value reassignment')
                check(set(seq)==set(executed),'cost control differs on executed jobs')
                check(set(result['candidates'])<=set(jobs),'phantom reverse candidate')
                trace.append(dict(stage=i,processed=executed,scan=seq,changed=changes,scan_checks=tested,
                    visited=result['visited_fields'],dispatched=result['candidates'],field_checks=len(result['checks']),
                    checked_with_alert=len(flags['checked_with_alert']),outputs={k:fingerprint(v) for k,v in actual.items()},action=actual.get('work/notice.md',actual.get('work/status.md'))))
                last=truth
        finally:
            if not trace or len(trace)!=len(cases):
                try:g.close()
                except Exception:pass
    return dict(stages=len(cases),work_products=len(jobs),exact=len(jobs)*len(cases),
        changes_after_initial=sum(len(t['changed']) for t in trace[1:]),reopens=len(cases)-1,
        executions=sum(len(t['processed']) for t in trace),scan=sum(len(t['scan']) for t in trace),trace=trace,
        visited=sum(t['visited'] for t in trace),scan_visited=sum(t['scan_checks'] for t in trace),
        dispatched=sum(len(t['dispatched']) for t in trace),field_checks=sum(t['field_checks'] for t in trace))

def historical():
    path=R1/'ops'/'trial.py'
    spec=importlib.util.spec_from_file_location('v53_archived_functions',path)
    ops=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ops)
    source=json.loads((path.parent/'evidence.json').read_bytes())
    check(ops.RELEASES==source['releases'],'input mismatch')
    truth=source['trials']['full']['stages']
    result=run_chain(ops.RELEASES,ops.JOBS,lambda n,d:truth[n-1]['outputs'],'archived')
    check(result['executions']==result['scan']==27 and result['changes_after_initial']==20,'known replay mismatch')
    return result

def structured():
    out=run_chain(list(fixtures.series()),fixtures.jobs(),lambda i,d:fixtures.truth(d),'sites')
    check(not out['trace'][1]['processed'],'row reorder should not execute')
    return out

def manual():
    sample=V4.parent/'准备_v3_待审/科研任务/对外样例'
    table=(sample/'work/sources.csv').read_text()
    wanted=list(csv.DictReader(io.StringIO(table)))
    docs={'inputs/'+row['path']:(sample/'inputs'/row['path']).read_text() for row in wanted}
    with tempfile.TemporaryDirectory() as td:
        g=G54(Path(td).resolve())
        try:
            g.publish(1,docs,'Check that the citations are addressable without assuming their meaning.')
            g.write('work/sources.csv',table)
            result=g.inspect('work/sources.csv')
            check(not result['errors'] and len(result['refs'])==len(wanted)==8,'source map')
            spans=[]
            for row in wanted:
                path='inputs/'+row['path']
                lines=docs[path].splitlines(keepends=True)
                a,b=(1,len(lines)) if row['first']=='*' else (int(row['first']),int(row['last']))
                text=''.join(lines[a-1:b])
                matches=[z for z in result['refs'] if (z['topic'],z['path'],z['first'],z['last'])==(row['topic'],path,a,b)]
                check(len(matches)==1 and g.read(path,lo=a,hi=b)==text and
                      matches[0]['position_sha']==fingerprint(text),'wrong citation text')
                spans.append(matches[0]['position_sha'])
            check(len(set(spans))==7 and len({(v['topic'],v['path'],v['first'],v['last']) for v in result['refs']})==8,'distinct purposes merged')
            g.end_stage()
            return dict(preserved=8,distinct_spans=len(set(spans)),meanings_not_inferred=True)
        finally:g.close()

def prior_cases():
    sys.path.insert(0,str(V4))
    from checks.frozen_cases import materials,rubric,P
    results={}
    for k,v in materials().items():
        with tempfile.TemporaryDirectory() as td:
            path=Path(td).resolve()
            g=G54(path)
            try:
                g.publish(1,v['v1'],v['questions'][0])
                for p in sorted(v['v1']):g.read(p)
                for p in P:g.write(p,v['work'][p])
                seal=g.end_stage()
                g.close()
                g=G54.resume(path,seal)
                g.publish(2,v['v2'],v['questions'][1])
                r=g.review()
                check(not r['authorizations'] and set(r['native'])<=set(r['union']),'unapproved filter')
                results[k]={name:sorted(set(r[name])&set(P)) for name in ('native','union')}
                g.end_stage()
            finally:g.close()
    # No scoring inputs enter an active graph.
    old=json.loads((R1/'evidence/dev0.json').read_bytes())['results']
    summary={}
    for method in ['native','union']:
        counter=Counter()
        for key,row in results.items():
            marked=set(row[method]);need={P[i] for i in rubric()[key][2]}
            check(set(row['native'])==set(old[key]['native']),'frozen symptom drift '+key)
            counter['hits']+=len(marked&need);counter['other']+=len(marked-need)
            counter['miss']+=len(need-marked)
        summary[method]=dict(counter)
    return dict(sets=results,summary=summary)
if __name__=='__main__':
    runs={'original':historical,'separate':structured,'sample':manual,'free_text':prior_cases}
    report={}
    for name,func in runs.items():
        if len(sys.argv)>1 and name not in sys.argv[1:]:continue
        report[name]=func()
        print(name,{k:v for k,v in report[name].items() if k not in ('trace','sets')},file=sys.stderr)
    print(json.dumps(report,sort_keys=True,indent=1,ensure_ascii=False))
