"""Instrumented read/write development probe. Python 3.12 -I -B -S trial.py.
Closed single-writer DAG with immutable pure functions and unique record IDs.
Release order is fixed. No dependency declaration or inferred validity approval.
"""
import csv, io, json, sys, tempfile, time, inspect
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from host import Review,GraphAdapter,canonical,require,sha

def packets(a,b,comment,flip=False,main='east'):
    rows=[f'east,{a},100,{comment}',f'west,{b},100,stable']
    if flip: rows.reverse()
    return {'inputs/eval.csv':'id,hits,positives,note\n'+'\n'.join(rows)+'\n',
            'inputs/design.csv':'id,cohort\nmain,'+main+'\nanchor,west\n',
            'inputs/audit.csv':'id,cutoff,unused\nrelease,78,'+comment+'\n'}
# Two cohorts start with equal recalls, one is corrected, a note-only update
# follows, and finally a reassignment is made before the other cohort changes.
RELEASES=[packets(80,80,'initial'),packets(75,80,'edited',True),
          packets(75,80,'checked'),packets(75,80,'checked',main='west'),
          packets(81,73,'corrected',True,main='west'),
          # Change cohort with no value change, then update the new source only.
          packets(73,73,'revision'),packets(82,73,'revision'),packets(82,85,'archived')]

# The business computations below specify only ordinary data operations.
# The scheduler is never given the set of inputs used for an output.
def estimate(read,group):
    name=read('inputs/design.csv',group,'cohort')
    hits=int(read('inputs/eval.csv',name,'hits'))
    total=int(read('inputs/eval.csv',name,'positives'))
    return 'id,recall\nresult,'+str(100*hits/total)+'\n'
def caption(read,group):
    value=read('work/'+group+'.csv','result','recall')
    return f'The {group} analysis yielded {value}% recall.\n'
def schedule(read,_):
    score=float(read('work/main.csv','result','recall'))
    cutoff=float(read('inputs/audit.csv','release','cutoff'))
    return 'id,action\nbatch,'+('release' if score>=cutoff else 'pause')+'\n'
def notice(read,_):
    action=read('work/jobs.csv','batch','action')
    return 'Operator instruction: '+action+' the batch.\n'

JOBS={'work/main.csv':(estimate,'main'),'work/anchor.csv':(estimate,'anchor'),
      'work/main.md':(caption,'main'),'work/anchor.md':(caption,'anchor'),
      'work/jobs.csv':(schedule,None),'work/notice.md':(notice,None)}

def cell(src,key,col):
    reader=csv.DictReader(io.StringIO(src),strict=True)
    fields=reader.fieldnames
    require(len(fields)==len(set(fields)) and 'id' in fields and col in fields,'schema')
    found=[]
    for row in reader:
        require(None not in row and None not in row.values(),'invalid row')
        if row['id']==key:found.append((reader.line_num,row[col]))
    require(len(found)==1,'missing or ambiguous identifier')
    return found[0]

class Runner:
    def __init__(self,root,mode):
        self.r=Review(GraphAdapter(root))
        self.mode=mode
        self.stats=Counter()
        self.receipts={}
        self.reverse=defaultdict(set)
        self.files={}
        self.log=[]
        self.stages=[]
    def read(self,p):
        s=self.r.read(p)
        self.stats['file_reads']+=1
        self.stats['read_bytes']+=len(s.encode())
        return s
    def execute(self,p,stage):
        fn,arg=JOBS[p]
        used=[]
        def get(path,ident,col):
            text=self.read(path)
            n,v=cell(text,ident,col)
            used.append(dict(path=path,version=sha(text),identifier=ident,
                             line=n,field=col,value=v))
            return v
        result=fn(get,arg)
        self.stats['evaluations']+=1
        changed=self.r.work.get(p)!=result
        if changed:
            self.r.write(p,result)
            self.stats['writes']+=1
        receipt=dict(stage=stage,op=fn.__name__,operation_hash=sha(inspect.getsource(fn)),
                     argument=arg,reads=used,output=p,value=result,
                     digest=sha(result),written=changed)
        if self.mode=='stale' and not changed:
            # Negative control: keep previous bindings whenever the output is unchanged.
            self.log.append(dict(receipt,diagnostic_not_installed=True))
            return False
        if self.mode in ('index','stale'):
            for row in self.receipts.get(p,{}).get('reads',[]):
                self.reverse[row['path']].discard(p)
            for row in used:self.reverse[row['path']].add(p)
        self.receipts[p]=receipt
        self.log.append(receipt)
        return changed
    def stage(self,n,files):
        before=dict(self.r.work)
        prev=self.files
        self.r.start(n,files,'Refresh both recall estimates, their captions, and the release decision. Revision '+str(n))
        self.files=files
        events={p for p in set(prev)|set(files) if prev.get(p)!=files.get(p)}
        checked={};todo=set();ran=[];details=[]
        def test(target):
            changed=False
            for row in self.receipts[target]['reads']:
                self.stats['tested_fields']+=1
                path=row['path']
                if path not in events:continue
                if path not in checked:checked[path]=self.read(path)
                v=checked[path]
                line,value=cell(v,row['identifier'],row['field'])
                details.append(dict(target=target,path=path,field=row['field'],id=row['identifier'],
                        from_line=row['line'],to_line=line,from_head=row['version'],to_head=sha(v),
                        different=value!=row['value']))
                if value!=row['value']:changed=True
            return changed
        def dispatch(path):
            todo.update(self.reverse.get(path,()))
        if self.mode in ('index','stale'):
            for path in events:dispatch(path)
        for p in JOBS:
            if n==1 or self.mode=='full' or ((self.mode=='scan' or p in todo) and test(p)):
                ran.append(p)
                if self.execute(p,n):
                    events.add(p)
                    if self.mode in ('index','stale'):dispatch(p)
        after=dict(self.r.work)
        self.stages.append(dict(stage=n,evals=ran,checked=details,outputs=after,
            changed=sorted(p for p in after if before.get(p)!=after[p])))
        self.r.g.end_stage()
    def run(self):
        t=time.perf_counter()
        try:
            for i,docs in enumerate(RELEASES,1):self.stage(i,docs)
            return dict(mode=self.mode,counts=dict(self.stats),stages=self.stages,events=self.log,
                        receipt_bytes=len(canonical(self.log).encode()),
                        elapsed_ms=round((time.perf_counter()-t)*1000,2))
        finally:self.r.g.close()
def main():
    trials={}
    for mode in ['full','scan','index','stale']:
        with tempfile.TemporaryDirectory() as root:
            trials[mode]=Runner(Path(root).resolve(),mode).run()
    reference=trials['full']['stages']
    require(any(x['outputs']['work/notice.md']!=y['outputs']['work/notice.md']
                for x,y in zip(reference,reference[1:])), 'no action change')
    for name,t in trials.items():
        t['different']=[dict(stage=x['stage'],paths=[p for p in JOBS if x['outputs'][p]!=y['outputs'][p]])
                     for x,y in zip(t['stages'],reference) if x['outputs']!=y['outputs']]
        if name=='stale':
            print('diagnostic',t['different'])
            require(any('work/notice.md' in x['paths'] for x in t['different']),'missing stale negative')
            continue
        for row,ref in zip(t['stages'],reference):
            require(row['outputs']==ref['outputs'],'output differs from full recomputation')
            if name!='full':
                require(set(ref['changed'])<=set(row['evals']),'missed changed output')
            if name=='index':
                require(row['evals']==trials['scan']['stages'][row['stage']-1]['evals'],'incremental disagreement')
        print(name,t['counts'],t['receipt_bytes'],t['elapsed_ms'],[len(r['evals']) for r in t['stages']])
    for x in trials['index']['stages']:
        print('T',x['stage'],len(x['changed']),x['outputs']['work/notice.md'].strip())
    bundle=dict(releases=RELEASES,trials=trials,
        pins={p.name:sha(p.read_text()) for p in [Path(__file__),ROOT.parent/'host.py',ROOT.parent/'impact.py']})
    (ROOT/'evidence.json').write_text(json.dumps(bundle,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
