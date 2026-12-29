"""Integration boundary. Prior inputs stop before the task cut. No label imports."""
from maintain9 import *
from graph9 import Graph9
from query9 import Delivery9
from shared_s import read, history, sources, tag, stage, table, P, pack, CommitLog, tr
from paged_s import cover
import json

def desk(t):
    return cover(t,*sources(t),history(t,'G'),read(P/'archive/brief.json')['task'])
def accepted(t):
    """Recover only accepted historic extraction responses. Never read a rejected answer."""
    packet=read(stage(t)/'G/handoff.json')
    rows=[]
    if packet['opening']:
        for call in table(t,'G')['model']:
            if call['role']!='extract':continue
            require(call['structured']<=ONE,'rejected call')
            root=stage(t)/'calls'/call['key']
            f,=root.glob('try*/answer.json')
            text=read(f)['raw']['choices'][0]['message']['content']
            rows+=json.loads(text)['changes']
    return {'changes':rows},packet['extraction']['older']|packet['extraction']['current']
def ingest(g,z,raw,view):
    rows,edges,rec=hydrate(z,g,raw,view)
    updates=g.advance(z.epoch,[z.db[i] for i in z.new],rows,edges)
    return updates,rec
def historical(t):
    """Verbatim archived state as the starting condition, not an invented rc9 trajectory."""
    g=Graph9();d=Delivery9()
    for j in range(1,t):
        z,_,_=desk(j)
        st=read(stage(j)/'G/state.json')
        rows={k:deepcopy(v) for k,v in st['table'].items() if v!=g.table.get(k) or st['rules'].get(k,[])!=g.rules.get(k,[])}
        # This branch is an import of a committed rc8 snapshot, not a new decision.
        for k,r in rows.items():
            if g.rules.get(k) and g.rules[k]!=st['rules'].get(k,[]):
                r.update(prior_requires=g.rules[k],rule_review='verbatim committed rc8 import only')
        g.advance(z.epoch,[z.db[i] for i in z.new],rows,{k:st['rules'].get(k,[]) for k in rows})
        require(all(g.table[k]['state']==r['state'] for k,r in st['table'].items()),'historical state drift')
        d.bind(tag(j),history(j+1,'G')[tag(j)],g.table)
    return g,d
def handoff(d,z,g,p,update,unfinished):
    changed=set(update['changed'])
    note='自动维护有未完成项，请核对本期原件。\n' if unfinished else ''
    gaps=[*p['omitted'],*p['partial']]
    if gaps:note+='维护未读全的材料编号 '+fmt(gaps)+'。查档不受此限制。\n'
    pack0=d.query(z,g.table,g.rules,changed,z.words,limit=OPEN-tokens(note)-3,resolve=g.resolve)
    pack0['packet']=note+pack0['packet']
    pack0['tokens']=tokens(pack0['packet'])
    require(pack0['tokens']<=OPEN,'opening over budget')
    return pack0
def write_case(z,d,g,up,pack0,bill):
    ask=d.enable(z,g.table,g.rules,set(up['changed']),g.resolve)
    sess=Session(z,pack0['packet'],{'notes':WRITE_NOTE+'\n'+ask})
    status,files=sess.run(bill)
    return dict(status=status,files=files,log=sess.log)
def register(d,z,g,packet,result,folder,save):
    ok=result['status']=='submitted'
    expected={k:s.encode() for k,s in result['files'].items()}
    require(all(k in ('record.md','data.md','notes.md') for k in expected),'filename')
    require(ok==bool(expected) and (not ok or expected.get('record.md')),'draft')
    if save and ok:
        folder.mkdir(parents=True,exist_ok=False)
        for k,b in expected.items():
            with (folder/k).open('xb') as f:f.write(b)
    log=CommitLog()
    committed=log.accept('G',z.epoch,pack(packet['packet']),folder,expected,ok)
    require(ok==committed,'receipt')
    if ok:
        files={k:(folder/k).read_text() for k in expected}
        d.bind(tag(z.t),files,g.table)
    return log.history
