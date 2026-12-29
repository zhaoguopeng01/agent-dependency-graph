"""Diagnostic replay of authored domain rules, not a learned agent.
The executor consumes only previous.json, policy.txt and the actual new .txt files.
The evaluator compares its outputs to the isolated reference after all predictions.
"""
from pathlib import Path
import json,re,time,statistics,csv,sys
from copy import deepcopy
HOME=Path(__file__).resolve().parent
WS=HOME/'workspace'
TARGET=HOME/'audit'/'program'
def solve(w,names):
    # Policy grammar is deliberately narrow. Its implementation effort is not charged in timings.
    policy=(w/'policy.txt').read_text()
    old=json.loads((w/'previous.json').read_text())
    report=old['report'];queue=old['queue']
    docs=[(w/(nm+'.txt')).read_text().splitlines() for nm in names]
    if policy.startswith('Library index'):
        target=re.search(r'index for (RFC[0-9]+) ',policy)[1]
        for name,record in sorted(docs):
            date,identifier,_=name.split(' ',2)
            records=re.findall('RFC[0-9]+',record.split('Obsoletes: ')[1])
            if target in records:
                report['id']=identifier;report['value']=date
                queue['target']=identifier.lower()+'.txt'
    elif 'offline archive.' in policy:
        threshold=int(re.search(r'at most (\d+) bytes',policy)[1])
        for name,record in sorted(docs):
            v=name.split(' tag ')[1]
            parts=v.split('.')
            if len(parts) not in [2,3,4] or not all(x.isdigit() for x in parts):continue
            entry,amount=record.removeprefix('Source file ').removesuffix(' bytes.').rsplit(' occupies ',1)
            if int(amount)<=threshold:
                report['id']=v;report['value']=int(amount);queue['target']=entry
    elif 'sports desk.' in policy:
        home='largest home winning margin' in policy
        for name,record in sorted(docs):
            hid=name.split()[1]
            m=re.fullmatch(r'home=(.*), away=(.*)\. Full time \(home-away\) (\d+)-(\d+)\.',record)
            value=(int(m[3])-int(m[4]))*(1 if home else -1)
            if value>report['value']:
                report['id']=hid;report['value']=value
                queue['target']=m[1 if home else 2]
    else:raise ValueError('Unknown policy template')
    return old
def predict():
    starts=[]
    for w in sorted(WS.iterdir()):
        if not w.is_dir():continue
        codes=sorted(json.loads((w/'directory.json').read_text()))
        assert len(codes)==12
        out=TARGET/w.name
        out.mkdir(parents=True,exist_ok=True)
        for i in range(6):
            t=time.perf_counter_ns()
            result=solve(w,codes)
            for f,v in result.items():
                (out/(f+'.json')).write_text(json.dumps(v,ensure_ascii=False)+'\n')
            duration=time.perf_counter_ns()-t
            if i:starts.append(duration/1000000)
    timings={'warmups_per_case':1,'measured_rounds_per_case':5,'elapsed_ms_median':statistics.median(starts),
        'elapsed_ms_p95':sorted(starts)[int(len(starts)*.95)-1],
        'scope':'parse fixed-format policy, previous files, 12 new docs, write both files. excludes listing, engineering, verifier and process start'}
    (TARGET/'timings.json').write_text(json.dumps(timings,indent=2))
    print(timings)
def verify():
    g=json.loads((HOME/'evaluation'/'gold.json').read_text())
    correct=0
    for k,r in g.items():
        out={f:json.loads((TARGET/k/(f+'.json')).read_text()) for f in ('report','queue')}
        correct+=int(out==r['expected'])
    print('full replay',correct,len(g))
    assert correct==len(g)==48
def attributed():
    g=json.loads((HOME/'evaluation'/'gold.json').read_text())
    rows=[]
    for fn in [HOME/'evaluation'/'predictions.csv',HOME/'audit'/'dense_predictions.csv']:
        with fn.open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                k=row['key'];u=g[k];observed=int(row['passed'])
                v=solve(WS/k,row['read_docs'].split())
                mechanic=int(v==u['expected'])
                assert mechanic==int(not u['stage'] or u['focus'] in row['read_docs'].split())
                rows.append({x:row[x] for x in ('rep','key','project','family','stage','arm')} |
                            {'model_pass':observed,'rule_on_same_records':mechanic,
                             'both_failed':int(not observed and not mechanic),
                             'possible_reader_error':int(not observed and mechanic),
                             'unexpected_success':int(observed and not mechanic)})
    with (TARGET/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        wr=csv.DictWriter(stream,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
    for a in ('A4','A5','E5','H5','D5','F12'):
        subset=[x for x in rows if x['arm']==a and x['rep']=='0']
        print(a,'both_failed, possible_reader_error, unexpected_success',
              [sum(x[f] for x in subset) for f in ('both_failed','possible_reader_error','unexpected_success')])
if __name__=='__main__':
    if len(sys.argv)==1:predict();verify()
    else:verify();attributed()
