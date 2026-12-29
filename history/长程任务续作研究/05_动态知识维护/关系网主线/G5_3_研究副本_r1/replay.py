"""Separate observation and scoring commands: the predictor never opens independent/gold.json."""
import sys,tempfile,time,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from host import Review,GraphAdapter,canonical,sha,require,V4
from impact import Index,words

def write(p,payload):
    with p.open('x') as out:out.write(canonical(payload)+'\n')
def ordinary(data,*,restart=True):
    start=time.perf_counter_ns()
    base=data['sources']; now={**base,**data['changes']}
    task=data.get('questions',['Prepare the working records.', 'Review the new release and check current decisions.'])
    with tempfile.TemporaryDirectory() as root:
        path=Path(root).resolve()
        r=Review(GraphAdapter(path))
        try:
            r.start(1,base,task[0])
            for p in data['reads']:r.read(p)
            for p,s in data['drafts'].items():r.write(p,s)
            frozen=sha(canonical(r.bindings))
            if restart:
                s,h=r.close_stage()
                r=Review.resume(path,s,h)
                require(frozen==sha(canonical(r.bindings)),'restored binding drift')
            else:r.g.end_stage()
            r.start(2,now,task[1])
            t0=time.perf_counter_ns()
            result=r.review()
            result['query_ms']=(time.perf_counter_ns()-t0)/1e6
            # Audit only after the prediction; the review index has no snapshot access.
            snap=r.g.snapshot()
            require(not snap['reviews'] and not any(v['uses'] for v in snap['drafts'].values()),'no privileged input')
            result['combined_tool_bytes']=snap['meters']['tool_bytes']
            result['fallback_bytes']=sum(row['bytes'] for row in r.records)
            result['all']=sorted(data['drafts'])
            result['lexical']=sorted(p for p,t in data['drafts'].items() if any(set(words(t))&set(words(base.get(q,'')+' '+x))
                                for q,x in data['changes'].items()))
            result['input']=sha(canonical(data));result['binding_sha']=frozen
            result['total_ms']=(time.perf_counter_ns()-start)/1e6
            r.g.end_stage()
            return result
        finally:r.g.close()

def development(extra_count=0):
    from checks.frozen_cases import materials
    from checks.influence import extra
    for k,v in materials().items():
        yield dict(case=k,sources={**v['v1'],**extra(extra_count)},reads=sorted(v['v1']),drafts=v['work'],
                   changes={p:t for p,t in v['v2'].items() if v['v1'].get(p)!=t},questions=v['questions'])
def score(results,labels):
    require(set(results)==set(labels),'case drift')
    out={}
    for variant in ('native','lexical','first','union','all'):
        m=dict(hit=0,other=0,miss=0,unknown=0,exact=0,extra_cases=[],miss_cases=[])
        for k,report in results.items():
            row=labels[k]
            need,safe,uncertain=(set(row[f]) for f in ('need','safe','uncertain'))
            require(not(need&safe or need&uncertain or safe&uncertain) and need|safe|uncertain==set(report['all']),'gold partitions')
            marks=set(report[variant])
            require(marks<=set(report['all']),'unknown target')
            m['hit']+=len(need&marks);m['other']+=len(safe&marks);m['miss']+=len(need-marks)
            m['unknown']+=len(uncertain&marks);m['exact']+=int(marks-uncertain==need)
            if safe&marks:m['extra_cases'].append(k)
            if need-marks:m['miss_cases'].append(k)
        out[variant]=m
    out['cost']={field:round(sum(row[field] for row in results.values()),3)
            for field in ('query_ms','total_ms','ledger_bytes','combined_tool_bytes','fallback_bytes')}
    return out
def dev_gold():
    from checks.frozen_cases import P,rubric
    return {k:dict(need=[P[i] for i in a[2]],safe=[p for i,p in enumerate(P) if i not in a[2]],uncertain=[])
            for k,a in rubric().items()}
def verify(p):
    for line in p.read_text().splitlines():
        h,name=line.split('  ')
        require(h==hashlib.sha256((HERE/name).read_bytes()).hexdigest(),'seal drift '+name)
def main():
    mode=sys.argv[1];e=HERE/'evidence'
    if mode.startswith('dev'):
        nums=int(sys.argv[2]) if len(sys.argv)>2 else 0
        results={v['case']:ordinary(v) for v in development(nums)}
        summary=score(results,dev_gold())
        print(summary)
        if mode=='devsave':write(e/f'dev{nums}.json',dict(summary=summary,results=results))
    if mode=='predict':
        verify(e/'program.sha256')
        raw=(HERE/'independent/stream.json').read_bytes()
        require(hashlib.sha256(raw).hexdigest()=='67ec7e5a8b9a6950af0fc4c7cfa1e4a9c0815499f7809c761f8046695311fe67','stream drift')
        results={v['case']:ordinary(v) for v in json.loads(raw)}
        write(e/'first.json',results)
    if mode=='judge':
        for name in ('program','prereg','first'):verify(e/(name+'.sha256'))
        result=score(json.loads((e/'first.json').read_text()),json.loads((HERE/'independent/gold.json').read_text()))
        print(result)
        if not (e/'judge.json').exists():write(e/'judge.json',result)
        else:require(json.loads((e/'judge.json').read_text())==result,'judge drift')
if __name__=='__main__':main()
