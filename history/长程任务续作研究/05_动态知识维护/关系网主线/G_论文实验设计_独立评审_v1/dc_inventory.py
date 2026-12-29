"""Public metadata only. Default offline recheck. No local model or benchmark execution."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse, json, subprocess
ROOT = Path(__file__).resolve().parent
META = ROOT / 'dc_metadata.json'
COUNT = ROOT / 'dc_counts.json'
URI = 'https://huggingface.co/datasets/dc-bench-memory/dc-bench/resolve/52512929c51b722a80d0b452dd6af67c07d3f8c7/dc_bench_pairs.jsonl'
def digest(raw):
    return sha256(raw).hexdigest()
def public_inventory():
    raw = subprocess.check_output(['curl','-q','--fail','--silent','--show-error',
                                   '--max-time','50','--location','--proto','=https','--max-redirs','4',URI])
    rows = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        x=json.loads(line)
        # No history strings, choices, answers, or identifiers retained in plain text.
        r={k:digest(x[k].encode()) for k in ('pair_id','task','surface')}
        for key in ('domain','change_type'):
            val=x[key]
            if len(val)>36 or not val.replace('_','').replace('-','').replace(' ','').isalnum():
                val=digest(val.encode())
            r[key]=val
        for key in ('steps_a','steps_b','recall_distance'):
            assert type(x[key]) is int
            r[key]=x[key]
        rows.append(r)
    return {'uri':URI,'sha256':digest(raw),'rows':rows}
def tally(d):
    r=d['rows']
    assert d['uri']==URI
    assert len(r)==len({x['pair_id'] for x in r})==800
    grouped=Counter((x['domain'],x['task']) for x in r)
    def counts(key):
        return dict(sorted(Counter(x[key] for x in r).items()))
    def span(key):
        values=sorted(x[key] for x in r)
        return [values[0],(values[399]+values[400])/2,values[-1]]
    return dict(pairs=len(r), domains=counts('domain'),types=counts('change_type'),
                task_texts=len({x['task'] for x in r}), domain_task_texts=len(grouped),
                unique_surface_field=len({x['surface'] for x in r}),
                domain_task_multiplicity=dict(sorted(Counter(str(n) for n in grouped.values()).items())),
                domain_tasks_by_domain=dict(sorted(Counter(k[0] for k in grouped).items())),
                min_med_max_steps_a=span('steps_a'),min_med_max_steps_b=span('steps_b'),
                min_med_max_recall_distance=span('recall_distance'))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--fetch',action='store_true')
    fetch=parser.parse_args().fetch
    d=public_inventory() if fetch else json.loads(META.read_text())
    result=tally(d)
    if fetch:
        for path, obj in ((META,d),(COUNT,result)):
            path.write_text(json.dumps(obj,indent=2)+'\n')
    else:
        assert result==json.loads(COUNT.read_text())
    print(json.dumps(result,indent=2))

