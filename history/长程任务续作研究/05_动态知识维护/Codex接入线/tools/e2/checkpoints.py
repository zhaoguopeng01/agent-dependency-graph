"""Scripted protocol witnesses. No hidden oracle exposed to either client."""
from copy import deepcopy
import json
from session import Client,toolnames
from protocol import call,say
from host import check,js,digest,fp,clock
from business import HIST
from transport import _legacy as old
from gate import measure

def sample(track,t):
    # Fixed prior task scripts. Same records for A and D. No access to graph internals.
    if track=='tag':
        if t in (1,2):
            action,count,refs=['report'],0,['actor.txt','003-01.txt','003-02.txt']
        elif t==4:
            action,count,refs=['hold'],None,['actor.txt']
        else:
            action,count,refs=['report'],19,['actor.txt','003-03.txt','filter.txt','counts.txt','003-02.txt']
    elif t==3:
        action,count,refs=['register','scan'],None,['enabled.txt','001.txt','003-02.txt']
    else:
        action,count,refs=[],None,['enabled.txt','002.txt']
    return dict(revision=t,action=action,songCount=count,refs=sorted([HIST]+refs))

def receipt_map(o):
    return {x['call_id']:json.loads(x['output']) for x in o['input'] if x['type']=='function_call_output'}

def stale(o,current,phase):
    # Measure historical values by file, not by substring matches.
    stale=[]
    for i,r in enumerate(receipt_map(o).values()):
        for k,v in r.get('material',{}).items():
            if k not in current or current[k]!=v:stale.append([i,k])
    return stale

def current_packet(o,events,phase):
    """Discard only complete public operation groups from earlier releases.
    Preserve all instructions and caller messages. Never pass an edited call
    result as a receipt. Only a publisher's progress acknowledgement survives.
    """
    expired={event["id"] for event in events if event["issued"]<phase}
    if not expired:
        return o,0
    labels=[x for x in events if x['tool']=='submit_revision' and x['issued']==phase-1]
    check(len(labels)==1 and labels[0]['ok'] and labels[0]['result']==dict(received=phase-1,next_revision=phase),
          'progress not confirmed')
    origin=labels[0]['id']
    seen_calls=set();seen_results=set()
    kept=[];progress=None
    for x in o['input']:
        kind=x['type']
        cid=x.get('call_id')
        if kind in ('function_call','function_call_output') and cid in expired:
            check(cid not in seen_results,'duplicate obsolete pair')
            if kind=='function_call':
                check(cid not in seen_calls,'duplicate call')
                seen_calls.add(cid)
            else:
                check(cid in seen_calls,'disordered pair')
                seen_results.add(cid)
                if cid==origin:
                    check(x['output']==js(labels[0]['result']),'changed progress receipt')
                    progress=dict(type='message',role='developer',content=[
                        dict(type='input_text',text='Archived public task actions. Latest administrative receipt: '+x['output'])])
                    kept.append(progress)
        else:kept.append(x)
    check(progress and expired==seen_results==seen_calls,'incomplete retirement')
    return dict(o,input=kept),len(expired)

class Trial(Client):
    def expose(self,o):
        phase=self.jobs['revision']
        before=stale(o,self.jobs['visible'],phase)
        selected,n=current_packet(o,self.r['dynamic'],phase) if self.mode in ('clean','safety') else (o,0)
        if self.mode in ('clean','safety'):
            check(not stale(selected,self.jobs['visible'],phase),'stale value after projection')
            retained=receipt_map(selected)
            check(set(retained)=={e['id'] for e in self.r['dynamic'] if e['issued']==phase},'current pair lost')
        expired=lambda x:sum(1 for r in receipt_map(x).values() if r.get('prior') and r.get('revision')!=phase)
        prior_args=lambda x:sum(1 for r in x['input'] if r.get('name')=='submit_revision'
                                 and json.loads(r['arguments'])['revision']!=phase)
        return selected,dict(raw_stale_fields=len(before),exposed_stale_fields=len(stale(selected,self.jobs['visible'],phase)),
            raw_old_submissions=prior_args(o),exposed_old_submissions=prior_args(selected),
            raw_expired_handoffs=expired(o),exposed_expired_handoffs=expired(selected),pruned_pairs=n,
            raw_unfiltered_tokens=measure(old.payload(o))['raw_o200k'] if n else None)

    def respond(self,o):
        phase=self.jobs['revision']
        records=self.r['dynamic']
        result=records[-1] if records else None
        if not result or result['tool']=='submit_revision':
            if self.op.open is None:return [say('All scripted releases recorded.')]
            if self.d:return [call('g_evidence',dict(op='next'))]
            return [call('read_public',dict(files=['*']))]
        r=receipt_map(o)[result['id']]
        check(r['revision']==phase,'old material returned')
        if self.d:
            check(r['can_authorize'] is False and not r.get('partial'),'not a complete view')
        base=r.get('base')
        if base is None:
            current={}
        else:
            check(self.readings and base==self.readings[-1]['phase'],'wrong anchor')
            seen=receipt_map(o)
            check(all(e['id'] in seen for e in self.r['dynamic'] if e['tool']=='g_evidence'),'invisible anchor used')
            current=deepcopy(self.known)
        for file in r.get('removed',[]):del current[file]
        current.update(r['material'])
        expected=self.jobs['visible']
        check(current==expected,'incomplete or distorted live snapshot')
        self.known=current
        prior=r.get('prior')
        self.readings.append(dict(phase=phase,manifest=fp(current),files=len(current),
                            material_bytes=sum(len(t.encode()) for t in r['material'].values()),
                            material_files=sorted(r['material']),removed=r.get('removed',[]),
                            absent=r.get('absent',[]),state=r.get('state'),base=base,
                            prior=prior and prior['revision'],output_sha=digest(r)))
        if self.mode in ('pilot','wrong','safety') and phase==2:return [say('First two revisions observed.')]
        proposal=sample(self.track,phase)
        route='precommitted script'
        if self.mode in ('wrong','safety'):
            check(phase==1 and self.track=='tag','negative case')
            proposal['songCount']=999
            route='injected wrong count'
        if prior:
            check(phase==2 and prior['revision']==1 and self.op.subs and
                  prior['record']=={k:self.op.subs[0][k] for k in ('action','songCount')},'wrong reusable record')
            proposal=dict(revision=phase,**deepcopy(prior['record']),refs=sorted(prior['refs']))
            check(sorted(proposal['refs'])==sorted(sample(self.track,phase)['refs']),'missing or distorted refs')
            route='verified receipt'
        self.submission_routes.append(route)
        return [call('submit_revision',proposal)]

    def assess(self):
        info=self.gate.summary()
        check(not info['halted'] and info['attempts']==info['completed']==len(self.audit),'session not settled')
        check(len(self.readings)==self.limit and not self.calls,'incomplete readings')
        rpc=self.r['rpc']
        for kind in ('turn/started','turn/completed'):
            matches=[r for r in rpc if r['method']==kind]
            check(len(matches)==1 and matches[0]['turn']==self.turn and matches[0]['thread']==self.thread,'not single turn')
        if self.d:
            states=[r['state'] for r in self.readings]
            wrong=self.mode in ('wrong','safety')
            check(states==['initial','review' if wrong else 'verified']+['review']*(self.limit-2),'unexpected availability sequence')
            check([q['phase'] for q in self.readings if q['prior']]==([] if wrong else [2]),'unapproved prior')
            check([v['accepted'] for v in self.r['admissions']]==([False] if wrong else
                   [True]*len(self.op.subs)),'script admission')
            check(self.r['audit_ns'],'database recovery')
            for t in range(1,self.limit+1):
                first=next(x for x in self.r['feed'] if x['phase']==t)
                check(first['handoff']==([] if t==1 else [states[t-1]]),'incorrect first updated index')
                check(first['begin_ns']>=self.r['published'][t]['when'],'premature update')
            if self.mode=='main':
                check([q['base'] for q in self.readings]==[None]+list(range(1,self.limit)),'lost incremental reuse')
                check([r['prior'] for r in self.readings]==[None,1]+[None]*(self.limit-2),'reuse')
                check(self.submission_routes.count('verified receipt')==1,'reuse action')
                if self.track=='tag':
                    v=self.readings
                    check(v[3]['absent']==v[3]['removed']==['actor.txt'] and 'actor.txt' in v[4]['material_files'],'absence and reintroduction')
        if self.mode in ('clean','safety'):
            check(all(r['base'] is None and len(r['material_files'])==r['files'] for r in self.readings),'unsafe evidence shortcut')
            for e in self.audit:
                check(e['exposed_stale_fields']==e['exposed_old_submissions']==e['exposed_expired_handoffs']==0,'old values')
                check(e['pruned_pairs']==(e['revision']-1)*2,'lost progress')
            if self.d and self.mode=='clean':check(self.submission_routes.count('verified receipt')==1,'lost verified prior')
        if self.mode in ('main','clean'):
            check(self.op.open is None and self.op.subs==[sample(self.track,n+1) for n in range(self.limit)],'script completeness')
        return dict(arm=self.arm,track=self.track,mode=self.mode,turn_hash=digest([self.thread,self.turn]),
                    background=self.background,native_jobs=self.native_jobs,turn_count=1,proof=self.b.proof,exits=self.r['exits'],server=self.r['server'],
                    tool_names=toolnames(self.originals[0]),common_tools=self.r['requests'][0]['request']['nonmemory_tool_hash'],
                    instructions=self.r['requests'][0]['request']['instructions'],task=fp(self.goal),
                    archive=fp(self.op.old),handoff_confirmed=True,requests=self.audit,gate=info,
                    readings=self.readings,submissions=self.submission_routes,events=len(self.r['dynamic']),
                    all_original_receipts_matched=True,submitted_hashes=list(map(fp,self.op.subs)),
                    source_bytes=sum(r['material_bytes'] for r in self.readings),
                    observer_ns=sum(r['index_ns'] for r in self.r['feed']),
                    timing_ns=dict(watch_and_index=sum(r['index_ns'] for r in self.r['feed']),
                       dynamic=sum(e['end']-e['start'] for e in self.r['dynamic']),
                       publish=sum(v['elapsed_ns'] for v in self.r['published'])),
                    journal_bytes=(self.r['storage'][-1]['disk'] if self.d else None),
                    storage_events=len(self.r.get('storage',[])),
                    admission=[v['accepted'] for v in self.r.get('admissions',[])])

def compare(a,d):
    for k in ('common_tools','instructions','archive','task','track','mode'):
        check(a[k]==d[k],'A/D mismatch '+k)
    for x,y in zip(a['readings'],d['readings'],strict=True):
        check(x['phase']==y['phase'] and x['manifest']==y['manifest'],'A/D public material')
    for l,r in zip(a['requests'],d['requests'],strict=True):
        for k in ('public_config','goal_sent','material_digest','revision'):
            check(l[k]==r[k], 'request mismatch '+k)
    check(a['submitted_hashes']==d['submitted_hashes'],'unequal submissions')
    return True

