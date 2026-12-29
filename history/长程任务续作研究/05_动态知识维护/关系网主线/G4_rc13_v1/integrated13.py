"""Fixed historical materials, injected judgments. No task or writer."""
from local13 import *
from network13 import Network13
from checklayout11 import fixture,answers
from state_s import anchors
from unittest.mock import patch
import audit_network12 as old

def point():
    n,z=fixture(6);n=Network13(n.g,n.d);g=n.g
    old.authority(g,{})
    affected='AT2024hfr/JD2460426.590-Swope-i'
    kept=['AT2024hfs/JD2460426.577-Swope-g','AT2024hfs/JD2460426.582-Swope-i']
    unrelated='AT2024hfr/发现与邻近星系'
    keys=[affected,*kept,unrelated]
    for k in keys:
        q=g.request_use(k,'analysis')
        g.review_use(q,actor='replay',reason='assume prior approval to isolate impact',decision='yes',cited=q['pins'])
    def status(g):return [g.resolve(k,'analysis')['state'] for k in keys]
    steps=[status(g)]
    arriving=[z.db[s] for s in z.new]
    a=n.preview_scope(arriving)
    ranks={r['id']:[v[0] for v in r['candidates']] for r in a['candidates']}
    require(affected in ranks['36402'],'absent warning')
    g.advance(z.epoch,arriving,{},{})
    steps.append(status(g))
    # External inspection: only the three historical measurements in this isolated
    # replay share the challenged pair of objects, instrument and report.
    work={s:[] for s in z.new}
    work['36402']=[affected,*kept]
    acting=dict(reviewer='controlled replay',reason='isolate GCN 36402:9 and original Swope measurements')
    g.bound_sources(g.frontier()['ticket'],work,**acting)
    steps.append(status(g));cost=[]
    together=Network13.restore(n.checkpoint()).g
    packet=together.scope_bundle('36402',[*kept,affected])
    votes={}
    for k in [*kept,affected]:
        votes[k]=dict(reason=acting['reason'],lines=[9],verdict='fact' if k==affected else 'unchanged')
        q=g.scope_read(k,'36402');cost.append(q['needed'])
        g.settle_scope(q,verdict='fact' if k==affected else 'unchanged',lines=[9],**acting)
    steps.append(status(g))
    together.settle_bundle(packet,votes,reviewer=acting['reviewer'])
    require(together.unsettled()==g.unsettled() and status(together)==status(g) and
            together.book['must']==g.book['must'] and packet['needed']<sum(cost),'unsafe grouping')
    require(steps==[['valid']*4,['pending']*4,['pending']*3+['valid'],['pending']+['valid']*3],'release')
    # Only now attach the archived correction. The ranker and approvals never see it.
    r=next(v for v in sum(answers(6),[]) if v['key']==affected)
    row=dict(r);row.pop('requires');row['pins'],err=anchors(row['evidence'],z)
    require(not err and row['state']=='revoked' and 9 in row['pins']['36402'],'wrong point')
    row['time']=z.epoch[:10]
    g.advance(z.epoch,[],{affected:row},{affected:[]})
    g.settle_scope(g.scope_read(affected,'36402'),verdict='corrected',lines=[9],**acting)
    n=Network13.restore(n.checkpoint());steps.append(status(n.g))
    require(steps[-1]==['revoked']+['valid']*3,'stale state')
    data=n.query(z,keys,'analysis',limit=16384)
    require(set(data['usable'])==set(keys[1:]) and 9 in data['shown']['36402'],'lost line')
    return dict(keys=keys,steps=steps,rank=ranks['36402'].index(affected)+1,scope_request_tokens=cost,
                retrieved=data['usable'],grouped_scope=packet['needed'],query_tokens=data['tokens'],remaining=sorted(n.g.unsettled()))
def report():
    with patch.object(old,'Network12',Network13):
        uses=old.connect()
    require(len(uses)==15 and all(x['matches'] and not x['missing_if_accepted'] for x in uses),'old uses')
    return dict(uses=uses,point=point())
if __name__=='__main__':print(report()['point'])
