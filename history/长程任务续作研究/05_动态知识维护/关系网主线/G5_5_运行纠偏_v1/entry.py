"""G5.5, integration revision 1. Trusted host, one call per stage.
Only the callable request and its replies may be bridged to an untrusted reader.
The frozen G55 source, checkpoints and old experiments are unchanged.
"""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import admit,bind,ROOT,pin,need,filepin,REGISTER_PIN
from supply import Desk, ranges
from route import select

PARENT=ROOT/'G5_5_v1'
need(filepin(PARENT/'SHA256SUMS')=='1befbbbf85bd6ac2f45a0c10b881beb20447341a78a6334e655e87ac461def09',
     'wrong parent')
for line in (PARENT/'SHA256SUMS').read_text().splitlines():
    h,n=line.split('  ',1)
    if n in ('g55.py','semantic55.py'): need(filepin(PARENT/n)==h, 'core changed')
sys.path.insert(0,str(PARENT))
from g55 import G55
from semantic55 import _pool,PROMPT,AXIS
import g55,semantic55
need(Path(g55.__file__).resolve()==PARENT/'g55.py' and
     Path(semantic55.__file__).resolve()==PARENT/'semantic55.py', 'wrong modules')

REV='G5.5/host-r1'
GUIDE='保留原观察、例外及可核出处。核对本期新增信息，未决项不得当成授权。声明实际采用的依据、用途、行段。'
# Preserve the two-axis protocol. An action and its wording are different.
DECISION=PROMPT.replace('change = edit or stop relying on the draft','change = change the next action or stop relying on the decision').replace(
        'keep = unaffected','keep = same action, including a factual refresh without a decision change')
INHERIT=tuple(filepin(Path(__file__).with_name(f)) for f in ('entry.py','route.py','admission.py','supply.py'))

def policy(g,purpose):
    return g.materials(purpose,since=g.stage)['policies']

def _checkpoint(permit, graph, task, purpose, rules, trace):
    data={'version':REV,'build':list(INHERIT),'registry':REGISTER_PIN,'selection':pin(permit),
          'graph':graph,'task':task,'purpose':purpose,'rules':rules,'trace':pin(trace)}
    return dict(data,checksum=pin(data))

def _restore(root,prev,permit,t,purpose):
    need(type(t) is int and t>0, 'invalid stage')
    if prev is None:
        need(t==1,'missing continuation')
        return G55(root)
    a=deepcopy(prev)
    need(a.pop('checksum')==pin(a) and a['version']==REV and tuple(a['build'])==INHERIT
         and a['registry']==REGISTER_PIN and a['selection']==pin(permit)
         and a['graph']['stage']==t-1 and a['purpose']==purpose, 'foreign run or missing stage')
    g=G55.resume(root,a['graph'])
    try:
        need(prev['task']==g.task(purpose=purpose) and prev['rules']==g._rules_for(purpose),'scope drift')
        return g
    except BaseException:
        g.close()
        raise

def _review(g,purpose,profile,prev,decide,basis,invoke,limit):
    since=g.stage-1
    opts={'since':since,'limit':limit}
    plan=g.prepare_review(purpose,**opts)
    data=g.materials(purpose,since=since)
    need(data['complete'] and data['task'].strip(),'incomplete visibility')
    errors={f:g.inspect(f,purpose=purpose)['errors'] for f in data['drafts']}
    route=select(plan,profile,prev['task'] if prev else None,prev['rules'] if prev else [],errors)
    focus=set(route['focus'])
    called={'action':[],'basis':[]}
    def run(role,p,callback,ins):
        # The frozen host sees all evidence. Nothing goes to the external reader until here.
        rows=[r for r in p['items'] if r['id'] in focus]
        if not rows: return [] if role=='action' else {}
        ids=[r['id'] for r in rows]
        called[role].extend(ids)
        ctx=Desk(role,p,rows,ins)
        result=invoke(ctx,callback)
        if role=='action':
            need(type(result) is list and len(result)==len(ids)
                 and {r['id'] for r in result}==set(ids)
                 and all('basis' not in r for r in result),'incomplete or injected action')
        else:
            need(type(result) is dict and set(result)==set(ids),'missing independent basis')
        for row in result if role=='action' else result.values():
            need(all(k in ctx.sent or (k in ctx.index and ctx.index[k][2]=='withdrawn')
                     for k in row.get('cite',[])), 'citation not opened in this context')
        return result
    def first(ins,p):
        need(ins==PROMPT,'changed core prompt')
        return run('action',p,decide,DECISION)
    def second(ins,p):
        need(ins==AXIS,'changed basis prompt')
        return run('basis',p,basis,AXIS)
    if plan['packets']:
        need(not focus or (callable(decide) and callable(basis) and decide is not basis),
             'two independent review audiences required')
        a=g.assess(purpose,first,basis_reviewer=second,**opts)
        need(a==g.current_advice(purpose,**opts) and not a['authorizations'],'advice drift')
        need(set(called['action'])==focus and set(called['basis'])<=focus,'review bypass')
        # Missing in the frozen ledger means unknown. Never synthesize a "keep".
        need(all(a['items'][k]['status']=='uncertain' for k in set(plan['index'])-focus),
             'deferred item was closed')
        p=plan['packets'][0]
        items=[i for q in plan['packets'] for i in q['items']]
    else:
        a={'items':{},'queues':{'review':[],'refresh_only':[]},'authorizations':0}
        pool,changes=_pool(g,data)
        p=dict(task=data['task'],stage=g.stage,purpose=purpose,evidence=pool,
               changes=changes,rules=data['policies'])
        items=[]
        route['incoming']=[x['new'] for x in changes if not x['kind'].startswith('draft-')]
        route['orphans']=route['incoming'][:]
    return p,items,route,a,called,plan,errors

def _author(g,purpose,action,p,items,route,advice,invoke,writer,dest,paths,guide):
    need(g._can(dest,purpose,g.stage) and g.constraint(action,purpose)['status']=='allow',
         'writer outside scope')
    need(dest.startswith('work/') and dest not in g._state['receipts'],'reserved output')
    first=len(g._collector.readlog)
    def history(path,stage=None):
        n=g.stage if stage is None else stage
        need(type(n) is int and 1<=n<=g.stage and path.startswith('work/'),'not a draft')
        return g.visible_read(path,purpose,stage=stage)
    ctx=Desk('author',p,items,guide,advice=advice,route=route,paths=paths,history=history)
    start=pin(g.materials(purpose,since=g.stage-1))
    response=invoke(ctx,writer)
    need(start==pin(g.materials(purpose,since=g.stage-1)),'author scope changed')
    need(set(response)=={'text','uses'} and type(response['uses']) is list and
         response['text'].strip(),'writer reply')
    # Register only actual requested spans. A path in a menu is not a read.
    for k,rows in ctx.sent.items():
        name,stage,kind,b=ctx.index[k]
        for lo,hi in ranges(rows):
            actual=ctx.body[b]
            if kind.startswith('draft') and g._source_text(name,stage)!=actual:
                raise ValueError('earlier intra-stage version requires explicit review')
            visible=g.visible_read(name,purpose,stage=stage,lo=lo,hi=hi)
            need(visible==''.join(actual.splitlines(True)[lo-1:hi]),'source moved')
    for u in response['uses']:
        need(u['purpose']==purpose and u.get('action',action)==action,'different use')
        for o in u['origins']:
            stage=o.get('stage',g.stage); path=o['path']
            k=next((i for i,v in ctx.index.items() if v[:2]==[path,stage] and v[2] in ('current','draft')),None)
            lo,hi=o['first'],o['last']
            observed=k is not None and set(range(lo,hi+1))<=ctx.sent.get(k,set())
            need(stage==g.stage and (observed or (path in paths and path!=dest)),
                 'the author did not receive the claimed evidence interval')
    g._write_isolated(dest,response['text'],response['uses'],first)
    obs=g.inspect(dest,purpose=purpose)
    need(all(o['read'] and not o['confirmed'] for u in obs['uses'] for o in u['origins']),
         'false read marker')
    return obs,response['text']

def stage(root,project,mode,t,task,files,*,purpose,action,prev=None,rules=(),access=None,
          jobs=None,decide=None,basis=None,writer=None,dest='work/record.md',
          requested=None,guide=GUIDE,limit=900000,observer=None):
    """Default host entry. Caller keeps the returned seal separately.
    observer is an accounting sink on the trusted side, never part of a model's input.
    """
    permit=admit(project,mode)
    bind(permit,t,task,files)
    g=_restore(root,prev,permit,t,purpose)
    receipts=[]
    def invoke(ctx,fn):
        reply=deepcopy(fn(ctx.request))
        receipts.append(ctx.finish(reply))
        if observer: observer(ctx.role,deepcopy(ctx.log),deepcopy(reply))
        return reply
    try:
        g.publish(t,files,task,access=access,rules=rules)
        verdict=g.constraint(action,purpose)
        need(verdict['status']=='allow' and verdict['complete'],'unsettled policy')
        need(g.materials(purpose,since=t-1)['complete'],'visibility gap')
        calc=g.run(jobs) if jobs else {}
        need(not g.review()['pending_calculations'],'missing registered operations')
        p,items,route,a,called,plan,errors=_review(g,purpose,permit['profile'],prev,decide,basis,invoke,limit)
        available=set(g.materials(purpose,since=t)['drafts'])
        paths=set(requested) if requested is not None else ({dest} & available)
        need(paths<=available,'unknown requested output')
        paper=''; obs=None
        if writer:
            obs,paper=_author(g,purpose,action,p,items,route,a,invoke,writer,dest,paths,guide)
        # No unknown or unreviewed row receives a semantic verdict in the host layer.
        trace=dict(t=t,mode=mode,project=project,comparative=permit['comparative'],
                   purpose=purpose,scope=pin(verdict),route=route,called=called,
                   ticket=plan['ticket'],errors=errors,receipts=receipts,calculation=calc,
                   status={k:[a['items'][k]['status'],a['items'][k]['basis']['mode']] for k in route['focus']},
                   authorizations=0)
        meta=policy(g,purpose)
        seal=_checkpoint(permit,g.end_stage(paper),task,purpose,meta,trace)
        return dict(seal=seal,trace=trace,inspection=obs,advice=a,record=paper)
    finally:
        g.close()
