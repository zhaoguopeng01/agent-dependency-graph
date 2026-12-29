"""Fit checks for the final G54 public entry after independent defect review."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extended import state,h,check,coverage,hashtext,inputs,BASE,fixed_jobs,REPORT,OP,PICK

def route(read,_):
    path=read('inputs/selector.csv','station','record')
    value=read(path,'test','raw')
    return f'id,value\nmain,{value}\n'
def evaluate(read,_):
    return 'pass' if int(read('work/scalar.csv','main','value'))>=5 else 'hold'

def rebound():
    old='inputs/d0.csv'
    new='inputs/d1.csv'
    choose='inputs/selector.csv'
    out='work/scalar.csv'
    final='work/conclusion.txt'
    jobs={out:(route,None),final:(evaluate,None)}
    cases=[(old,4,4,'hold'),(new,4,4,'hold'),(new,6,4,'hold'),(new,6,7,'pass')]
    activity=[]
    with state() as t:
        for i,(source,a,b,answer) in enumerate(cases,1):
            if i>1:t.restart()
            g=t.g
            g.publish(i,{old:f'id,raw\ntest,{a}\n',new:f'id,raw\ntest,{b}\n',choose:f'id,record\nstation,{source}\n'},f'Check for publication {i}.')
            row=g.run(jobs)
            check(g.dependents(source)==[out] and not g.dependents(old if source==new else new),'inactive source still scheduled')
            check(g.dependents(out)==[final],'lost child')
            check(g.read(final)==answer,'incorrect decision')
            if i==2:check(row['executed']==[out] and row['changed']==[],'equal output not rebound')
            if i==3:check(not row['candidates'] and not row['executed'],'retired source still active after restart')
            if i==4:check(row['executed']==[out,final],'new branch lost')
            activity.append({'stage':i,'source':source,'action':answer,'computed':len(row['executed'])})
    return activity
def warnings():
    with state() as t:
        for i in range(1,4):
            if i>1:t.restart()
            g=t.g;g.publish(i,inputs('A',10+i*7,19,0),'stage '+str(i))
            g.run(fixed_jobs())
        r=coverage(g)
        measured=[p for p in r['union'] if g.inspect(p)['receipt']['current_check']]
        check(set(measured)==set(r['checked_with_alert']) and measured,'loss of distinction')
        check(not r['pending_calculations'] and set(measured)<=set(r['unresolved']),'pending mistaken as resolved')
        g.write(PICK,'id,value\ncurrent,0\n')
        after=coverage(g)
        check({PICK,REPORT,OP}<=set(after['pending_calculations']),'no transitive invalidation')
        check(not set(after['pending_calculations'])&set(after['checked_with_alert']),'stale appeared checked')
        return dict(confirmed_with_alert=len(measured),after_edit_pending=len(after['pending_calculations']))
def read_back():
    with state() as t:
        p='inputs/history.md';q='work/book.md'
        g=t.g;g.publish(1,{p:'Start\nObservation O retained.\nClose\n'},'The observation.')
        g.write(q,'Review history.md:2.')
        ref=g.inspect(q)['refs'][0]
        t.restart();g=t.g;g.publish(2,{p:'Start\nObservation P retained.\nClose\n'},'Recheck dates.')
        response=g.read_ref(ref)
        check(response['text']=='Observation O retained.\n' and not response['active'] and not response['can_authorize'],'source rebind')
        g.write('work/output.md','No decision.')
        seen=g.inspect('work/output.md')['reads']
        check(len(seen)==1 and seen[0]['stage']==1 and seen[0]['returned_at']==2,'old/new audit missing')
        check(seen[0]['lo']==seen[0]['hi']==2 and seen[0]['span']==hashtext(response['text']),'excerpt audit mismatch')
        return dict(original=1,readback=2,recorded_span=True)
def main():
    check(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,'isolated invocation')
    sys.addaudithook(h.deny_external)
    result={fn.__name__:fn() for fn in (rebound,warnings,read_back)}
    print(json.dumps(dict(tested=len(result),passed=len(result),cases=result,source_digest=hashtext((BASE/'g54.py').read_text()),
            test_digest=hashtext(Path(__file__).read_text())),indent=2,sort_keys=True))
if __name__=='__main__':main()
