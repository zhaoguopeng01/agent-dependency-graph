"""Independent tests added after first public milestone. Isolated black-box paths."""
import sys,json,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import checks as h
from checks import state,check,denied,hashtext,coverage,inputs,REPORT,PICK,OTHER,OP,fixed_jobs,HERE,BASE
sys.path.insert(0,str(BASE))
from g54 import G54
h.G54=G54

def special_pin():
    src='inputs/record.md';out='work/article.md';old='卷首\n仪表9号。\n校准周期。\n'
    scenarios={'normal':'卷首\n仪表7号。\n校准周期。\n','shift':'卷首\n新分隔\n仪表7号。\n校准周期。\n',
        'duplicate':'卷首\n仪表7号。\n仪表7号。\n','delete_line':'卷首\n校准周期。\n','withdraw':None}
    result={}
    for key,new in scenarios.items():
        with state() as trial:
            g=trial.g
            records={'inputs/preamble.md':'Unrelated.\n'}
            g.publish(1,{src:old,**records},'校对仪表名称。')
            g.write(out,'中文来源 record.md:2 用于本次核对。')
            trial.restart();g=trial.g
            g.publish(2,records if new is None else {src:new,**records},'换工单后按最新原文查验。')
            changed=coverage(g)
            event=next(r for r in changed['events'] if r['trigger']==src and r['target']==out)
            denied(lambda:g.recheck(dict(event,first=1)),'silently accepted tampered event')
            answer=g.recheck(event)
            check(answer['unresolved'] and not answer['can_authorize'],'found was auto-approved')
            check(answer['expanded']==(key!='normal'),'incorrect expansion '+key)
            prev=answer['previous'];cur=answer['current']
            check(prev['text']==(old if key!='normal' else old.splitlines(True)[1]),'bad history '+key)
            check(prev['head']==hashtext(old) and not prev['active'],'old becomes current')
            if new:
                check(cur['active'] and answer['source_live'],'lost live status')
                check(cur['text']==(new if key!='normal' else new.splitlines(True)[1]),'wrong range '+key)
                check(cur['head']==hashtext(new) and cur['position_sha']==hashtext(cur['text']),'mismatched text pin')
            else:check(cur is None and not answer['source_live'],'using withdrawn text as current')
            full=g.recheck(event,context=True)
            check(full['previous']['text']==old and (new is None or full['current']['text']==new),'full-text lookup')
            g.write(out,'修订中的工作稿，结论未定。')
            trial.restart();g=trial.g
            g.publish(3,{src:'新版本\n需要核对。\n',**records},'核对下一轮。')
            snapshot=g.recheck(event)
            check(not snapshot['source_live'] and not snapshot['target_live'],'obsolete event incorrectly active')
            check(snapshot['current'] is None if new is None else snapshot['current']['text']==new,'event uses latest text')
            check(out in coverage(g)['unresolved'],'dismissed unresolved')
            result[key]='passed'
    return result

def valid_query_after_bad_range():
    src='inputs/v.md';dst='work/note.md'
    with state() as trial:
        g=trial.g
        g.publish(1,{src:'a\nb\nc\n'},'查第二行。')
        for bounds in ({'lo':0},{'hi':4},{'lo':2,'hi':1},{'stage':2}):
            denied(lambda:g.read(src,**bounds),'bad range')
        check(g.read(src,lo=2,hi=2)=='b\n','bad range prevented legitimate lookup')
        g.write(dst,'topic,path,first,last,first\nsample,v.md,1,1,2\n')
        check(not g.inspect(dst)['refs'] and g.inspect(dst)['errors'],'duplicate range header')
        g.write(dst,'覆盖上次错误附件，等待复核。')
        trial.restart();g=trial.g;g.publish(2,{src:'a\nb\nc\n'},'检查更正。')
        check(dst in coverage(g)['unresolved'],'unresolved reference silently erased')
        return {'invalid_ranges':4,'duplicate_headers_kept_pending':True}

def changed_program():
    # Prefix of jobs is retained. The reader program itself changes.
    with state() as t:
        docs=inputs('A',15,27,9)
        g=t.g;g.publish(1,docs,'Stage 1');g.run(fixed_jobs())
        t.restart();g=t.g;g.publish(2,docs,'Stage 2')
        g.write(PICK,'id,value\ncurrent,101\n')
        check(not g.inspect(PICK)['receipt']['current_check'],'receipt active after override')
        change=g.run(fixed_jobs())
        check(PICK in change['executed'] and 'wait' in g.read(REPORT),'manual override lost')
        r=g.run(fixed_jobs(limit=10))
        check({REPORT,OP}<=set(r['executed']) and 'adopt' in g.read(REPORT),'parameter change skipped')
        check(all(g.inspect(p)['receipt']['current_check'] for p in fixed_jobs()),'current checks missing')
        return {'manual':change['executed'],'parameter':r['executed']}

def delayed_changes():
    with state() as t:
        g=t.g;g.publish(1,inputs('A',19,19,0),'Stage 1');g.run(fixed_jobs())
        t.restart();g=t.g;g.publish(2,inputs('A',44,19,0),'Stage 2, no operation available.')
        check(not g.inspect(PICK)['receipt']['current_check'],'unchecked impact received confirmation')
        check(PICK in coverage(g)['pending_calculations'],'changed parents were not pending')
        t.restart();g=t.g;g.publish(3,inputs('A',44,19,0),'Stage 3, restore after missed computation.')
        change=g.run(fixed_jobs())
        check({PICK,OP,REPORT}<=set(change['executed']) and 'adopt' in g.read(REPORT),'missed delayed update')
        return {'late_rebuilt':change['executed']}

def subsets():
    # The same stage executes its stable program in two pieces.
    with state() as t:
        g=t.g;g.publish(1,inputs('A',19,19,0),'Stage 1');g.run(fixed_jobs())
        t.restart();g=t.g;g.publish(2,inputs('A',44,19,0),'Stage 2')
        jobs=fixed_jobs();primary=jobs.pop(PICK)
        g.run({PICK:primary})
        check(not g.inspect(REPORT)['receipt']['current_check'],'wire claimed to be updated before processing')
        check(REPORT in coverage(g)['pending_calculations'],'not tracking indirect pending')
        change=g.run(jobs)
        check('adopt' in g.read(REPORT),'split work schedule failure')
        return {'late_rebuilt':change['executed']}

def cell(read,arg):
    value=read(arg,'plate','count')
    return f'Plate holds {value} entries.\n'
def sparse():
    alljobs={f'work/b{n}.md':(cell,f'inputs/b{n}.csv') for n in range(9)}
    original={f'inputs/b{n}.csv':f'id,count\nplate,{n+10}\n' for n in range(9)}
    ans=[]
    with state() as trial:
        for stage in range(1,5):
            if stage>1:trial.restart()
            g=trial.g
            if stage==2:original['inputs/b5.csv']='id,count\nplate,35\n'
            if stage==4:original['inputs/b2.csv']='id,count\nplate,26\n'
            g.publish(stage,original,'Nine independent records, stage '+str(stage))
            v=g.run(alljobs)
            expected={2:{'work/b5.md'},3:set(),4:{'work/b2.md'}}.get(stage,set(alljobs))
            check(set(v['executed'])==expected,'unexpected evaluation '+str(stage))
            if stage!=1:
                check(set(v['candidates'])==expected,'expected only exact reverse targets')
                check(v['visited_fields']==len(expected),'must not inspect unaffected fields')
            for target,(_,path) in alljobs.items():
                check(g.read(target)=='Plate holds '+original[path].split(',')[-1].strip()+' entries.\n','wrong selective result')
            ans.append({'executed':len(v['executed']),'visited':v['visited_fields'],'selected':len(v['candidates'])})
    return ans
def main():
    check(sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,'isolated invocation')
    sys.addaudithook(h.deny_external)
    cases=(special_pin,valid_query_after_bad_range,changed_program,delayed_changes,subsets,sparse)
    selected=[fn for fn in cases if len(sys.argv)==1 or fn.__name__ in sys.argv[1:]]
    check(selected,'no active test')
    results={}
    for fn in selected:
        try:results[fn.__name__]=dict(ok=True,result=fn())
        except Exception as e:
            results[fn.__name__]=dict(ok=False,detail=traceback.format_exc(limit=5),kind=type(e).__name__)
    count=sum(v['ok'] for v in results.values())
    print(json.dumps(dict(test_digest=hashtext(Path(__file__).read_text()),source_digest=hashtext((BASE/'g54.py').read_text()),
          passed=count,tested=len(results),cases=results),ensure_ascii=False,sort_keys=True,indent=2))
    if count!=len(results):raise SystemExit(1)
if __name__=='__main__':main()
