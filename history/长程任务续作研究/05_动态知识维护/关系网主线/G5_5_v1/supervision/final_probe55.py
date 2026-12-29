"""G5.5 final black-box probes added after isolated composing and two-axis review."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic_probe55 import *

X='inputs/a.csv';Y='inputs/hold.csv';Z='inputs/z.csv'
METRICS={X:'id,score\nprimary,72\n',Y:'id,source,score\nprimary,hidden,79\n',Z:'id,score,owner\nprimary,61,pub'}
def evaluate(get,arg):
    return 'Ready' if int(get(arg['path'],'primary','score'))>=70 else 'Stop'
def op(g,path):
    return g.run({W:(evaluate,{'path':path,'internal_arg':'HOST_ONLY_PARAMETER'})})
def old_calculation():
    with series() as t:
        g=t.g;g.publish(1,METRICS,'确认。')
        op(g,X);op(g,Y)
        insist(g.inspect(W)['receipt']['reads'][0]['path']==Y,'test requires same-value revision')
        g=t.next();g.publish(2,METRICS,'换源。')
        op(g,Z)
        g=t.next();g.publish(3,METRICS,'收回第二来源。',access={Y:[]})
        issues=[]
        for source,fn in [('inspect',lambda:g.inspect(W,stage=1,purpose=P)),
                          ('read',lambda:g.visible_read(W,P,stage=1)),
                          ('changes',lambda:g.materials(P)['work_changes']),
                          ('review',lambda:g.prepare_review(P))]:
            try:r=fn()
            except (ValueError,PermissionError,KeyError):continue
            if any(v in dumped(r) for v in (Y,'primary,hidden,79','"value": "79"','Ready')):issues.append(source)
        insist(not issues,'revoked historical calculation appears via '+str(issues))
        insist(g.visible_read(W,P)=='Stop','unrelated current result hidden')
        return {'revoked_prior':True,'distinct_present':'Stop'}
def authored_isolated():
    with series() as t:
        g=t.g;start(g,{A:'内部\n受限材料。',B:'公开数据\n甲组通过。'},access={A:[S],B:[P],W:[P]})
        g.visible_read(A,S)
        received=[]
        def writer(packet):
            received.append(deepcopy(packet))
            return {'text':'外部简报\n甲组通过。','uses':[use(B,purpose=P)]}
        result=g.compose(W,P,writer,sources=[B])
        insist(len(received)==1 and set(received[0]['files'])=={B} and '受限' not in dumped(received),'wrong writer materials')
        insist(g.materials(P)['drafts'].get(W)==result['text'],'isolated writer inherited unrelated private observation')
        insist(g.visible_read(W,P)==result['text'],'approved audience cannot use isolated draft')
        info=g.inspect(W,purpose=P)
        insist(all(o['path']==B for o in info['reads']),'ambient read improperly assigned to independent author')
        denied(lambda:g.visible_read(W,S),'wrong purpose for draft')
        return {'writer_files':[B],'public_usable':True}
def advice_switch():
    with series() as t:
        g=t.g;g.publish(1,METRICS,'复核。');op(g,X)
        old=g.prepare_review(S)
        rx=g.record_review(old,{})
        insist(g.current_advice(S)==rx and g.current_advice(P) is None,'advice cross-purpose')
        rx['items'].clear()
        insist(g.current_advice(S)['items'],'returned advice alias')
        insist(not op(g,X)['executed'] and g.current_advice(S),'ordinary identical reuse lost')
        swap=op(g,Y)
        insist(swap['executed']==[W] and not swap['changed'],'same-value switch not exercised')
        q=g.prepare_review(S)
        insist(old['ticket']!=q['ticket'] and g.current_advice(S) is None,'advice retained after same-value switch')
        r=items(q)[0]
        insist(r['current_computation'] and [x['path'] for x in r['checked_inputs']]==[Y],'semantic missing actual inputs')
        insist('HOST_ONLY_PARAMETER' not in dumped(q),'host metadata exposed')
        denied(lambda:g.record_review(old,{}),'stale same-text advice')
        g=t.next();g.publish(2,METRICS,'复核。')
        before=g.prepare_review(S);i=items(before)[0]
        insist(not i.get('current_computation') and not i.get('checked_inputs'),'pending computation used as checked')
        g.record_review(before,{})
        insist(not op(g,Y)['executed'],'same job needlessly re-executed')
        insist(g.current_advice(S) is None and items(g.prepare_review(S))[0]['current_computation'],'receipt check did not retire stale advice')
        return dict(stable_reuse=True,rebound=Y,same_stage_retired=True,next_stage_pending=True)
CASES_FINAL=[old_calculation,authored_isolated,advice_switch]
if __name__=='__main__':setup();stamp(CASES_FINAL)
