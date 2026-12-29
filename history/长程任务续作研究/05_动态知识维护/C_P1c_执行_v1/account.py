"""Cross-check circulation of documents, costs, label sensitivity, and the scope diagnostic."""
from summary import *
from scope.probe import checkgrades
def status(arm,sub):
    return dict(n=len(sub),both=sum(i['VA'] for i in sub),action=sum(i['A'] for i in sub),
                label=sum(i['pred']==i['expected']for i in sub),
                strict=sum(i['VA'] and i['pred']==i['expected']for i in sub),
                label_errors=[i['code']for i in sub if i['pred']!=i['expected']])
def comparison(rows,extra):
    groups={'G2':[],'G2x':[],'scope':[]}
    lookup={(x['case'],x['time'],x['arm']):x for x in rows}
    n_doc=n_seg=n_full=n_chars=n_sent=0
    for x in extra:
        key=x['case'];t=x['time']
        r=g.read(P/'scope/trials'/key/str(t)/'out.json')
        base=lookup[key,t,'G2']
        for a in ('G2','G2x'):groups[a].append(lookup[key,t,a])
        assert sha(P/'scope/trials'/key/str(t)/'out.json')==x['sha']
        assert r['original']==base['sha']
        assert r['packet']==dict(g.read(P/base['path'])['state']['packet'],note=r['packet']['note'])
        doc={d['id']:d['text']for d in r['packet']['docs']}
        n_doc+=len(doc)
        n_chars+=sum(len(z)for z in doc.values())
        note=r['packet']['note']
        spans=json.loads(note[note.index('{'):])['适用范围与条件原文']
        for k,role,z in spans:
            assert z in doc[k]
            n_sent+=len(z)
            n_full+=z==doc[k]
            n_seg+=1
        groups['scope'].append(dict(x,A=x['A'],VA=x['A']and x['V'],pred=r['answer']['action'],expected=base['expected'],
            reader=x['total']-x['extract']))
    out={}
    for arm,items in groups.items():
        ex=sum(i.get('extract',0)for i in items)
        fee=sum(i['reader']for i in items)
        carry=sum(i['maintenance']for i in groups['G2'])
        out[arm]=dict(status(arm,items),V=sum(i['V']for i in items),reader=fee,extra=ex,prior_maintenance=carry,terminal=fee+ex+carry,
            bad=[i['code']for i in items if not i['VA']])
    out['with_former_commission']=sum(bool(set(r['attached'])&{'T1','T2'}) for r in groups['G2'])
    out['dropped']=sum(x['dropped']for x in extra)
    out['quote_counts']=dict(docs=n_doc,segments=n_seg,whole_docs=n_full,chars=n_chars,quoted=n_sent)
    return out

def coverage(rows):
    out=[]
    for r in rows:
        if r['arm']!='G3' or not r['time']:continue
        st=g.read(P/r['path'])['state']
        prev={d['id']for d in st['archive']}-set(st['events'][-1]['arrivals'])
        ids=[]
        for f in ['maintain','reread']:
            path=(P/r['path']).parent/f/'request.json'
            if not path.exists():continue
            s=g.read(path)['messages'][0]['content']
            d=json.loads(s.split('\n')[-1])
            pieces=d['前期原件']+d.get('另调原件',[])
            ids.extend([x['id']for x in pieces])
        assert set(ids)==set(st['reread'])<=prev
        out.append(dict(case=r['case'],time=r['time'],available=len(prev),seen=len(set(ids)),
            total=len(ids),repeated=len(ids)-len(set(ids)),prefetch=len(st['prefetch']),extra=len(set(ids)-set(st['prefetch']))))
    return {period:{k:sum(d[k]for d in out if (d['time']>1)==end)for k in ('available','seen','total','repeated','prefetch','extra')}
        for end,period in [(False,'second'),(True,'end')]}
def accounting(rows,scope):
    return dict(sensitivity={a:{s:status(a,[x for x in rows if x['arm']==a and (x['time']>1)==end])
                    for end,s in [(False,'history'),(True,'end')]}for a in METHODS+DIAG},
                coverage=coverage(rows),matched=comparison(rows,scope))
if __name__=='__main__':
    rows=g.read(P/'scores.json')
    extra=checkgrades(1)+checkgrades(2)
    dossier=accounting(rows,extra)
    g.put(P/'account.json',dossier)
    print(dossier['coverage'],dossier['matched'])
