"""Additional cross-boundary checks, independent of product tests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe55 import *
def revision_chain():
    with series() as t:
        g=t.g;start(g,rules=[rule('p1','allow')])
        seq=[status(g,'allow')]
        g=t.next();g.publish(2,DOCS,'修订。',rules=[rule('p2','allow',supersedes='p1')])
        seq.append(status(g,'allow'))
        g=t.next();g.publish(3,DOCS,'暂停。',rules=[rule('p3','deny',supersedes='p2')])
        seq.append(status(g,'deny'))
        return seq

def same_scope_expiry():
    with series() as t:
        g=t.g;start(g,rules=[rule('p1','deny')])
        seq=[status(g,'deny')]
        g=t.next();g.publish(2,DOCS,'临时放行。',rules=[rule('p2','allow',end=2,supersedes='p1')])
        seq.append(status(g,'allow'))
        g=t.next();g.publish(3,DOCS,'限定解除结束。')
        seq.append(status(g,'deny'))
        return seq

def aside():
    with series() as t:
        g=t.g;start(g);g.read(A);g.write(W,TXT,uses=[use(A)])
        before=g.inspect(W)
        rejected=[]
        for bad in (use(W),use(A,stage=0),{**use(A),'approved':True},
                    {**use(A),'origins':[dict(path=A,stage=1,first=2,last=2,confirmed=True)]}):
            rejected.append(denied(lambda:g.add_support(W,bad),str(bad)))
        insist(before==g.inspect(W),'failed support changed declaration')
        g=t.next();g.publish(2,DOCS,'本期。')
        rejected.append(denied(lambda:g.add_support(W,use(A,stage=1)),'prior as current'))
        g.write(V,TXT,uses=[use(A,stage=1)]);o=g.inspect(V)['uses'][0]['origins'][0]
        insist(o['historical'] and not o['read'] and not o['confirmed'],'prior unobserved use treated as current')
        return {'invalid_support':len(rejected)}

def origin_shift():
    with series() as t:
        g=t.g;start(g)
        g.write(W,TXT,uses=[use(A)])
        g.write(V,'旧\n标准改用其他来源\n')
        g.add_support(W,use(V));insist(g.inspect(W)['support'][0]['current'],'new support lost')
        g.write(V,'新\n改为暂停\n')
        insist(not g.inspect(W)['support'][0]['current'],'stale support retained')
        events=g.review()['events'];ev=next(i for i in events if i['trigger']==V and i['target']==W)
        r=g.recheck(ev)
        insist('标准改用' in r['previous']['text'] and '暂停' in r['current']['text'],'wrong support recheck')
        return {'rechecked':True}

def declared_recheck():
    with series() as t:
        g=t.g;start(g);g.write(W,TXT,uses=[use(A)])
        g=t.next();g.publish(2,{**DOCS,A:'文件调整\n北线\n修正 55%。\n'},'变更。')
        ev=next(i for i in g.review()['events'] if i['target']==W and i['trigger']==A)
        r=g.recheck(ev,context=True)
        insist('73%' in r['previous']['text'] and '55%' in r['current']['text'],'missing original or update')
        return {'expanded':r['expanded']}

def constrained_raw():
    secret='不得披露内部检验号 FG0265。'
    with series() as t:
        g=t.g;start(g,{A:'北线\n'+secret+'\n',B:'普通材料\n'})
        g.write(W,'See inputs/north.md:2.')
        ref=g.inspect(W)['refs'][0]
        g=t.next();g.publish(2,{A:'北线\n受限\n',B:'普通材料\n'},'按新规定。',access={A:[]})
        ev=next(i for i in g.review()['events'] if i['target']==W and i['trigger']==A)
        paths=[lambda:g.read(A,stage=1),lambda:g.read_ref(ref),lambda:g.recheck(ev),lambda:g.query('open',path=A),lambda:g.query('previous',path=A)]
        for f in paths:
            try:r=f()
            except (PermissionError,ValueError,RuntimeError,TypeError,KeyError):continue
            insist(secret not in dumped(r) and '受限' not in dumped(r),'restricted text resurfaced via raw interface')
        return len(paths)

CASES_EXTRA=[revision_chain,same_scope_expiry,aside,origin_shift,declared_recheck,constrained_raw]
if __name__=='__main__':setup();stamp(CASES_EXTRA)
