"""Post-run negative controls. Use real, already completed requests in disposable ledgers."""
from copy import deepcopy
import json
from host import check,digest,js
from gate import Gate,Blocked,measure
from transport import _legacy as old

def diagnose(trial):
    check(trial.mode=='safety' and trial.b.proof['cleaned'],'check after client shutdown')
    reqs=[(old.payload(o),m) for o,m in trial.requests]
    (first,m),(second,m2)=reqs[:2]
    check(m==m2 and all(m==v for _,v in reqs),'route binding')
    observed=[v for v in second['input'] if v['type']=='function_call']
    check(len(observed)==1,'real first call')
    response=[{k:observed[0][k] for k in ('type','name','arguments','call_id')}]
    tests=[]
    def stop(g,func,reason):
        for op,want in [(func,reason),(lambda:g.begin(second,m),'halted')]:
            try:op()
            except Blocked as e:check(str(e)==want,'wrong refusal')
            else:raise RuntimeError('unexpected acceptance')
        check(g.summary()['halted'] and g.summary()['fault']==reason,'lost refusal')
        tests.append(reason)
    g=Gate(trial.arm,max_requests=1)
    g.begin(first,m);g.finish(first,response)
    stop(g,lambda:g.begin(second,m),'attempt_limit')
    g=Gate(trial.arm)
    g.begin(first,m);g.finish(first,response)
    changed=deepcopy(second);changed['tools'][0]['description']='different'
    stop(g,lambda:g.begin(changed,m),'profile_changed')
    g=Gate(trial.arm)
    g.begin(first,m)
    stop(g,lambda:g.finish(second,response),'request_changed')
    g=Gate(trial.arm)
    stop(g,lambda:g.begin(dict(first,input=first['input']+[dict(type='message',role='user',
           content=[dict(type='input_text',text=' abc'*270000)])]),m),'context_length')
    g=Gate(trial.arm)
    g.begin(first,m)
    stop(g,lambda:g.finish(first,[dict(response[0],name='exec_command')]),'action_not_permitted')
    # Only the offline guard sees the added synthetic text, never a client or G.
    extended=deepcopy(second)
    marker=dict(type='input_text',text='SYNTHETIC_ONLY ')
    extended['input'].append(dict(type='message',role='user',content=[marker]))
    marker['text']+='x'*(190174-len(js(extended).encode()))
    g=Gate(trial.arm)
    large=g.begin(extended,m)
    check(large['bytes']==190174 and large['wire_sha']==digest(extended),'size witness')
    g.finish(extended,[dict(type='message',role='assistant',content=[dict(type='output_text',text='offline guard only')])])
    check(not g.summary()['halted'],'large receipt')
    # A scoring error remains in the actual Codex audit trail. It must be absent
    # from the projected arguments and the newly returned current evidence.
    final=trial.requests[-1][0]
    oldcalls=[json.loads(x['arguments']) for x in trial.originals[-1]['input']
              if x.get('name')=='submit_revision']
    check(len(oldcalls)==1 and oldcalls[0]['songCount']==999,'missing wrong record')
    check(all(x.get('name')!='submit_revision' for x in final['input']),'stale submission')
    outputs=[json.loads(x['output']) for x in final['input'] if x['type']=='function_call_output']
    check(len(outputs)==1 and 'prior' not in outputs[0] and outputs[0]['material']==trial.known,
          'incorrect carry after cleanup')
    return dict(faults_latched=tests, real_request_digest=digest(first),real_tools=digest(first['tools']),
                wrong_archived=True,wrong_visible_in_selected_pairs=False,
                padded_offline_only=large, client_or_provider_replay=False)

