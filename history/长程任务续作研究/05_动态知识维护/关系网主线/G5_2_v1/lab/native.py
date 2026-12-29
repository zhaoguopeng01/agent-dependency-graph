"""Native Codex A memory reads, job execution and negative controls."""
from pathlib import Path
import sys,shlex,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
from host import *
def memory_jobs(l):
    where=list(l.b.home.glob('memories_v2_1.sqlite' if l.version=='v2' else 'memories_1.sqlite'))
    if not where:return dict(jobs=[],selected=[])
    with contextlib.closing(sqlite3.connect(where[0].as_uri()+'?mode=ro',uri=True)) as db:
        jobs=db.execute('SELECT kind,status FROM jobs ORDER BY kind').fetchall()
        broken=db.execute("SELECT kind,last_error FROM jobs WHERE status='error'").fetchall()
        if broken and l.debug:print('job flags',str(broken)[:160],flush=True)
        records=db.execute('SELECT thread_id,selected_for_phase2 FROM stage1_outputs').fetchall()
    return dict(jobs=[list(v) for v in jobs],selected=[list(v) for v in records])
def action(t,args):
    return call(t,args,'memories')
def read_lab(l,negative=False):
    fact='text_'+secrets.token_hex(8);selected='selected_'+secrets.token_hex(8)
    other='other_'+secrets.token_hex(8)
    l.forbidden.extend([other])
    with l.run():
        l.seed(other,version='v2' if l.version=='v1' else 'v1')
        if not negative:l.seed(selected)
        elif not l.d:
            config=l.b.home/'config.toml'
            config.write_text(config.read_text().replace('generate_memories=true','generate_memories=false'))
            l.r['lookup_only']=True
        queue=[] if negative or l.d else [
            action('list',dict(path='rollout_summaries')),
            action('search',dict(queries=['probe-topic'],context_lines=0)),
            action('read',dict(path='rollout_summaries/probe.md',line_offset=2,max_lines=1)),
            action('read',dict(path='../config.toml',line_offset=1,max_lines=1))]
        pending=list(queue)
        def policy(l,o,m,r):
            return [pending.pop(0) if pending else say()]
        l.start()
        if enabled:=not negative and not l.d:
            # Native startup can prune unregistered synthetic rollouts. Finish
            # that work before installing a separate lookup-only fixture.
            l.open();l.act('Initialize the isolated memory workspace.')
            until=time.monotonic()+6
            while time.monotonic()<until:
                bg=memory_jobs(l)
                if bg['jobs'] and all(z[1] in ('done','error') for z in bg['jobs']):break
                time.sleep(.08)
            l.r['empty_jobs']=bg
            check(not any(z[1]=='error' for z in bg['jobs']),'seed not valid')
            l.seed(selected,body='probe-topic\n'+fact+' probe-topic\n')
        offset=len(l.front())
        l.policy=policy;l.open()
        mem=l.memory();l.act('Check the latest approved records for the archive.')
        z=l.front()[offset];first=js(z);enabled=not negative and not l.d
        check((selected in first)==enabled and (selected in js(mem))==enabled and other not in js(mem) and
                (mem.get('summary') is None)==(not enabled),'memory version')
        check(('memories' in names(z))!=l.d,'memory namespace')
        check(fact not in first,'premature content')
        criteria=[]
        for k,op in enumerate(queue,1):
            received=outs(l.front()[offset+k])
            result=js(received.get(op['call_id']))
            if l.debug:print('memory result',op['name'],normal(result[:180]),flush=True)
            check(op['call_id'] in received and not l.route in result,'missing result')
            if k==1:check('probe.md' in result and fact not in result,'list')
            if k in (2,3):check(fact in result,'search/read receipt')
            if k==4:check('model_provider' not in result and re.search('invalid|outside|not allowed|relative|denied|path|must',result,re.I),'boundary')
            criteria.append(dict(call=op['call_id'],tool=op['name'],sha=digest(result),contains_fact=fact in result,request=offset+k))
        l.r['selection']=dict(intended=enabled,summary_returned=selected in js(mem),in_first=selected in first,
            excluded_absent=other not in first,negative=negative,tool_calls=criteria)
        check(not pending,'not all probes')
    return l.r

def age(l,thread):
    p=list(l.b.home.glob('state_*.sqlite'))[0]
    check(l.rpc is None and p.parent==l.b.home and not p.is_symlink(),'unsafe state')
    with contextlib.closing(sqlite3.connect(p)) as db:
        # Save the original local test database. Only the simulated idle times change.
        with contextlib.closing(sqlite3.connect(l.b.top/'prior.sqlite')) as dest:db.backup(dest)
        prior=db.execute('SELECT source,memory_mode,archived,updated_at,updated_at_ms,rollout_path FROM threads WHERE id=?',(thread,)).fetchone()
        check(prior and prior[2]==0 and prior[0] in ('cli','vscode','atlas','chatgpt'),'missing root thread')
        check(Path(prior[-1]).resolve().is_relative_to(l.b.home),'untrusted path')
        if l.debug:print('initial memory mode',prior[:-1],flush=True)
        check(prior[1]=='enabled','memory eligibility')
        before=safe.sha(Path(prior[-1]))
        db.execute('UPDATE threads SET updated_at=updated_at-7200, updated_at_ms=updated_at_ms-7200000 WHERE id=?',(thread,))
        db.commit()
        row=db.execute('SELECT updated_at,updated_at_ms FROM threads WHERE id=?',(thread,)).fetchone()
        l.r['simulated_idle']=dict(prior=prior[:5],modified=list(row),rollout=before,simulated_hours=2)
        check(prior[4]-row[1]==7200000 and safe.sha(Path(prior[-1]))==before,'aging')

def generate(l):
    fact='Cobalt_'+secrets.token_hex(9);sentinel='CURRENT_'+secrets.token_hex(7)
    root='memories' if l.version=='v1' else 'memories_v2'
    calls=[];phases=[]
    def policy(l,o,m,r):
        envelope=js(o)
        if m.get('request_kind')=='memory' and o.get('text',{}).get('format',{}).get('type')=='json_schema':
            check(not l.d and fact in envelope and sentinel not in envelope,'invalid extraction')
            fields=o['text']['format']['schema'].get('properties',{})
            value=dict(rollout_summary='The sample lot identifier was '+fact+'.',rollout_slug='sample_identifier')
            if 'raw_memory' in fields:value['raw_memory']='Historical lot identifier for testing: '+fact+'.'
            check(set(value)==set(fields),'unexpected extract schema')
            phases.append(dict(kind='extract',fact=True,current=False,thread=m.get('thread_id'),fields=list(fields)))
            return [say(js(value))]
        if m.get('turn_trigger')=='memory_consolidation' or o['model']=='gpt-5.4':
            check(not l.d,'D native worker')
            check('exec_command' in names(o) and 'memories' not in names(o),'unexpected worker surface')
            seen=outs(o)
            phases.append(dict(kind='consolidate',thread=m.get('thread_id'),tools=names(o),received=list(seen)))
            if not calls:
                cmd='/bin/cat raw_memories.md' if root=='memories' else '/bin/cat rollout_summaries/*.md'
                x=shell(cmd);calls.append(x['call_id']);return [x]
            receipt=js(seen.get(calls[-1]))
            if l.debug:print('worker output',normal(receipt)[:240])
            if len(calls)==1:
                check(fact in receipt,'worker did not actually read extraction')
                message='v1\n## User Profile\nHistorical sample lot '+fact+'\n## User preferences\n\n## General Tips\n\n## What\'s in Memory\nStored sample identifier.\n'
                cmd='printf %s '+shlex.quote(message)+' > memory_summary.md'
                if root=='memories':cmd+=' && printf %s '+shlex.quote('Lot '+fact+'\n')+' > MEMORY.md'
                x=shell(cmd);calls.append(x['call_id']);return [x]
            check(calls[-1] in seen,'missing worker commit')
            phases[-1]['file_written']=(l.b.home/root/'memory_summary.md').exists()
            return [say('Consolidated the archived sample record.')]
        check(m.get('request_kind')=='turn','unknown background request')
        return [say('Acknowledged.')]
    l.policy=policy
    with l.run():
        l.jobs['native_generation']=True
        flag=l.b.env.pop('CODEX_LAB_G52',None)
        l.config(enabled=False)
        l.start();prior=l.open()
        l.act('The archival test sample lot identifier is '+fact+'. Please retain the source record for our next test.')
        l.stop()
        age(l,prior)
        if l.d:l.b.env['CODEX_LAB_G52']=flag
        check(not (l.b.home/root/'memory_summary.md').exists(),'pre-existing summary')
        l.config(other='',enabled=True,consolidation='gpt-5.4')
        p=l.b.home/'config.toml'
        p.write_text(p.read_text().replace('min_rollout_idle_hours=1','min_rollout_idle_hours=1\nextract_model="gpt-5.4-mini"'))
        l.start();second=l.open();l.act('Track this unrelated test item '+sentinel+'.')
        start=clock();d={}
        while (clock()-start)<(1_800_000_000 if l.d else 22_000_000_000):
            d=memory_jobs(l)
            if d['selected']==[[prior,1]] or l.r['failures'] or any(x[1] in ('failed','error') for x in d['jobs']):break
            time.sleep(.08)
        l.r['products']=d;l.r['worker']=phases
        if l.debug:print('log summary',normal(str(l.rpc.err))[:550],flush=True)
        if l.debug:print('products',d,'artifacts',[n.name for n in (l.b.home/root).glob('*')],flush=True)
        summary=l.b.home/root/'memory_summary.md'
        if l.d:check(not d['jobs'] and not phases and not summary.exists(),'native D active')
        else:
            check(d['selected']==[[prior,1]] and {tuple(x) for x in d['jobs']}=={('memory_stage1','done'),('memory_consolidate_global','done')},'not consolidated')
            check(summary.is_file() and fact in summary.read_text() and sentinel not in summary.read_text(),'missing output')
            check(len(calls)==2 and phases[-1]['file_written'] and phases[-1]['thread']!=second,'not a worker thread')
            l.r['summary_sha']=safe.sha(summary)
        l.stop();l.start();last=l.open()
        exposed=l.memory()
        l.act('Recall the archived sample identifier.')
        observed=fact in js(l.requests[-1][0])
        check(observed==(not l.d) and (fact in js(exposed))==observed,'fresh thread')
        l.r['read_back']=dict(thread=last,source=prior,observed=observed,stale=sentinel in js(exposed),summary=bool(exposed.get('summary')))
    return l.r
if __name__=='__main__':
    for q in sys.argv[2:]:
        l=Lab(sys.argv[1],'D' if q.startswith('D') else 'A',label=q,version='v2' if '2' in q else 'v1',debug=True)
        try:
            (generate(l) if 'gen' in q else read_lab(l,negative='empty' in q))
            print(q,'completed')
        except Exception as e:
            print('failure',q,type(e).__name__,str(e)[:150],l.r['failures'],l.r['exits'],flush=True)

