"""Independent black-box exercises through public G54 only. No network or tasks."""
import datetime
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from contextlib import contextmanager
from copy import deepcopy
import traceback

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
def check(value,msg):
    if not value:raise AssertionError(msg)
def deny_external(name,args):
    if name.startswith('socket.') or name in ('subprocess.Popen','os.system','os.exec'):
        raise AssertionError('local only')
def hashtext(text):return hashlib.sha256(text.encode('utf8')).hexdigest()
def baselines():
    manifest=json.loads((HERE/'START.json').read_text())
    check(hashtext((HERE/'01_监督范围.md').read_text())==manifest['preregistered'],'changed scope')
    sizes=[]
    for path,record in manifest.items():
        if not path.startswith('..'):continue
        base=HERE/path
        index=(base/'SHA256SUMS').read_bytes()
        check(hashlib.sha256(index).hexdigest()==record['sha256'],'old version marker drift')
        lines=index.decode('utf8').splitlines()
        check(len(lines)==record['count'],'wrong inherited count')
        for row in lines:
            h,p=row.split('  ',1)
            check(hashlib.sha256((base/p).read_bytes()).hexdigest()==h,'inherited file drift: '+p)
        sizes.append(len(lines))
    return sizes
def denied(fn,desc):
    try:fn()
    except (KeyError,ValueError,RuntimeError,TypeError,PermissionError,FileNotFoundError,IndexError,AssertionError) as err:
        return type(err).__name__
    raise AssertionError('accepted '+desc)
def coverage(g):
    r=g.review()
    check(r['authorizations']==0,'approval from review')
    for f in ('native','candidates','unresolved'):check(set(r[f])<=set(r['union']),'risk hidden '+f)
    return r

class Trial:
    def __init__(self,root):
        self.root=root
        self.g=G54(root)
    def restart(self):
        seal=self.g.end_stage()
        self.g.close()
        self.g=G54.resume(self.root,seal)
        return seal
    def close(self):self.g.close()

@contextmanager
def state():
    with tempfile.TemporaryDirectory() as d:
        t=Trial(Path(d).resolve())
        try:yield t
        finally:t.close()

def citation_positions():
    p='inputs/p1/minute.md';q='inputs/audit.csv';w='work/basis.csv'
    left='甲线有效。\n乙线暂停。\n'; right='id,sample\nE,12\nW,7\n'
    data={p:left,q:right,'short.md':'版本一','inputs/short.md':'版本二'}
    rows='topic,path,first,last\nmethod,p1/minute.md,2,2\nsource,audit.csv,*,*\n'
    bad='topic,path,first,last\nmethod,short.md,1,1\nsource,../audit.csv,1,1\nstep,p1/minute.md,3,2\n'
    with state() as t:
        g=t.g;g.publish(1,data,'核查方法和采样。')
        check(g.read(p,lo=2,hi=2)=='乙线暂停。\n','current location')
        g.write(w,rows)
        a=g.inspect(w)
        found={(v['path'],v['first'],v['last']) for v in a['refs']}
        check(found=={(p,2,2),(q,1,3)} and not a['errors'],'wrong relative references')
        check(any(x['path']==p and x['lo']==x['hi']==2 for x in a['reads']),'missing span receipt')
        check(not any(x['path']==q for x in a['reads']),'citing is not reading')
        original=deepcopy(a['refs'])
        a['refs'].clear()
        check(g.inspect(w)['refs']==original,'public inspect alias')
        g.write('work/decline.csv',bad)
        b=g.inspect('work/decline.csv')
        check(not b['refs'] and b['errors'],'ambiguous or out-of-range reference')
        g.write('work/note.md','Methods reference p1/minute.md:1-2.')
        check(any(x['path']==p and x['first']==1 and x['last']==2 for x in g.inspect('work/note.md')['refs']),'inline alias')
        coverage(g)
        t.restart();g=t.g;g.publish(2,{**data,p:'甲线有效。\n乙线更换。\n'},'新任务，保留早期历史。')
        check(g.read(p,lo=2,hi=2,stage=1)=='乙线暂停。\n','prior line drift')
        check(g.inspect(w)['refs']==original,'historical citation rebound')
        g.write('work/r.md','本次只查询历史的具体行。')
        rr=g.inspect('work/r.md')['reads']
        check(not any(v['stage']==2 and v['path']==p for v in rr),'past receipt became current')
        review=coverage(g)
        check(w in review['union'],'reference not checked')
        return {'good':len(found),'bad':len(b['errors']),'past_binding_kept':True}

def page_history():
    p='inputs/long.md';w='work/noise.md'
    s='交接前言\n'+'样本读数为零点三。'*1100+'末尾🌿\n';new='更新。\n'
    with state() as t:
        g=t.g;g.publish(1,{p:s},'审读记录。')
        check(g.read(p)==s,'missing long full text')
        item=next(z for z in g.query('list')['items'] if z['path']==p)
        kwargs=dict(path=p,rev=item['rev'],first=2,last=2)
        parts=[]
        while True:
            z=g.query('open',**kwargs);parts.append(z['text'])
            if z.get('next_offset') is None:break
            check(z['next_offset']>kwargs.get('offset',0),'bad pagination')
            kwargs['offset']=z['next_offset']
        check(len(parts)>1 and ''.join(parts)==s.splitlines(keepends=True)[1],'wrong native pagination')
        g.write(w,'Reference long.md:2.')
        t.restart();g=t.g;g.publish(2,{p:new},'更改阶段目标。')
        check(g.read(p,stage=1)==s and g.read(p)==new,'long current/old mix')
        check(w in coverage(g)['union'],'lost prior long reference')
        return {'pages':len(parts),'bytes':len(s.encode())}
def queries():
    p='inputs/design.md'; w='work/draft.md'
    with state() as t:
        g=t.g;g.publish(1,{p:'Weigh each beaker twice.\n'},'Keep the beaker log.')
        g.write(w,'Follow inputs/design.md:1.')
        t.restart();g=t.g
        g.publish(2,{p:'Weigh each beaker three times.\n'},'Verify the beaker revision.')
        outcomes={}
        for op,args in [('list',{}),('next',{}),('basis',{}),('search',{'query':'beaker','mode':'line'}),
                         ('open',{'path':p}),('previous',{'path':p}),('check',{'path':w})]:
            result=g.query(op,**args)
            check(isinstance(result,dict) and 'error' not in result and result.get('status')!='unavailable',op+' unavailable')
            outcomes[op]=result.get('state','ok')
            if op=='previous':
                check(any('twice' in e['text'] and e['historical'] for e in result['versions']),'old source lost')
            if op=='open':check('three' in result['text'],'wrong open')
        coverage(g)
        return outcomes
def ordinary_work():
    p,q='work/p1.md','work/p2.md'
    w='work/followup.md'
    a='The indigo arm stores seventeen filters for spectroscopy.\n'
    b='The orange arm stores eight filters for the imaging system.\n'
    files={'inputs/task.md':'Confirm both arms.'}
    with state() as t:
        g=t.g;g.publish(1,files,'Prepare filter notes.')
        g.write(p,a);g.write(q,b);g.read(p)
        g.write(w,'First pass\n'+a)
        g.write('work/other.md','Record the number of filters in the indigo arm.')
        k=g.inspect(w)
        check(any(x['path']==p for x in k['links']),'ordinary quote missing')
        check(not any(x['path']==q for x in k['links']),'unread draft assumed used')
        check(any(x['path']==p for x in g.inspect('work/other.md')['reads']),'read lost on second draft')
        t.restart();g=t.g;g.publish(2,files,'Second handoff.')
        g.write(p,a.replace('seventeen','nine'))
        r=coverage(g)
        check(w in r['union'],'ordinary draft update missed')
        g.write(w,'Revision pending. No conclusion yet.')
        check(w in coverage(g)['unresolved'],'rewrite erased unresolved work')
        t.restart();g=t.g;g.publish(3,files,'Use earlier work and verify it independently.')
        check(w in coverage(g)['unresolved'],'resume erased unresolved work')
        return {'retained_after_rewrite':True,'retained_after_restart':True}
def releases():
    a,b,c='inputs/first.md','inputs/second.md','inputs/supplement.md'
    w='work/log.md'
    with state() as t:
        g=t.g;g.publish(1,{a:'Inspect the turbine.\n',b:'The gauge needs servicing.\n'},'Review the log.')
        g.write(w,'Service the gauge under second.md:1.')
        t.restart();g=t.g
        g.publish(2,{a:'Inspect both turbines.\n',c:'New paragraph has no earlier anchors.'},'Check all new material.')
        r=coverage(g)
        for k,p in [('added',c),('modified',a),('removed',b)]:
            check(set(r['changes'][k])=={p},k+' delta')
        check(w in r['union'],'withdrawn source missed')
        return {'delta':r['changes'],'withdrawn_flagged':True}
def candidate_route():
    totals={'read':0,'unread':0}
    terms=['The amber cart carries twelve numbered audio receivers.\n','The grey cart carries twelve numbered video receivers.\n']
    changed=[t.replace('twelve','nine') for t in terms]
    paths=['work/w1.md','work/w2.md']
    rows={'work/m1.md':'Set out twelve receivers from the amber trolley.',
          'work/m2.md':'Set out twelve receivers from the grey trolley.',
          'work/m3.md':'Assign twenty-four handsets across the two loads.',
          'work/m4.md':'Switch on the reading desk lamp.',
          'work/m5.md':'Packing memo\n'+terms[0],'work/m6.md':'Packing memo\n'+terms[1]}
    evidence={'inputs/calendar.md':'Keep the room inventory current.\n'}
    for read in [True,False]:
        for first in [0,1]:
            for edited in [0,1]:
                for delayed in [True,False]:
                    with state() as t:
                        g=t.g;g.publish(1,evidence,'Maintain the instrument register and the internal notes.')
                        for p,text in zip(paths,terms):g.write(p,text)
                        for row,text in rows.items():
                            if read:
                                for i in (first,1-first):g.read(paths[i])
                            g.write(row,text)
                        if delayed:
                            t.restart();g=t.g;g.publish(2,evidence,'Review dispatch decisions. Check the new counts.')
                        g.write(paths[edited],changed[edited])
                        r=coverage(g)
                        expected={f'work/m{edited+1}.md','work/m3.md',f'work/m{edited+5}.md'} if read else set()
                        check(set(r['candidates'])&rows.keys()==expected,'lost or spread return candidate '+str([read,first,edited,delayed,r['candidates']]))
                        totals['read' if read else 'unread']+=1
    return totals

def unchanged_rewrite():
    p='work/source.md';w='work/carry.md'
    text='The Cobalt pressure control must remain at 320 units.\n'
    evidence={'inputs/guide.md':'Keep the guide current.'}
    with state() as t:
        g=t.g;g.publish(1,evidence,'Prepare the guide.')
        g.write(p,text);g.write(w,'Notice\n'+g.read(p))
        check(any(x['path']==p for x in g.inspect(w)['links']),'no relation before rewrite')
        t.restart();g=t.g;g.publish(2,evidence,'Carry the note into the next guide.')
        g.write(w,'Notice\n'+text)
        check(not any(a['stage']==2 and a['path']==p for a in g.inspect(w)['reads']),'reintroduced a read that never happened')
        g.write(p,text.replace('320','305'))
        r=coverage(g)
        check(w in r['union'],'unchanged cross-period rewrite silently dropped prior candidate')
        return 'no invented read, old question retained'

def identity():
    with tempfile.TemporaryDirectory() as d:
        left,right=Path(d).resolve()/'L',Path(d).resolve()/'R'
        seals=[]
        for top in [left,right]:
            g=G54(top)
            try:
                g.publish(1,{'inputs/manual.md':'Read carefully.\n'},'Neutral record.')
                g.write('work/w.md','Unchanged.\n')
                seals.append(g.end_stage())
            finally:g.close()
        exc=denied(lambda:G54.resume(left,seals[1]).close(),'foreign seal')
        g=G54.resume(left,seals[0])
        try:
            g.publish(2,{'inputs/manual.md':'A revised issue.\n'},'Follow up.')
            check(g.read('work/w.md',stage=1)=='Unchanged.\n','old draft content')
            g.end_stage()
        finally:g.close()
        stale=denied(lambda:G54.resume(left,seals[0]).close(),'obsolete seal')
        return {'foreign':exc,'old':stale}

CFG='inputs/window.csv'
METER='inputs/observed.csv'
PICK='work/measured.csv'
OP='work/action.csv'
REPORT='work/decision.md'
OTHER='work/adjacent.csv'
def plan(read,request):
    tag=read('inputs/window.csv',request,'unit')
    n=read('inputs/observed.csv',tag,'level')
    return f'id,value\ncurrent,{n}\n'
def decision(read,limit):
    val=int(read('work/measured.csv','current','value'))
    code='adopt' if val>=limit else 'wait'
    return f'id,status\nactive,{code}\n'
def order(read,project):
    return f"{project}: {read('work/action.csv','active','status')}.\n"
def order2(read,project):
    return f"Review {project}: {read('work/action.csv','active','status')}.\n"
def side(read,key):
    return 'id,value\nstable,'+read('inputs/observed.csv',key,'level')+'\n'
def fixed_jobs(limit=22,consumer=order):
    return {PICK:(plan,'test'),OP:(decision,limit),REPORT:(consumer,'Compass'),OTHER:(side,'C')}
def inputs(tag,a,b,c,reverse=False):
    lines=[f'A,{a},a',f'B,{b},b',f'C,{c},z']
    if reverse:lines=lines[::-1]
    return {CFG:f'id,unit\ntest,{tag}\n',METER:'id,level,note\n'+'\n'.join(lines)+'\n'}
def computation():
    cases=[('A',19,19,0,False),('B',19,19,0,False),('B',10,19,0,True),
           ('B',10,27,0,True),('B',10,27,9,True),('A',10,27,9,False)]
    scheduled=[set(fixed_jobs()),{PICK},set(),{PICK,OP,REPORT},{OTHER},{PICK,OP,REPORT}]
    confirmations=[]
    with state() as t:
        g=t.g
        for i,(tag,a,b,c,rev) in enumerate(cases,1):
            if i>1:t.restart();g=t.g
            g.publish(i,inputs(tag,a,b,c,rev),'Recheck experiment '+str(i))
            r=g.run(fixed_jobs())
            check(set(r['executed'])==scheduled[i-1],f'wrong scheduling {i}: {r["executed"]}')
            check((i!=2 or not r['changed']),'equal value must not propagate')
            n={'A':a,'B':b}[tag]
            correct='adopt' if n>=22 else 'wait'
            check(g.read(REPORT)==f'Compass: {correct}.\n','downstream decision '+str(i))
            check(g.read(OTHER)==f'id,value\nstable,{c}\n','adjacent drift')
            item=g.inspect(PICK)['receipt']
            src=[e for e in item['reads'] if e['path']==METER]
            check(len(src)==1 and src[0]['identifier']==tag and src[0]['value']==str(n) and src[0]['field']=='level','wrong changed source '+str(i))
            check(item['digest']==hashtext(g.read(PICK)) and item.get('operation_hash'),'wrong result')
            if i==2:
                check(item['stage']==2 and g.inspect(PICK,stage=1)['receipt']['stage']==1,'binding did not move')
            confirmations.append([i,tag,n,correct,len(r['executed'])])
        return confirmations

def overrides():
    out=[]
    with state() as t:
        g=t.g;data=inputs('A',21,14,3)
        for i in range(1,5):
            if i>1:t.restart();g=t.g
            g.publish(i,data,'Confirm rate and instructions.')
            if i==2:g.write(PICK,'id,value\ncurrent,45\n')
            result=g.run(fixed_jobs(limit=22 if i<3 else 20,consumer=order if i<4 else order2))
            expect=['Compass: wait.\n','Compass: wait.\n','Compass: adopt.\n','Review Compass: adopt.\n'][i-1]
            check(g.read(REPORT)==expect and g.read(PICK).endswith('21\n'),'stale edit or job '+str(i))
            out.append(result['executed'])
        return out
def malformed_inputs():
    out=[]
    for bad in ['id,level\nA,31\nA,24\n','id,level\nB,25\n','id,val\nA,17\n','id,level,level\nA,11,56\n']:
        with state() as t:
            g=t.g;g.publish(1,inputs('A',19,19,0),'Recalculate.')
            g.run(fixed_jobs())
            t.restart();g=t.g;g.publish(2,{**inputs('A',19,19,0),METER:bad},'Recalculate.')
            out.append(denied(lambda:g.run(fixed_jobs()),'invalid input at updated stage'))
    return out
def order_guard():
    with state() as t:
        g=t.g;g.publish(1,inputs('A',19,19,0),'Publish according to schedule.')
        g.run(fixed_jobs())
        t.restart();g=t.g;g.publish(2,inputs('A',55,19,0),'Confirm decision.')
        shuffled=dict(reversed(list(fixed_jobs().items())))
        try:g.run(shuffled)
        except (ValueError,RuntimeError):return 'rejected order change'
        check(g.read(REPORT)=='Compass: adopt.\n','late schedule silently kept old output')
        return 'correct reordering'
def interruption():
    def abort(read,arg):raise ValueError('deliberate interruption')
    with state() as t:
        g=t.g;g.publish(1,inputs('A',3,2,0),'Test abort.')
        bad={PICK:(plan,'test'),OP:(abort,'test')}
        denied(lambda:g.run(bad),'failed operation')
        denied(lambda:g.end_stage(),'commit failed computation')
        return 'rejected partial checkpoint'
def main():
    global G54
    check(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.version_info[:2]==(3,12),'python3.12 -I -S -B')
    sys.addaudithook(deny_external)
    sys.path.insert(0,str(BASE))
    from g54 import G54
    tests=(baselines,citation_positions,page_history,queries,ordinary_work,releases,candidate_route,unchanged_rewrite,identity,computation,overrides,malformed_inputs,order_guard,interruption)
    requested=[fn for fn in tests if len(sys.argv)==1 or fn.__name__ in sys.argv[1:]]
    check(requested,'select cases')
    results={}
    for fn in requested:
        try:results[fn.__name__]={'ok':True,'result':fn()}
        except Exception as e:
            results[fn.__name__]={'ok':False,'error':str(e),'kind':type(e).__name__,'details':traceback.format_exc(limit=5)}
    count=sum(x['ok'] for x in results.values())
    index={p.name:hashtext(p.read_text()) for p in sorted(BASE.glob('*.py'))}
    print(json.dumps(dict(tested=len(results),passed=count,files=index,test_digest=hashtext(Path(__file__).read_text()),
                    cases=results),ensure_ascii=False,sort_keys=True,indent=2))
    if count!=len(results):raise SystemExit(1)
if __name__=='__main__':main()
