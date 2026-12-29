"""T01 domain adapters. Pure functions over the initial work and released full schedules."""
import csv
import io
import re
import sys
from pathlib import Path
from collections import defaultdict, Counter
from itertools import combinations

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent / 'G4_集成_v1'
sys.path.insert(0, str(PARENT))
try:
    from core import Network
finally:
    sys.path.pop(0)

ROSTER, NOTICE = 'out/排班.csv', 'out/群通知.md'
WHEN = ('日期', '开始', '结束', '地点')
FIELDS = ('记者', *WHEN, '派单')
STATES = ('安排', '暂停', '待核')
STATS = (*STATES, '总数')


def initial(work):
    rows = csv.DictReader(io.StringIO(work[ROSTER]))
    if rows.fieldnames != ['选题号', *FIELDS]:
        raise ValueError("unrecognized roster")
    old, positions = {}, {}
    lines = work[NOTICE].splitlines()
    for i, row in enumerate(rows, 2):
        k = row.pop('选题号')
        if k in old or not k.isdecimal() or row['派单'] not in STATES:
            raise ValueError(k)
        old[k] = row
        positions[k] = {'排班': [i], '群通知': [
            j for j, s in enumerate(lines, 1) if re.search(r'(?<!\d)' + k + r'(?!\d)', s)]}
    if not old:
        raise ValueError("empty roster")
    return old, positions


def parse(source, raw, allowed):
    seq = int(re.fullmatch(r'agenda/(\d+)_\d{4}-\d{2}-\d{2}\.tsv', source)[1])
    rows = csv.reader(io.StringIO(raw), delimiter='\t')
    if not next(rows)[0].startswith('第%d次收件' % seq):
        raise ValueError(source)
    if next(rows) != ['会务编号','日期','开始','结束','场地','标题']:
        raise ValueError("unexpected schedule")
    records = defaultdict(list)
    for i, row in enumerate(rows, 3):
        code, date, start, end, room, _ = row
        if code in allowed:
            if not start < end or not date or not room:
                raise ValueError(row)
            records[code].append((dict(zip(WHEN, (date, start, end, room))), f'{source}:L{i}'))
    return seq, records


def anchors(old, positions):
    for k in old:
        for doc, lines in positions[k].items():
            for line in lines:
                # Notification has no machine-defined end-time requirement.
                for field in FIELDS:
                    if doc == '排班' or field != '结束':
                        yield (k, field), ('原稿/%s/L%d' % (doc, line), field + '/' + k)


def summary(rows):
    counts = Counter(v['派单'] for v in rows.values())
    return {s: counts[s] for s in STATES} | {'总数': len(rows)}


def resolve(old, origin, prior, current, source):
    """All IDs whose absence is established by a complete release are paused.
    Prior is the last unambiguous schedule for each needed ID, never a vote on status."""
    rows, refs, warnings = {}, {}, {}
    for k, base in old.items():
        matches = current.get(k, [])
        last, loc = prior[k]
        rows[k] = {'记者':base['记者'], **last, '派单':'安排' if len(matches)==1 else ('待核' if matches else '暂停')}
        refs[k] = {'记者':[origin[k]], '时地':[loc], '派单':[r[1] for r in matches] or [source+':整版未列']}
        if len(matches)>1:
            warnings[k] = ['同号多场']
    for a,b in combinations(old, 2):
        x,y=rows[a],rows[b]
        if x['记者']!=y['记者']: continue
        for m, ref1 in current.get(a,[]):
            for n, ref2 in current.get(b,[]):
                if m['日期']==n['日期'] and m['开始']<n['结束'] and n['开始']<m['结束']:
                    for k,other in [(a,b),(b,a)]:
                        rows[k]['派单']='待核'
                        warnings.setdefault(k,[]).append('同记者时间冲突 '+other)
                        refs[k]['派单']+= [ref1,ref2,origin[k],origin[other]]
    for k in refs:
        refs[k]['派单']=sorted(set(refs[k]['派单']))
    return rows,refs,warnings


def _refs(refs, k, f):
    return refs[k]['时地' if f in WHEN else f]


def _view(old, positions, rows, refs, warnings):
    records = {}
    for k,r in rows.items():
        records[k] = {'现值':r,'变动字段的原值':{f:old[k][f] for f in FIELDS if r[f]!=old[k][f]},
                      '依据':refs[k], '原稿编号行':positions[k]}
    return {'选题':records,'总计':summary(rows),'冲突':warnings}


def build(method,work,agendas,on_init=None,on_commit=None):
    """Return the common evidence view, a non-model trace and an optional G4 network."""
    if method not in ('I+','K','AB','ABC'):
        raise ValueError(method)
    old, positions=initial(work)
    origin={k:f"{ROSTER}:L{positions[k]['排班'][0]}" for k in old}
    sources=sorted(agendas, key=lambda s:int(s.split('/')[1].split('_')[0]))
    if not sources or len(sources)>8:
        raise ValueError("only the first handoff")
    for i,p in enumerate(sources,1):
        if int(p.split('/')[1].split('_')[0])!=i:
            raise ValueError("missing source")
    net=Network('T01',mode='AB') if method in ('AB','ABC') else None
    history=[]
    prior={k:({f:v[f] for f in WHEN}, origin[k]) for k,v in old.items()}
    if method=='K':
        # Reconstruct on demand from the latest complete file. Scan back only for gaps.
        source=sources[-1]
        _,cur=parse(source, agendas[source], old)
        unresolved=set(old)
        for path in reversed(sources):
            if not unresolved: break
            recs=cur if path==source else parse(path,agendas[path],unresolved)[1]
            for k, matches in recs.items():
                if len(matches)==1:
                    prior[k]=matches[0]
                    unresolved.discard(k)
            history.append(dict(read=path,missing=sorted(unresolved)))
        rows,refs,warnings=resolve(old,origin,prior,cur,source)
        return _view(old,positions,rows,refs,warnings), history, None

    values, stored = {}, {}
    for source in sources:
        seq, cur=parse(source,agendas[source],old)
        prior.update({k:entries[0] for k,entries in cur.items() if len(entries)==1})
        rows,refs,warnings=resolve(old,origin,prior,cur,source)
        if net:
            net.begin(source,seq)
            if seq==1:
                for parent,child in anchors(old,positions):
                    net.link(parent,child)
        edits=[]
        for k,row in rows.items():
            for f,value in row.items():
                node=(k,f)
                witnesses=_refs(refs,k,f)
                if net:
                    net.put(node,value,witnesses)
                    impacted=[z for z in net.children(node) if z[0].startswith('原稿/')]
                    for child in impacted:
                        net.put(child,value,witnesses,scope='拟交付值')
                else:
                    # Direct address computation, no dependency index or graph.
                    impacted=[]
                    if values.get(node)!=value:
                        for doc,lines in positions[k].items():
                            if doc=='群通知' and f=='结束': continue
                            impacted.extend(('原稿/%s/L%d'%(doc,j),f+'/'+k) for j in lines)
                        values[node]=value
                    stored[node]=witnesses
                if impacted:
                    edits.append([k,f,value,impacted])
        stats=summary(rows)
        if net:
            for state,val in stats.items():
                net.put(('总计',state),val,sorted({source,*origin.values(),
                        *(s for rec in refs.values() for s in rec['派单'])}))
            if seq==1 and on_init: on_init(net)
            if on_commit:on_commit(net,seq)
            net.commit()
        history.append(dict(source=source,changes=edits,conflicts=warnings,counts=stats))

    def lookup(k,f):
        return net.get((k,f)) if net else values[k,f]
    def cited(k,f):
        return net.record((k,f))['sources'] if net else stored[k,f]
    current={k:{f:lookup(k,f) for f in FIELDS} for k in old}
    refs={k:{z:cited(k,f) for z,f in [('记者','记者'),('时地','日期'),('派单','派单')]} for k in old}
    for k in old:
        for f in WHEN:
            if refs[k]['时地']!=cited(k,f):raise ValueError('nonuniform schedule')
    return _view(old, positions, current, refs, warnings),history,net
