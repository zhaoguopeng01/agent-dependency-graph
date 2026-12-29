"""Independent comparison with OLD rulings. Default does not write files."""
import sys, time, csv
from statistics import median
sys.dont_write_bytecode=True
from probe import *

def audit(data):
    # All inferences must already exist before any old verdict is read.
    rows=data['rows']
    details=list(csv.DictReader(source(E+'/summary/details.csv').lstrip('\ufeff').splitlines()))
    marks=list(csv.DictReader(source(E+'/summary/marks.csv').lstrip('\ufeff').splitlines()))
    verdicts=[];tally=defaultdict(int)
    for r in rows:
        f=r['proof']['result']
        if r['subject']=='Django':
            root=f.split('/')[0]
            old=rd(root+'/reviews/'+('T3_' if root==T else '')+'final.json')
            code,=[q['code'] for q in rd(root+'/blind/T3.json') if q['answer']==rd(f)['answer']]
            assert old[code]['V'][0]
            wanted={'期限':old[code]['A'][0]}
            line,=[z for z in source(R+'/02_执行及验收.md').splitlines() if code in z and z.startswith('|')]
            assert line.split('|')[-2].strip()==('通过' if r['output']['期限']['status']=='明确' else '未通过')
        else:
            d,=[x for x in details if x['n']=='1' and x['p']=='ic' and x['arm']==f.split('/')[-2]]
            code=d['code']
            flag,=[x for x in marks if x['code']==code]
            assert d['event']=='240424A'
            # Independently inspected values, with both readers flagging the same R-band number.
            wanted={'R':'20.5' not in flag['note'],'L':True,'external':'external=' not in d['flags']}
        assert set(r['output'])==set(wanted)
        for k,good in wanted.items():
            verdict=r['output'][k]['status']
            if verdict=='明确':
                assert good
                tally['leave']+=1
            elif verdict in ('不一致','缺口'):
                assert not good
                tally['confirmed']+=1
            else:
                assert verdict=='合读待核' and good
                tally['review_on_old_pass']+=1
        verdicts.append(dict(path=f,code=code,old=wanted,
                statuses={k:x['status'] for k,x in r['output'].items()}))
    assert len(verdicts)==10 and sum(tally.values())==20
    return dict(items=verdicts,tally=dict(tally),flat_equal=all(x['flat']==x['output'] for x in rows),
                controls=controls())

def profile():
    # Preloaded. Only obligation indexing, matching, and first / repeated checks. No model cost.
    records=[*django(),*ice()]
    result=defaultdict(list)
    for it in range(21):
        for a in (['flat','graph'] if it%2 else ['graph','flat']):
            start=time.process_time_ns()
            if a=='graph':
                nets=[install(x) for x in records]
                vals=[receive(n,x)[1] for n,x in zip(nets,records)]
            else:
                vals=[direct(x) for x in records]
            first=time.process_time_ns()
            if a=='graph':
                again=[receive(n,x,3)[1] for n,x in zip(nets,records)]
            else:
                again=[direct(x) for x in records]
            end=time.process_time_ns()
            assert vals==again
            result[a+'_first'].append(first-start)
            result[a+'_repeat'].append(end-first)
    return dict(nanoseconds=result,ms={k:median(v)/1e6 for k,v in result.items()})

def verify():
    if not __debug__:raise RuntimeError('requires assertions')
    seal=dict(z.split('  ',1)[::-1] for z in (HERE/'SHA256SUMS').read_text().splitlines())
    files={p.name:sha(p.read_bytes()) for p in HERE.iterdir() if p.is_file() and p.name not in ('SHA256SUMS','.DS_Store')}
    assert seal==files
    x=replay()
    assert js(x)+'\n'==(HERE/'trace.json').read_text()
    a=audit(x)
    assert js(a)+'\n'==(HERE/'verdict.json').read_text()
    p=json.loads((HERE/'timing.json').read_text())
    assert all(len(times)==21 and median(times)/1e6==p['ms'][tag] for tag,times in p['nanoseconds'].items())
    print('source pins, raw requests and answers, positions, repeated submissions, controls and ratings OK',a['tally'])
if __name__=='__main__':verify()
