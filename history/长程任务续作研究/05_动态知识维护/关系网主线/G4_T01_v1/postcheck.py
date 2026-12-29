"""No inference. Compare separate observed candidates, raw lines, and packet lengths only."""
from study import *
from collections import Counter
from audit import judge

def check_output():
    x=read(BOX);abc=read(DIR/'ABC/hold.json'); ab=read(DIR/'AB/hold.json')
    meta=abc['audit']['discovery']
    before=meta['first'];after=meta['reverse'];truth=judge.source()
    detail=read(P/'audit/cost.json')['predicates']
    # Only compare observations. Neither reconstruction was shown to the author.
    a={c.anchor(x) for x in before};z={c.anchor(x) for x in after}
    def pset(k):return sorted(list(k))
    graph=abc['audit']['journal']
    assert len(graph)==9
    for j in graph[:8]:
        assert int(j['event'].split('/')[1][:3])==j['time']
    plate=abc['packet']['原稿依赖复核']['已核对位置']
    zones={q['subject']:[] for q in plate}
    for row in plate:
        zones[row['subject']].append(row['field'])
        if row['field']=='记者':
            text=x['work'][row['file']].splitlines()
            offset=row['line']-1
            assert text[offset].strip('*')==row['equals']
            codes=[]
            for line in text[offset+1:]:
                if line.startswith('**'):break
                codes.extend(re.findall(r'#(\d+)',line))
            assert row['subject'] in codes
    display=[]
    for k in ('安排','暂停','待核','总数'):
        values=[d for d in meta['path'] if d['source']==['总计',k]]
        display.append(dict(field=k,series=[(r['period'],r['value'],r['match']) for r in values]))
    locations=sorted({(q['file'],q['line']) for q in plate if q['verdict']=='复核修订'})
    refs=[tuple(q['refs']) for q in plate if q['subject']=='总计']
    # Traceable cost accounting. No alternative packets sent.
    textrows=[r for r in plate if (r['file'],r['line']) in locations]
    remaining=[r for r in plate if r not in textrows]
    idx=[];compact=[]
    for row in textrows:
        if row['refs'] not in idx:idx.append(row['refs'])
        compact.append(dict(row,refs=idx.index(row['refs'])))
    fieldsonly=dict(**ab['packet'],原稿依赖复核=dict(已核对位置=textrows,单路候选仅供回查=[]))
    shorter=dict(**ab['packet'],原稿依赖复核=dict(依据表=idx,已核对位置=compact,单路候选仅供回查=[]))
    assert [dict(row,refs=idx[row['refs']]) for row in compact]==textrows
    base=count(ab['packet'])
    by_arm={}
    for m in VARIANTS:
        a0=read(DIR/m/'result.json')
        doc=a0['work']
        s=judge.score(doc)
        assert doc==read(P/'audit/blind'/(read(P/'key.json')[m]+'.json'))
        by_arm[m]=dict(csv=s['result'],flags=s['fail'],review=s['review'],summary=doc[N].splitlines()[2],
            covered=sorted(set(re.findall(r'#(\d+)',doc[N]))),memo=a0['after']['memo'])
    return dict(candidates=dict(before=len(a),after=len(z),both=len(a&z),only_old=pset(a-z),only_new=pset(z-a)),
        lines=locations,verified_ok=sum(d['ok'] for d in detail),fields=display,
        source_lists=len(refs),distinct_lists=len(set(refs)),
        lengths=dict(base=base,actual=count(abc['packet']),changed_location=count(fieldsonly),deduplicated=count(shorter),
                    unchanged_locations=len(remaining)),actions=by_arm)
if __name__=='__main__':
    z=check_output()
    if '--save' in sys.argv:put(P/'audit/postcheck.json',z)
    assert fmt(z)+'\n'==(P/'audit/postcheck.json').read_text()
    print(z['candidates'],z['lengths'],z['lines'])
