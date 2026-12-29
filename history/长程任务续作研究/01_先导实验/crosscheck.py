"""Independent raw transcript and disk cross-check. Does not import the frozen scoring code.
Run after analysis.py, extra_dense.py score, diagnostics.py and rule_replay.py compare.
"""
from pathlib import Path
from collections import Counter,defaultdict
from math import comb
from fractions import Fraction
import csv,hashlib,json
D=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_bytes())
def encode(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(x,msg):
    if not x:raise RuntimeError(msg)
def verify():
    hashes=load(D/'experiment.lock.json')['hashes']
    check(all(digest(D/k)==s for k,s in hashes.items()),'pre-run hashes')
    responses=[]; projects=defaultdict(dict); bills=Counter();changes=defaultdict(dict)
    gold=load(D/'evaluation'/'gold.json')
    core=load(D/'evaluation/statistics.json')
    dense=load(D/'audit/dense.json')
    all_stages=Counter();unique_calls=set(); serial=[]
    for rep in ['0','1']:
        for key,truth in gold.items():
            kdir=D/'runs'/rep/key
            work=D/'workspace'/key
            orig=load(work/'previous.json')
            task=load(kdir/'index.json')
            p=truth['project']; stage=truth['stage']
            check(orig==truth['original'],key)
            check((work/'policy.txt').read_text().strip() in load(kdir/'selector/request.json')['messages'][0]['content'],key+' selector policy')
            selected=task['selected']
            check(set(selected)=={'A4','A5','H5','F12','E5'},key+' arm count')
            sel=selected['A5'];focus=truth['focus']
            check(selected['E5']==(sel if focus in sel else sel[:4]+[focus]),key+' matched exchange')
            check(len(set(sel))==5 and len(set(selected['F12']))==12,key+' budgets')
            for a in ['A4','A5','E5','H5','F12','D5']:
                if a=='D5':
                    sdir=D/'supplement_dense'/rep/key
                    dm=load(sdir/'index.json')
                    fn=D/dm['path']
                    dest=sdir/'files'
                    ids=dm['files']
                else:
                    fn=kdir/'calls'/task['outputs'][a]
                    dest=kdir/'deliveries'/a
                    ids=selected[a]
                unique_calls.add(fn)
                request=load(fn/'request.json')
                check(len(request['messages'])==1,'history contamination')
                message=request['messages'][0]['content']
                check('Records:\n' in message and key not in message and 'focus=' not in message,key+' prompt')
                pre,records=message.split('Records:\n',1)
                check((work/'policy.txt').read_text().strip() in pre,key+' policy')
                check(json.dumps(orig,ensure_ascii=False,separators=(',',':')) in pre,key+' old state')
                lines=records.split('\n')
                blocks=[lines[t]+'\n'+lines[t+1] for t in range(0,len(lines),2)]
                expected_blocks=[(work/(code+'.txt')).read_text().strip() for code in ids]
                check(sorted(blocks)==sorted(expected_blocks),key+' body leakage')
                response=load(fn/'response.json')['answer']
                check(response['model']==request['model'] and request['options']['temperature']==0,key+' engine')
                try: raw=json.loads(response['message']['content'])
                except (KeyError,ValueError):raw={}
                if not isinstance(raw,dict):raw={}
                files={n:load(dest/(n+'.json')) for n in ('report','queue') if (dest/(n+'.json')).exists()}
                for n in files:check(encode(files[n])==encode(raw[n]),key+' edited result')
                passed=int(encode(raw)==encode(truth['expected'])==encode(files) and response.get('done_reason')=='stop')
                projects[(rep,p,a)][stage]=passed
                all_stages[(rep,a,stage)]+=passed
                if a=='A5' and stage:changes[rep][p]=focus not in ids and not passed
                serial.append((rep,key,a,passed))
    independent={};extra={}
    for file in (D/'evaluation/predictions.csv',D/'audit/dense_predictions.csv'):
        with file.open(encoding='utf-8-sig') as fp:
            for row in csv.DictReader(fp):
                independent[(row['rep'],row['key'],row['arm'])]=int(row['passed'])
    check(len(independent)==len(serial)==576,'prediction count')
    check(all(independent[r,k,a]==v for r,k,a,v in serial),'one or more scores differ')
    n={};summ={}
    for rep in ['0','1']:
        units=sorted({x[1] for x in projects})
        for a in ('A4','A5','E5','H5','F12','D5'):
            result={p:int(len(projects[rep,p,a])==2 and all(projects[rep,p,a].values())) for p in units}
            info=dense[rep]['summary'] if a=='D5' else core[rep]['arms'][a]
            check(sum(result.values())==info['both'],rep+a+' paired')
            check(all_stages[(rep,a,1)]==info['change'] and all_stages[(rep,a,0)]==info['hold'],rep+a+' stratified')
            n[rep,a]=result
        wins=sum(n[rep,'E5'][p]>n[rep,'A5'][p] for p in units)
        losses=sum(n[rep,'E5'][p]<n[rep,'A5'][p] for p in units)
        m=wins+losses
        test=sum(Fraction(comb(m,j),2**m) for j in range(m+1) if abs(2*j-m)>=abs(wins-losses))
        st=core['primary' if rep=='0' else 'reorder']
        check((wins,losses,float(test))==(st['wins'],st['losses'],st['p_exact']),'test disagreement')
        summ[rep]=dict(wins=wins,losses=losses,p_fraction=str(test))
    repeat=[p for p in units if changes['0'][p] and changes['1'][p]]
    check(repeat==sorted(x[0] for x in core['repeated_miss_and_failure']),'repeat list')
    summary=dict(internal_hashes=len(hashes),score_checks=len(serial),unique_delivery_responses=len(unique_calls),
        selector_responses=len(list((D/'runs').glob('*/*/selector/response.json'))),primary=summ,
        stable_failures=repeat,passed=True)
    (D/'audit'/'independent_scoring.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    print(summary)
if __name__=='__main__':verify()
