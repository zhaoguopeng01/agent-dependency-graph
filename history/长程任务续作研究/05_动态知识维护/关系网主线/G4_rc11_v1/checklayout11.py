"""Read an immutable plan first. Compare against same ordered prior proposals only afterwards."""
from plan11 import *
from selective11 import review_read
from packet10 import review_packet
from refill10 import replenish
from state_s import anchors
from collections import Counter

def answers(t):
    return [json.loads(read(f/'try1/answer.json')['raw']['choices'][0]['message']['content'])['changes']
        for f in sorted((PRE/f'sol/T{t}/calls').glob('*-extract'))]

def evaluate(n,s,pages,reference):
    job=n.review(s,pages)
    old=review_packet(n,s,pages)
    compact=review_read(n,s,pages)
    require(not compact['can_authorize'] and not compact['over'] and not compact['unresolved'],'guard')
    for key in ('view','held','prior','current','unresolved'):
        require(old[key]==compact[key],'compact loss '+key)
    require(set(compact['held'])>=reference,'missed required review')
    total=0;known=set();same=0
    for v,rows in zip(s.views,pages):
        total+=tokens(v['text']+'\n已经提交过的事项键 '+fmt(sorted(known)))
        for c in rows:
            known.add(c['key'].strip())
            links,err=anchors(c['evidence'],s.z)
            require(not err and links,'bad proposed source')
            same+=int(all(i in v['sources'] and (v['sources'][i] is None or set(ns)<=set(v['sources'][i])) for i,ns in links.items()))
    return dict(prepared=total,same_page=same,held=job['held'],extra=sorted(set(compact['held'])-reference),
        cold_old=old['needed'],cold=compact['needed'],delta=job['tokens'],total=total+compact['needed'],
        group_count=len(compact['groups']),package_hash=sha(compact['text']))

def report():
    require(frozen()==read(ROOT/'layouts.lock.json'),'layout drift')
    out={}
    for t in (2,6):
        n,z=fixture(t)
        s=n.prepare(z,1);pages=answers(t)
        full=set(n.review(s,[sum(pages,[])])['substitutions'])
        for j,changes in enumerate(pages,1):
            a=replenish(s,1,changes,peers=sum(pages[:j],[]))
            require(not a['invalid'] and not a['over'],'missing full evidence')
            full.update(a['pending'])
        base=read(P10/'joint_result.json')[str(t)]
        require(len(full)==base['full_hold'],'changed comparison')
        metrics={}
        for m in ('original','directory','first','shared'):
            val=evaluate(n,n.prepare(z,3,mode=m),pages,full)
            if m=='original':
                require(val['extra']==base['extra_wait'] and val['cold_old']==base['proof'] and
                    val['prepared']==base['prepared'],'historical mismatch')
            else:require(set(val['held'])<=set(metrics['original']['held']),'new omission')
            val['vs_full']=round(100*(1-val['total']/base['old']),2)
            val['vs_rc10']=round(100*(1-val['total']/base['totals']['independent_review']),2)
            metrics[m]=val
        out[str(t)]=dict(required=sorted(full),modes=metrics)
    return out
if __name__=='__main__':
    out=report()
    for k,v in out.items():
        for m,r in v['modes'].items():print(k,m,len(r['extra']),r['same_page'],r['prepared'],r['cold'],r['total'],r['vs_full'],r['vs_rc10'])
    write(ROOT/'layout_result.json',out)
