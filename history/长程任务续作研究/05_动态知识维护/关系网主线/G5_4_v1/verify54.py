"""Run the G5.4 local release checks. All graph roots are fresh and disposable."""
import sys,tempfile,json
from pathlib import Path
from copy import deepcopy
from contextlib import contextmanager
sys.path.insert(0,str(Path(__file__).resolve().parent))

def offline(name,args):
    if name in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','subprocess.Popen','os.system'}:
        raise PermissionError('offline run')

sys.addaudithook(offline)
from g54 import G54,R1,sha,require,digest,checked
sys.path.insert(0,str(R1/'ops'))
import trial

def denied(action):
    try:action()
    except (KeyError,ValueError,RuntimeError):return
    raise AssertionError('invalid input accepted')

@contextmanager
def fresh():
    with tempfile.TemporaryDirectory() as root:
        path=Path(root).resolve()
        pool=[]
        def get(seal=None):
            graph=G54(path) if seal is None else G54.resume(path,seal)
            pool.append(graph)
            return graph
        try:yield get
        finally:
            for graph in pool:graph.close()

def reopen(g,get):
    seal=g.end_stage()
    g.close()
    return get(seal)

def eight():
    for line in (R1/'ops/SHA256SUMS').read_text().splitlines():
        h,p=line.split('  ',1)
        checked(R1/'ops'/p,h)
    truth=json.loads((R1/'ops/evidence.json').read_text())['trials']['full']['stages']
    outcomes=[]
    with fresh() as get:
        g=get()
        for n,src in enumerate(trial.RELEASES,1):
            g.publish(n,src,'Reevaluate stage '+str(n))
            run=g.run(trial.JOBS)
            output=truth[n-1]['outputs']
            receipt=g.inspect('work/main.csv')['receipt']
            for p,t in output.items():require(g.read(p)==t,p)
            outcomes.append(dict(stage=n,executed=run['executed'],changed=run['changed'],
                 candidates=run['candidates'],field_checks=len(run['checks']),visited_fields=run['visited_fields'],
                 bound=receipt['reads'][1]['identifier'],action=output['work/notice.md'].strip()))
            g=reopen(g,get)
        require(g.stats()['computed']==27 and sum(len(r['changed']) for r in outcomes[1:])==20,
                'computation drift')
        require(outcomes[5]['bound']=='east' and outcomes[4]['bound']=='west'
                and outcomes[5]['changed']==[] and outcomes[5]['executed']==['work/main.csv'],'same-value rebinding')
        require('pause' in outcomes[5]['action'] and 'release' in outcomes[6]['action'],'missing next action')
        return dict(agreed=sum(len(r['outputs']) for r in truth),counters=g.stats(),records=outcomes)

def archive():
    path='inputs/p.md';work='work/c.csv'
    old='头\n'+('大'*9000)+'\n末\n'
    with fresh() as get:
        g=get()
        g.publish(1,{path:old,'inputs/other.md':'no'},'第一次任务')
        require(g.read(path,lo=2,hi=2)=='大'*9000+'\n','page integrity')
        g.write(work,'topic,path,first,last\nclaim,p.md,2,2\n')
        ref=g.inspect(work)['refs'][0]
        require(g.read_ref(ref)['active'],'citation origin')
        g=reopen(g,get)
        new='插入行\n'+old
        g.publish(2,{path:new,'inputs/other.md':'no','inputs/inbox.txt':'new facts'},'新任务')
        require(g.task(1)=='第一次任务' and g.read(path,stage=1,lo=2,hi=2)=='大'*9000+'\n','past')
        r=g.review()
        require(r['changes']['added']==['inputs/inbox.txt'] and work in r['unresolved'],'independent changes')
        event=next(e for e in r['events'] if e['kind']=='citation')
        docs=g.recheck(event)
        require(docs['expanded'] and docs['current']['text']==new and docs['previous']['text']==old,'shift')
        denied(lambda:g.recheck(dict(event,current='other')))
        g.write(work,'topic,path,first,last\nclaim,p.md,2,2\n')
        require(g.inspect(work)['refs'][0]==ref and not g.read_ref(ref)['active'],'do not repin unchanged text')
        denied(lambda:g.read_ref(dict(ref,first=1)))
        g=reopen(g,get)
        g.publish(3,{'inputs/other.md':'no'},'撤回')
        latest=next(e for e in g.review()['events'] if e['kind']=='citation' and e['stage']==3)
        require(g.recheck(latest)['current'] is None and g.read_ref(ref,context=True)['text']==old,'removed')
        require(not g.recheck(event)['source_live'],'superseded event')
        return dict(old_pin=ref['doc'],pages=g.stats()['open_pages'],unresolved=g.review()['union'])

def working():
    with fresh() as get:
        g=get()
        old='The amber cart carries twelve numbered audio receivers.\n'
        other='The grey cart carries twelve numbered video receivers.\n'
        docs={'inputs/x.md':'The inventory is published.'}
        g.publish(1,docs,'Maintain the handoff.')
        g.write('work/a',old);g.write('work/b',other)
        for p in ['work/a','work/b']:g.read(p)
        cases={'work/quote':'Opening stock\n'+old,
               'work/note':'Set out twelve receivers from the amber trolley.',
               'work/both':'Assign twenty-four handsets across the two loads.',
               'work/other':'Switch on the reading desk lamp.'}
        for p,t in cases.items():g.write(p,t)
        g=reopen(g,get)
        g.publish(2,docs,'Update the dispatch.')
        for p,t in cases.items():g.write(p,t)
        require(g.inspect('work/note')['reads']==[] and
                all(x['prior_only'] for x in g.inspect('work/note')['links']),'read inherited')
        g.write('work/a',old.replace('twelve','seven'))
        report=g.review()
        require(set(report['candidates'])&cases.keys()==cases.keys()-{'work/other'},'work candidates')
        require(report['authorizations']==0,'unapproved')
        return dict(candidates=report['candidates'],authorizations=report['authorizations'])

def choose(read,arg):
    name=read('inputs/choice.csv','present','group')
    value=read('inputs/'+name+'.csv','row','value')
    return 'id,metric\nresult,'+value+'\n'

def render(read,arg):
    return arg+' '+read('work/m.csv','result','metric')

def branch():
    # New file at the same value. The next stage touching only the retired file
    # must not enter the calculation queue. Then skip a release and resume.
    with fresh() as get:
        g=get()
        m='work/m.csv';r='work/render.md';a='inputs/a.csv';b='inputs/b.csv';c='inputs/choice.csv'
        jobs={m:(choose,None),r:(render,'value')}
        stages=[]
        for n,(selector,x,y) in enumerate([('a',6,6),('b',6,6),('b',7,6),('b',7,9),('b',7,9)],1):
            g.publish(n,{a:f'id,value\nrow,{x}\n',b:f'id,value\nrow,{y}\n',c:'id,group\npresent,'+selector},
                      'Current report')
            if n!=4:
                result=g.run(jobs)
                if n==2:require(result['executed']==[m] and result['changed']==[],'wrong equal swap')
                if n==3:require(not result['candidates'] and result['visited_fields']==0,'old pointer retained')
                if n==5:require(result['executed']==[m,r] and g.read(r)=='value 9','skip state')
                stages.append(result['executed'])
            else:require(m in g.review()['pending_calculations'],'unrun change lost')
            g=reopen(g,get)
            if n>=2:require(g.dependents(a)==[] and g.dependents(b)==[m],'reverse index drift')
        return stages

def reject():
    with fresh() as get:
        g=get()
        g.publish(1,{'inputs/x':'any'},'review')
        g.write('work/x','see missing.md:4')
        require(g.inspect('work/x')['errors'],'bad path')
        g.write('work/x','new text')
        require('work/x' in g.review()['unresolved'],'lost pending')
        seal=g.end_stage()
        g.close()
        denied(lambda:get(dict(seal,pin='0'*64)))
        g=get(seal)
        g.publish(2,{'inputs/x':'any'},'review')
        denied(lambda:g.run({'work/reject':(choose,None)}))
        denied(g.end_stage)
    return 'rejected invalid pin, missing input and partial seal'

def pick(read,arg,pref=None):
    option=arg if arg else pref
    return read('inputs/x.csv','sample',next(iter(option['scope'][0])))

def order_and_partial():
    with fresh() as get:
        g=get()
        docs={'inputs/x.csv':'id,x,y\nsample,11,22\n'}
        def params(order):
            return {'scope':[dict.fromkeys(order,0)]}
        def fn(read,arg,*,opt=params('xy')):
            return read('inputs/x.csv','sample',next(iter(opt['scope'][0])))
        for n,order in enumerate(['xy','yx'],1):
            g.publish(n,docs,'Review')
            fn.__kwdefaults__={'opt':params(order)}
            pick.__defaults__=(params(order),)
            paths={'work/a':(pick,params(order)),'work/b':(pick,None),'work/c':(fn,None)}
            result=g.run(paths)
            require(len(result['executed'])==3 and all(g.read(p)==str(11*n) for p in paths),'order drift')
            g=reopen(g,get)
            require(list(g.inspect('work/a')['receipt']['argument']['scope'][0])==list(order),'order lost on resume')
        g.publish(3,docs,'Update')
        g.write('work/from','Not read 1.\nThe observed record.\nNot read 3.')
        g.read('work/from',lo=2,hi=2)
        g.write('work/to','Not read 1. The observed record. Not read 3.')
        lines=[x['line'] for x in g.inspect('work/to')['links'] if x['path']=='work/from']
        require(lines==[2],'inferred a read outside the interval')
        g.write('work/from','Not read 1.\nThe corrected record.\nNot read 3.')
        ev=next(x for x in g.review()['events'] if x['target']=='work/to')
        require(g.recheck(ev)['previous']['first']==2,'wrong range')
        return 'argument and both defaults preserved, range quote restricted'

def main():
    checks={f.__name__:f() for f in (eight,archive,working,branch,reject,order_and_partial)}
    checks['entry_sha256']=digest(Path(__file__).with_name('g54.py').read_bytes())
    checks['test_sha256']=digest(Path(__file__).read_bytes())
    print(json.dumps(checks,sort_keys=True,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
