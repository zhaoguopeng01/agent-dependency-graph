"""Run one stage with --live, or replay all accepted artifacts without a call."""
from network_fixed import *
from pathlib import Path
import argparse
OUT=ROOT/'runs_fixed'
ORDER=['R1','R2','R3']
def save(p,o,live):
    if live:put(p,o)
    need(read(p)==o,p)
def frozen():
    return {str(f.relative_to(ROOT)):sha(f.read_bytes())for f in sorted([ROOT/(x+'.py')for x in ('network','model','materials','run')]+[ROOT/'验证约定.md']+list(CASES.glob('*.json')))}
def before_run(live):
    confirm()
    pins=frozen()
    need(pins==read(ROOT/'protocol.json')['inputs'],'original protocol changed')
    check(ROOT/'runs/R1')
    for f in ['network_fixed.py','run_fixed.py','修正说明.md','protocol.json','runs/R1/receipt.json']:
        pins[f]=sha((ROOT/f).read_bytes())
    data={'inputs':pins,'model':identity(),'separate_threads':True,'order':ORDER}
    save(ROOT/'protocol_fixed.json',data,live)
    if live:install()
def stage(tag,live):
    home=OUT/tag
    t=read(CASES/(tag+'.json'))
    need(tag==t['id'],tag)
    timer=ticks()
    n=int(tag[1])
    prev=None
    if n>1:
        folder=OUT/(tag[0]+str(n-1))
        prev=sha((folder/'receipt.json').read_bytes())
        check(folder)
        base=read(folder/'graph.json')
        nodes,links=base['nodes'],base['links']
    else:nodes,links={},[]
    fresh=fresh_nodes(t)
    kept,context=before(nodes,links,t,fresh)
    prompt=extract_prompt(t,fresh,kept,context)
    t0=ms(timer)
    if tag=='R1':
        delta,u=ask(ROOT/'runs/R1','update',prompt,EXTRACT,False)
    else:delta,u=ask(home,'update',prompt,EXTRACT,live)
    timer=ticks()
    save(home/'delta.json',delta,live)
    req=update(nodes,links,t,fresh,kept,delta)
    pre=graph_export(nodes,links,t)
    t1=ms(timer)
    timer=ticks()
    ret=retrieve(nodes,links,t,req)
    t2=ms(timer)
    save(home/'selection.json',ret,live)
    bill=None
    if not ret['hold']:
        result,bill=ask(home,'write',writing_prompt(ret['packet']),DELIVER,live)
        timer=ticks()
        save(home/'result.json',result,live)
        commit_result(nodes,links,t,result,ret,home)
    else:
        timer=ticks()
        need(not (home/'write').exists() and not (home/'result.json').exists(),'writer called on hold')
    post=graph_export(nodes,links,t)
    save(home/'graph.json',post,live)
    t3=ms(timer)
    costs=dict(update=u,writer=bill,observations=len(fresh),nodes=len(nodes),edges=len(links),selected=len(ret['selected']),
               snapshot_bytes=(home/'graph.json').stat().st_size,source_bytes=(CASES/(tag+'.json')).stat().st_size,
               packet_bytes=len(fmt(ret['packet']).encode()) if bill else 0)
    costfile=home/'cost.json'
    if live and not costfile.exists():
        put(costfile,dict(**costs,local_ms=dict(load_and_prepare=t0,update=t1,retrieve=t2,archive=t3)))
    actual=read(costfile)
    need({k:v for k,v in actual.items()if k!='local_ms'}==costs,tag)
    seal=dict(tag=tag,prior=prev,protocol=sha((ROOT/'protocol_fixed.json').read_bytes()),files=checksums(home))
    save(home/'receipt.json',seal,live)
    check(home)
    print(tag,'nodes',len(nodes),'edges',len(links),'handoff',ret['selected'],'hold',ret['hold'],'tokens',u['input']+u['output'],bill['input']+bill['output']if bill else 0,flush=True)
def checksums(home):
    return {str(p.relative_to(home)):sha(p.read_bytes())for p in sorted(home.rglob('*.json')) if p.name!='receipt.json'}
def check(home):
    need(read(home/'receipt.json')['files']==checksums(home),home)
def run(live,stages):
    before_run(live)
    for tag in stages:stage(tag,live)
    tokens=[read(f)['thread']for f in OUT.glob('*/*/usage.json')]
    need(len(tokens)==len(set(tokens)),'repeated thread')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('tags',nargs='*')
    args=parser.parse_args()
    need(set(args.tags)<=set(ORDER),'unknown time')
    if args.live:need(len(args.tags)==1,'one live stage per command')
    run(args.live,args.tags or ORDER)
