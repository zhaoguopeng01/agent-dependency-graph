"""Two-phase scoring, same public G host and no labels during prediction."""
import sys,json,time,hashlib,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rank import Ranked
from replay import HERE,write,require,GraphAdapter,score,verify,development,dev_gold,canonical,sha

def run(v):
    with tempfile.TemporaryDirectory() as base:
        d=Path(base).resolve()
        t=time.perf_counter_ns()
        g=Ranked(GraphAdapter(d))
        try:
            g.start(1,v['sources'],'Prepare the working records.')
            for p in v['reads']:g.read(p)
            for p,s in v['drafts'].items():g.write(p,s)
            g=Ranked.resume(d,*g.close_stage())
            g.start(2,{**v['sources'],**v['changes']},'Review the new release and check current decisions.')
            t1=time.perf_counter_ns()
            y=g.review()
            y['query_ms']=(time.perf_counter_ns()-t1)/1e6
            snap=g.g.snapshot()
            require(not snap['reviews'] and not any(x['uses'] for x in snap['drafts'].values()),'no hint')
            y['fallback_bytes']=sum(r['bytes'] for r in g.records)
            y['combined_tool_bytes']=snap['meters']['tool_bytes']
            y['all']=sorted(v['drafts'])
            from impact import words
            y['lexical']=sorted(p for p,t0 in v['drafts'].items() if any(set(words(t0))&set(words(v['sources'].get(q,'')+' '+x))
                                for q,x in v['changes'].items()))
            y['input']=sha(canonical(v))
            g.g.end_stage()
            y['total_ms']=(time.perf_counter_ns()-t)/1e6
            return y
        finally:g.g.close()

def process(group,mode):
    out=HERE/'second'
    case=HERE/('independent' if group=='a' else 'independent_b')
    path=out/f'pred_{group}.json'
    if mode=='predict':
        verify(HERE/'evidence/program.sha256')
        if group=='b':verify(out/'second.sha256')
        data=list(development()) if group=='d' else json.loads((case/'stream.json').read_bytes())
        results={v['case']:run(v) for v in data}
        write(path,results)
    if mode=='judge':
        if group=='b':
            verify(out/'second.sha256');verify(out/'output.sha256')
        data=json.loads(path.read_bytes())
        result=score(data,dev_gold() if group=='d' else json.loads((case/'gold.json').read_bytes()))
        print(group,result)
        if not (out/f'score_{group}.json').exists():write(out/f'score_{group}.json',result)
        else:require(json.loads((out/f'score_{group}.json').read_bytes())==result,'result drift')
if __name__=='__main__':process(*sys.argv[1:])
