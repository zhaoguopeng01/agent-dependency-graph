from freeze6 import *
import subprocess
def mark(rows,options):
    must={i for i,x in enumerate(rows) if x['label']=='应复查'}
    caution={i for i,x in enumerate(rows) if x['label']=='不确定'}
    out=dict(n=len(rows),must=len(must),caution=len(caution))
    for a in options:
        sel={i for i,x in enumerate(rows) if x[a]}
        out[a]=dict(selected=len(sel),miss=[[rows[i]['k'],rows[i]['key']] for i in sorted(must-sel)],
                   missing_unknown=[[rows[i]['k'],rows[i]['key']] for i in sorted(caution-sel)],extra=len(sel-(must|caution)))
    return out
def scoring(pred):
    assert same(pred,read(LOCK))
    for x in ('hidden','edge_ref'):
        subprocess.run([sys.executable,'-B',str(ROOT/x/'verify.py')],stdout=subprocess.DEVNULL,check=True,cwd=ROOT/x)
    tab={};by={};items={}
    choices=read(V5/'r1.lock.json')['cases']
    for key,lab in [('legacy',V4/'legacy/labels.json'),('tail',V4/'tail/labels.json'),('position',V5/'positions/labels.json'),('hidden',ROOT/'hidden/labels.json')]:
        rows=read(lab)
        assert len(rows)==len(set((v['k'],v['key']) for v in rows))
        arms=['G5','G6'] if key in ('legacy','tail') else ['G5','r1','seed','G6']
        for row in rows:
            i=row['key'];k=str(row['k'])
            if key in ('legacy','tail'):
                row['G5']=next(z['G5'] for z in read(V5/'grade.json')['details'] if z['key']==i and z['k']==row['k'])
                row['G6']=next(q['review'] for q in pred['structured'][k]['predictions'] if q['key']==i)
                assert row['G5']==row['G6']
            else:
                st=pred['positions'][k]['analysis']
                assert i in st['why']
                row.update(G5=i in choices[k]['core'],r1=i in choices[k]['r1'],seed=i in st['seeds'],G6=i in st['selected'],decision=st['why'][i])
        items[key]=rows
        tab[key]=mark(rows,arms)
        by[key]={str(k):mark([x for x in rows if x['k']==k],arms) for k in sorted({x['k'] for x in rows},key=str)}
    edges=read(ROOT/'edge_ref/edges.json');info={};union={}
    for k in ('9','13','wrong2'):
        truth=[z for z in edges if str(z['k'])==k]
        certain={(x['src'],x['dst']) for x in truth if x['certain']}
        weak={(x['src'],x['dst']) for x in truth if not x['certain']}
        g=pred['positions'][k]['analysis']
        links={(p['src'],p['dst']) for p in g['edges']}
        prop={(p['src'],p['dst']) for p in g['edges'] if p['propagate']}
        base={(a,b) for a,b,t in choices[k]['edges']}
        ix=[f['key'] for f in g['frames']]
        adj=set(zip(ix,ix[1:]))
        for arm,es in [('previous',base),('adjacent',adj),('G',links),('propagate',prop)]:
            row=dict(reference=len(certain),ambig=len(weak),n=len(es),hit=len(es&certain),hit_ambig=len(es&weak),other=len(es-(certain|weak)),
                reversed_only=len({(a,b) for a,b in certain if (b,a) in es and (a,b) not in es}))
            info.setdefault(arm,{})[k]=row
            union.setdefault(arm,Counter()).update(row)
        for x in truth:x['G6']=(x['src'],x['dst']) in links
    g=tab['hidden']['G6'];y=tab['hidden']['r1']
    added={tuple(z) for z in g['miss']+g['missing_unknown']}-{tuple(z) for z in y['miss']+y['missing_unknown']}
    gates={key:not tab[key]['G6']['miss'] and not tab[key]['G6']['missing_unknown'] for key in ('legacy','tail','position')}
    gates.update(upper_tail=tab['tail']['G6']['extra']<=11,upper_position=tab['position']['G6']['extra']<=18,
                 new_blind_miss=not added,tests=len(pred['tests'])==21)
    return dict(prediction=digest(LOCK),marks=tab,periods=by,items=items,relations=edges,match=info,totals=union,gates=gates)
if __name__=='__main__':
    q=scoring(build());put(ROOT/'scores.json',q)
    for k,d in q['marks'].items():print(k,d)
    print(q['totals'],q['gates'])
    for r in q['items']['hidden']:
        if r['label'] in ('应复查','不确定') and not r['G6']:print(r)
