"""Locked two-stage experiment, local-only, checkpointed by raw request.
The model-facing functions have no argument containing gold labels or file roles.
"""
from retrieval import DIR,read,write,stable,local,load_case,ranked,GEN,model_ok
import hashlib,sys,os,time,json,subprocess,re,datetime,urllib.error
from pathlib import Path
from collections import Counter
from datetime import timezone
RUNS=DIR/'runs'
W=DIR/'workspace'
OUT=DIR/'evaluation'
def utc():return datetime.datetime.now(timezone.utc).isoformat()
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compact(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def signature():
    paths=[DIR/f for f in ['protocol.md','records.py','build.py','audit_input.py','probe.py','retrieval.py','runner.py','analysis.py']]
    paths.extend(OUT/f for f in ['gold.json','source_sha256.json','independent.json','cases.csv'])
    paths+=sorted((DIR/'scores').glob('*.json'))+sorted(p for p in W.glob('*/*') if p.is_file())
    return {str(p.relative_to(DIR)):hashfile(p) for p in paths}
def lock():
    filename=DIR/'experiment.lock.json'
    if filename.exists():raise RuntimeError('Existing lock. Do not overwrite.')
    if list(RUNS.glob('*/**/response.json')):raise RuntimeError('Existing responses')
    assert len(list((DIR/'scores').glob('*.json')))==48
    write(filename,dict(created_utc=utc(),hashes=signature()))
    print('internal lock',hashfile(filename),flush=True)
def verify():
    d=read(DIR/'experiment.lock.json')
    if signature()!=d['hashes']:raise RuntimeError('Protocol or input hash changed')
    for file,digest in read(OUT/'source_sha256.json').items():
        if hashfile(DIR/'data'/file)!=digest:raise RuntimeError(file+' changed')
def check_energy():
    result=subprocess.run(['/usr/bin/pmset','-g','batt'],capture_output=True,text=True,timeout=10).stdout
    n=re.search(r'(\d+)%',result)
    if 'Battery Power' in result and n and int(n.group(1))<40:raise RuntimeError('battery below 40, resume on AC')
def obj(d):
    return {'type':'object','required':list(d),'properties':d,'additionalProperties':False}
def request(prompt,schema,limit):
    return dict(model=GEN,messages=[{'role':'user','content':prompt}],format=schema,think=False,stream=False,
        options={'temperature':0,'seed':27051,'num_ctx':8192,'num_predict':limit},keep_alive='4m')
def base_prompt(policy,prior):
    return ('Continue a work item. The previous files were correct before this intake. All items shown arrived later. '
            'Apply the standing rule cumulatively, preserving queue.slot exactly. No outside facts.\nPolicy: '+policy+
            '\nPrevious files: '+compact(prior)+'\n')
def select_request(key,rep):
    policy,prev,titles,docs=load_case(key)
    hybrid=ranked(key,rep)[-1]
    order=sorted(titles,key=lambda k:stable('choices',key,rep,k))
    prompt=(base_prompt(policy,prev)+'Read at most five files to decide the next report and queue. Select five distinct file codes in order of priority, most useful first. Consider challengers as well as the current entry. '
            'Use the titles, dates and optional full-text keyword + semantic search ranking. '
            'Return JSON {"read":["d01",...]} with five actual directory codes.\nDirectory:\n'+
            '\n'.join(k+' '+titles[k] for k in order)+'\nSearch ranking (best first): '+' '.join(hybrid))
    schema=obj({'read':dict(type='array',items={'type':'string'},minItems=5,maxItems=5)})
    return request(prompt,schema,85)
def document_request(key,rep,selected):
    policy,prev,titles,docs=load_case(key)
    order=sorted(selected,key=lambda k:stable('content',key,rep,k))
    prompt=(base_prompt(policy,prev)+'Use the read records below. If none warrants a change retain the previous entry. '
        'Records are shown in arbitrary order. Check numbers, eligibility, and any explicit relationships. '
        'Deliver the complete report and queue, even if unchanged. Copy names and IDs exactly. '
        'Return one compact JSON object with the same keys and data types as the previous files. No explanations.\nRecords:\n'+
        '\n'.join(docs[k] for k in order))
    s={'type':'string'}
    value={'type':'integer'} if type(prev['report']['value']) is int else s
    schema=obj({'report':obj({'id':s,'value':value}),'queue':obj({'target':s,'slot':s})})
    return request(prompt,schema,160)
def decode(response):
    try:
        content=response['message']['content']
        def pairs(seq):
            if len(dict(seq))!=len(seq):raise ValueError('duplicate keys')
            return dict(seq)
        z=json.loads(content,object_pairs_hook=pairs)
        return z if isinstance(z,dict) else {}
    except (ValueError,KeyError,TypeError):return {}
def infer(req,dest):
    # Every actual call has an immutable request and raw response. Only transport failures retry.
    rq=dest/'request.json';rp=dest/'response.json'
    if rp.exists():
        if read(rq)!=req:raise RuntimeError('request changed')
        return read(rp)
    if rq.exists() and read(rq)!=req: raise RuntimeError('stale request')
    write(rq,req)
    for attempt in range(3):
        check_energy()
        begin=utc();t=time.monotonic()
        try:
            result=local('chat',req,timeout=240)
            if 'message' not in result:raise RuntimeError(str(result)[:180])
            write(rp,dict(utc=begin,elapsed=time.monotonic()-t,answer=result))
            return read(rp)
        except (OSError,TimeoutError,urllib.error.HTTPError) as exc:
            msg=repr(exc)
            if isinstance(exc,urllib.error.HTTPError):msg+=' '+str(exc.read()[:220])
            write(dest/('network_error_%d.json'%attempt),dict(utc=begin,error=msg))
            print('transport',msg,flush=True)
            if attempt==2:raise
            time.sleep(3)
def choose(raw,hybrid):
    ids=raw.get('read')
    if not isinstance(ids,list):ids=[]
    chosen=list(dict.fromkeys(x for x in ids if isinstance(x,str) and x in hybrid))[:5]
    complete=len(chosen)==5 and len(ids)==5
    return (chosen+[k for k in hybrid if k not in chosen])[:5],complete
def selections(a,rrf,focus):
    # Only the evaluator uses the focal file identity. It never transmits a label.
    return {'A4':a[:4],'A5':a,'H5':rrf[:5],'F12':rrf,'E5':a if focus in a else a[:4]+[focus]}
def run_one(key,rep,focus):
    d=RUNS/str(rep)/key
    _,_,fusion=ranked(key,rep)
    result=infer(select_request(key,rep),d/'selector')
    chosen,ok=choose(decode(result['answer']),fusion)
    sel=selections(chosen,fusion,focus)
    ds={};sources={}
    # Schedule by request hash, independent of treatment name. Greedy-equal requests use one call.
    for arm,ids in sel.items():
        req=document_request(key,rep,ids)
        h=hashlib.sha256(compact(req).encode()).hexdigest()[:18]
        ds[h]=req;sources[arm]=h
    for h in sorted(ds,key=lambda z:stable('order',key,rep,z)):
        r=infer(ds[h],d/'calls'/h)
        output=decode(r['answer'])
        for arm,x in sources.items():
            if x!=h:continue
            for field in ('report','queue'):
                if field in output:write(d/'deliveries'/arm/(field+'.json'),output[field])
    write(d/'index.json',{'selected':sel,'selector_valid':ok,'outputs':sources})
    return len(ds)+1
def run(rep):
    verify();model_ok(GEN)
    gold=read(OUT/'gold.json')
    cases=sorted(gold,key=lambda k:stable('seq',rep,k))
    for i,k in enumerate(cases,1):
        t=time.monotonic()
        n=run_one(k,rep,gold[k]['focus'])
        print(utc(),rep,i,k,n,round(time.monotonic()-t,1),flush=True)
    print('RUN COMPLETE',rep,utc(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='lock':lock()
    elif sys.argv[1]=='verify': verify();print('Verified frozen inputs.')
    else:
        for rep in map(int,sys.argv[1:]):
            if rep not in (0,1):raise ValueError(rep)
            run(rep)

