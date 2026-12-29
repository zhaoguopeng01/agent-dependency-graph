"""Independent, paired path check. The worker sees only actions and real natural-language texts.
No target list enters it. This is additional offline diagnosis, not a scored task."""
import sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,require,ROOT,digest,canonical,readjson,writejson
def worker():
    from graph.adapter import GraphAdapter
    jobs=json.loads(sys.stdin.buffer.read());output=[]
    for events in jobs:
        with tempfile.TemporaryDirectory() as d:
            g=GraphAdapter(Path(d).resolve())
            trace=[];summaries=[]
            try:
                for e in events:
                    op=e[0]
                    if op=='publish':res=g.publish(*e[1:])
                    elif op=='read':res=g.read(e[1])
                    elif op=='open':res=g.query('open',path=e[1])
                    elif op=='write':res=g.write(*e[1:])
                    elif op=='cut':
                        pin=g.end_stage();g.close()
                        g=GraphAdapter.resume(Path(d).resolve(),pin)
                        res={'restored':pin['stage']}
                    elif op=='list':
                        res=g.query('list');require(not res['more'],'single diagnostic page')
                        state=g.snapshot()
                        require(not state['reviews'] and not any(a.get('uses') for a in state['drafts'].values()),'no approvals or manual dependencies')
                        summaries.append(dict(visible={i['path']:i['state'] for i in res['items'] if i['kind']=='draft'},
                             bindings={p:[x['binding'] for x in dr['work']] for p,dr in state['drafts'].items()},
                             prior={p:sum(x.startswith('@prior/') for x in dr['dirty']) for p,dr in state['drafts'].items()},
                             local_reads=len(state['returned']),no_authorization=True))
                    else:raise ValueError(op)
                    trace.append([digest(e),digest(res)])
                g.end_stage();output.append(dict(views=summaries,trace=trace,actions=digest(events)))
            finally:g.close()
    print(canonical(output))
if __name__=='__main__':
    import json
    enforce()
    if '--worker' in sys.argv:
        worker();raise SystemExit
    sources={'inputs/calendar.md':'Keep the room inventory current.\n'}
    pubs=lambda k:['publish',k,sources,'Maintain the instrument register and the internal notes.']
    terms=['The amber cart carries twelve numbered audio receivers.\n','The grey cart carries twelve numbered video receivers.\n']
    new=[t.replace('twelve','nine') for t in terms]
    files=['work/w1.md','work/w2.md']
    rows={'work/m1.md':'Set out twelve receivers from the amber trolley.',
          'work/m2.md':'Set out twelve receivers from the grey trolley.',
          'work/m3.md':'Assign twenty-four handsets across the two loads.',
          'work/m4.md':'Switch on the reading desk lamp.',
          'work/m5.md':'Packing memo\n'+terms[0],'work/m6.md':'Packing memo\n'+terms[1]}
    plans=[];labels=[]
    for order in ([0,1],[1,0]):
        for action in ('read','open'):
            for delay in (False,True):
                for index in [0,1]:
                    common=[pubs(1)]+[['write',p,v] for p,v in zip(files,terms)]
                    for fname,v in rows.items():
                        common += [[action,files[i]] for i in order]+[['write',fname,v]]
                    common+=[['list']]
                    if delay:common+=[['cut'],pubs(2)]
                    plans.append(common+[['write',files[index],new[index]],['list']])
                    labels.append((action,delay,index,order))
    proc=subprocess.run([sys.executable,'-I','-B','-S',str(Path(__file__).resolve()),'--worker'],
            input=canonical(plans),capture_output=True,text=True,timeout=100)
    require(proc.returncode==0,proc.stderr[-700:]);data=json.loads(proc.stdout)
    report=[]
    for obs,(action,delay,i,order),plan in zip(data,labels,plans,strict=True):
        require(obs['actions']==digest(plan),'action mismatch')
        pre,post=obs['views']
        selected=[p for p in rows if post['visible'][p]=='changed']
        require(not any(v=='changed' for v in pre['visible'].values()),'change before the revision')
        gold={'verbatim':'work/m%d.md'%(i+5),'restated':'work/m%d.md'%(i+1),'total':'work/m3.md'}
        report.append(dict(route=action,after_restart=delay,upstream=files[i],order=order,observed=selected,
          hit={k:p in selected for k,p in gold.items()},other=sorted(set(selected)-set(gold.values())),expected=gold,receipt=obs))
    counts={}
    for r in report:
        name=r['route']+('_later' if r['after_restart'] else '_same')
        c=counts.setdefault(name,dict(trials=0,other=0,verbatim=0,restated=0,total=0))
        c['trials']+=1;c['other']+=len(r['other'])
        for key,v in r['hit'].items():c[key]+=v
    print(counts)
    out=dict(caveat='fixed text, no live agent. Two orders and symmetric updates are not independent samples. Worker receives event list only.',plans=plans,records=report,by_mode=counts)
    if '--write' in sys.argv:writejson(ROOT/'results/09_lineage.json',out)
    else:
        old=readjson(ROOT/'results/09_lineage.json')
        require(old['by_mode']==counts and old['plans']==plans,'lineage behavior changed')
        for a,b in zip(old['records'],report,strict=True):require(a['receipt']['views']==b['receipt']['views'],'local views changed')

