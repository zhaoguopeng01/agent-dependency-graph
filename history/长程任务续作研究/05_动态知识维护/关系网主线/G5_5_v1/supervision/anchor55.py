"""Review origin versions and role boundaries are held independent of windowing."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic_probe55 import *

def origin_before_cursor():
    with series() as t:
        g=t.g;start(g,rules=[rule('lift','allow',p=S)])
        g.write(W,TXT,uses=[use(A)]);g.write(V,'标题\n支持\n',uses=[use(W)])
        g=t.next();g.publish(2,{B:DOCS[B]},'撤回。')
        g=t.next();g.publish(3,{B:DOCS[B]},'继续。')
        q=g.prepare_review(S,since=2);p=q['packets'][0]
        ins={}
        for x in p['items']:
            for ref in x.get('declared',[]):
                b=p['evidence'][ref['evidence']]
                insist(b['path']==ref['path'] and b['stage']==ref['stage']==1,'old binding fetched from wrong stage')
                ins[ref['path']]=b['text']
                r=g.review_excerpt(q,ref['evidence'],lo=2,hi=2)
                insist(r['text']==b['text'].splitlines(True)[1],'cross-window excerpt differs')
        insist(ins=={A:DOCS[A],W:TXT},'original inputs or draft omitted despite retained declaration')
        return {'aliases':len(ins),'since':2}
def same_stage_rewrite():
    with series() as t:
        g=t.g;start(g)
        a='表\n午餐订餐 12 份。\n';b=a.replace('12','15')
        g.write(W,a);g.read(W)
        g.write(V,'附录\n安排 12 人。\n',uses=[use(W)])
        g.write(W,b)
        q=g.prepare_review(S,since=1);p=q['packets'][0]
        ref=next(x['declared'][0] for x in p['items'] if x.get('declared'))
        e=p['evidence']
        insist(e[ref['evidence']]['text']==a and e[ref['current_draft']]['text']==b,'same-stage draft drifted')
        insist(g.review_excerpt(q,ref['evidence'])['text']==a,'stale excerpt not bound to exact body')
        return [12,15]
def replay_equal():
    with series() as t:
        g=t.g;start(g);g.write(W,TXT,uses=[use(A)])
        g=t.next();g.publish(2,{B:DOCS[B]},'撤回。')
        g=t.next();g.publish(3,DOCS,'原文重新发布。')
        q=g.prepare_review(S,since=1);p=q['packets'][0]
        row=next(i for i in p['items'] if i.get('declared'))
        origin=row['declared'][0]
        insist(p['evidence'][origin['evidence']]['stage']==1,'historical anchor collapsed')
        insist(not origin.get('active',False),'historical adoption promoted to active after withdrawal and republication')
        return 'equal contents; distinct releases'
def inactive_delta():
    with series() as t:
        g=t.g;start(g)
        g.write(W,TXT,uses=[use(A)])
        g=t.next();g.publish(2,{B:DOCS[B]},'撤回。',access={A:[]})
        q=g.prepare_review(S,since=1)
        insist(q['gaps'] and not q['complete'],'revoked anchor does not create gap')
        insist('北线' not in dumped(q) and A not in dumped(q),'revoked original or path returned')
        return 'hidden with gap'

CASES_ANCHOR=[origin_before_cursor,same_stage_rewrite,replay_equal,inactive_delta]
if __name__=='__main__':setup();stamp(CASES_ANCHOR)
