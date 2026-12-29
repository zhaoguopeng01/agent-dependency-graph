"""Offline accounting. Summaries derived from signed batches, no model access."""
from checks import *
def quality(rows):
    return dict(n=len(rows),**{k:sum(x[k] for x in rows) for k in
                ('V','A','VA','refs','used_ok','citation','agreeV','agreeA')},
                labels=sum(x['pred']==x['expected'] for x in rows),
                failed=[x['code'] for x in rows if not x['VA']])
def cost(rows):
    bills=[b for x in rows for b in g.read(P/x['path'])['bills']]
    v={k:sum(x[k]for x in rows)for k in ('total','calls','cached','maintenance','reader','reader_input','docs','of','bytes')}
    v.update(inputs=sum(b['input']for b in bills),outputs=sum(b['output']for b in bills),
            retries=sum(b['retries']for b in bills),reread_calls=sum(b['part']=='reread'for b in bills),
            reread_tokens=sum(b['input']+b['output']for b in bills if b['part']=='reread'),
            reread_files=sum(len(x['reread'])for x in rows),prefetch_files=sum(len(x['prefetch'])for x in rows))
    assert v['total']==v['maintenance']+v['reader']==v['inputs']+v['outputs']
    return v
def brief(rows):
    end=[x for x in rows if x['time']>=2]
    past=[x for x in rows if x['time']<2]
    pairs=sorted({x['case'] for x in rows})
    def all_good(case,subset):
        return all(x['VA'] for x in subset if x['case']==case)
    paths=[r for r in end if r['VA']and all_good(r['case'],past)]
    return dict(q0=quality([x for x in past if x['time']==0]),q1=quality([x for x in past if x['time']==1]),
                end=quality(end),all=quality(rows),pairs=sum(all_good(k,end)for k in pairs),
                paths=len(paths)if past else None,
                clean=sum(all_good(k,rows)for k in pairs)if past else None,
                cost=cost(rows),terminal_cost=cost(end),
                tokens_per_path=(sum(x['total']for x in rows+past)/len(end))if past else None)
def compare(rows,first,other):
    aa,bb=[{(x['case'],x['time']):x for x in rows if x['arm']==k and x['time']>=2}for k in (first,other)]
    assert aa.keys()==bb.keys()
    out={}
    for score in ['V','A','VA']:
        out[score]={}
        for side,sign in [('gain',1),('loss',-1)]:
            out[score][side]=[list(t)for t in aa if aa[t][score]-bb[t][score]==sign]
    return out
def summary(rows):
    assert len({r['code']for r in rows})==len(rows)
    by={k:brief([v for v in rows if v['arm']==k])for k in METHODS+DIAG}
    comparisons={a+'-'+b:compare(rows,a,b)for a,b in [('G3','G2'),('G3','B3'),('G3','R'),('G2x','G2'),('G3x','G3')]}
    return dict(methods=by,comparison=comparisons,review=quality(rows),
            main=cost([r for r in rows if r['arm']in METHODS]),diagnostic=cost([r for r in rows if r['arm']in DIAG]))
def table(rows):
    idx={(x['case'],x['time'],x['arm']):x for x in rows}
    lines=['# 逐项核查','','每个格子可打开实现当时的交接、原始答复、费用与状态。格内依次显示交接、行动。✓ 为通过，× 为失败。甲乙共用同一份续期档案。G2x、G3x 只在末期清空附注并重读，不能看作独立项目。','',
        '| 任务 | 时点 | 原动作 | G2 | B3 | G3 | R | G2x | G3x |','|---|---|---|---|---|---|---|---|---|']
    def cell(x):
        if not x:return '—'
        score=''.join('✓' if x[k] else '×' for k in 'VA')
        return f"[{score}]({x['path']})"
    names=['初期','续期','甲','乙']
    for c in data(1)+data(2):
        for i in range(4):
            line=[c['id'],names[i],c['gold'][i]['action']]+[cell(idx.get((c['id'],i,arm)))for arm in METHODS+DIAG]
            lines.append('| '+' | '.join(line)+' |')
    lines+=['','## 未通过项及裁定','','[匿名双评与裁定](reviews/)','']
    for x in rows:
        if x['VA'] and x['agreeV']and x['agreeA']:continue
        label='、'.join(k for k in 'VA' if not x[k]) or '复议后通过'
        lines.append(f"- [{x['case']} {names[x['time']]} {x['arm']}]({x['path']})　{label}　{x['reason']} （{x['code']}）")
    return '\n'.join(lines)+'\n'
def build():
    rows=sum([verified(w)for w in 'abc'],[])
    assert len(rows)==120
    results={k:summary(v) for k,v in [('first',rows[:60]),('second',rows[60:]),('pooled',rows)]}
    g.put(P/'scores.json',rows)
    g.put(P/'results.json',results)
    dest=P/'逐项核查.md'
    if dest.exists():assert dest.read_text()==table(rows)
    else:dest.write_text(table(rows))
    for key,d in results.items():
        print(key,'V A pair path total')
        for arm,s in d['methods'].items():
            print(arm,s['end']['V'],s['end']['A'],s['pairs'],s['paths'],s['cost']['total'])
    return results
if __name__=='__main__':build()
