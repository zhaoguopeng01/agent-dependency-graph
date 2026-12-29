"""Supplementary natural-granularity audit separate from older atomic labels, no writeback."""
from common5 import *
def evaluate():
    labels=read(HERE/'positions/labels.json')
    ids={(x['k'],x['key']):x for x in labels}
    assert len(labels)==len(ids)==54
    rows=[]
    for k in (9,13,'wrong2','wrong3'):
        p=read(HERE/f'actions/{k}/result.json')
        raw=read(V4/f'runs/{k}/G.json')
        assert digest(V4/f'runs/{k}/G.json')==p['parent']
        for seg in raw['conditions']:
            s=seg['key'];label=ids[k,s]['label']
            assert label in ('应复查','不确定','脱离本期','稳定可沿用')
            row=dict(k=k,key=s,label=label,fragment=seg['fragment'])
            for a in ('C','G'):
                assert not p['arms'][a]['removed']
                row[a]=s in p['arms'][a]['selected']
            rows.append(row)
    assert len(rows)==54
    out={}
    for g in ((9,13),('wrong2','wrong3'),(9,13,'wrong2','wrong3')):
        subset=[x for x in rows if x['k'] in g]
        must=[i for i in subset if i['label']=='应复查']
        unsure=[i for i in subset if i['label']=='不确定']
        fields=dict(n=len(subset),must=len(must),unsure=len(unsure))
        for a in ('C','G'):
            selected=[i for i in subset if i[a]]
            miss=[(i['k'],i['key']) for i in must if not i[a]]
            unknown=[(i['k'],i['key']) for i in unsure if not i[a]]
            fields[a]=dict(review=len(selected),miss=miss,miss_uncertain=unknown,
                 extra=len(selected)-len(must)-len(unsure)+len(miss)+len(unknown))
        out[str(g[0])+'_'+str(len(g))]=fields
    return dict(counts=out,rows=rows)
if __name__=='__main__':
    r=evaluate()
    put(HERE/'position_result.json',r)
    print(r['counts'])
    for row in r['rows']:
        if not row['G'] and row['label'] in ['应复查','不确定']:print(row)
