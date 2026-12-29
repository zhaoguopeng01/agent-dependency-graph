"""Descriptive D5 analysis added after comparing retrieval ranks. Never part of the main test."""
from runner import *
from analysis import count,evaluate,units
from diagnostics import rows_csv,SUP
import statistics
BASE=DIR/'supplement_dense'
def get_input(i,k):
    ids=ranked(k,i)[1][:5]
    return ids,document_request(k,i,ids)
def destination(i,k):
    return BASE/str(i)/k
def identity(req):
    return hashlib.sha256(compact(req).encode()).hexdigest()[:18]
def run(i):
    verify();verify_extra();model_ok(GEN)
    # Only use opaque workspace ids and rankings. No gold input for the selector or generator.
    keys=sorted((w.name for w in W.iterdir() if w.is_dir()),key=lambda k:stable('dense_order',i,k))
    new=0
    for n,key in enumerate(keys,1):
        dest=destination(i,key)
        ids,req=get_input(i,key)
        candidate=RUNS/str(i)/key/'calls'/identity(req)
        reuse=(candidate/'response.json').is_file()
        if reuse:
            assert read(candidate/'request.json')==req
            r=read(candidate/'response.json')
            origin=candidate
        else:
            origin=dest/'call'
            r=infer(req,origin);new+=1
        out=decode(r['answer'])
        for field in ('report','queue'):
            if field in out:write(dest/'files'/(field+'.json'),out[field])
        write(dest/'index.json',dict(files=ids,path=str(origin.relative_to(DIR)),reused=reuse,request_id=identity(req)))
        if n%8==0:print('D5',i,n,'non-overlap',new,utc(),flush=True)
    print('D5 COMPLETE',i,new)
def score():
    verify();verify_extra()
    g=read(OUT/'gold.json')
    rows=[];report={}
    for i in (0,1):
        actual=0;evals=0;inputs=0;wall=0
        for k,case in g.items():
            d=destination(i,k);meta=read(d/'index.json')
            source=DIR/meta['path']
            resp=read(source/'response.json')
            ids,req=get_input(i,k)
            assert ids==meta['files'] and req==read(source/'request.json')
            correct,rp,qp,valid,raw=evaluate(d/'files',resp,case['expected'])
            tin,tout,t=units(resp)
            if not meta['reused']:
                actual+=1;evals+=tout;inputs+=tin;wall+=t
            rows.append(dict(rep=i,key=k,project=case['project'],family=case['kind'],stage=case['stage'],arm='D5',passed=correct,
                report=rp,queue=qp,valid=valid,kept_old=int(raw==case['original']),focus=case['focus'],
                found=int(case['focus'] in ids),read_docs=' '.join(ids),input_tok=tin,output_tok=tout,
                wall_s=t,target=compact(case['expected']),output=compact(raw),reuse=int(meta['reused'])))
        part=[x for x in rows if x['rep']==i]
        report[str(i)]=dict(summary=count(part,'D5'),
                   families={f:count([x for x in part if x['family']==f],'D5') for f in ('match','release','catalog')},
                   new_calls=actual,new_input=inputs,new_output=evals,new_wall_s=wall)
    rows_csv(SUP/'dense_predictions.csv',rows)
    write(SUP/'dense.json',report)
    print([(i,r['summary']['both'],r['new_calls']) for i,r in report.items()])
def verify_extra():
    lock_extra=read(BASE/'scope.json')
    assert lock_extra['file_hash']==hashfile(DIR/'extra_dense.py')
    assert lock_extra['main']==hashfile(DIR/'experiment.lock.json')
if __name__=='__main__':
    if sys.argv[1]=='lock':
        assert not BASE.exists()
        write(BASE/'scope.json',dict(created=utc(),file_hash=hashfile(DIR/'extra_dense.py'),
              main=hashfile(DIR/'experiment.lock.json'),status='descriptive only, chosen after rank inspection',
              scope='Top five dense retrieval without LLM selector. Same two orders and writing prompts. No additional primary test.'))
    elif sys.argv[1]=='score':score()
    else:
        for i in map(int,sys.argv[1:]):run(i)

