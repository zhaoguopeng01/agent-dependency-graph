"""Unprivileged, single-draft, single-observation review prompts. Standard library only."""
from collections import Counter, defaultdict
from itertools import permutations
from unicodedata import normalize

CAP = 5


def _atoms(text):
    """Within-run Han bigrams and other alphabetic words. Skip numerals and punctuation."""
    stream = normalize('NFKC', text).casefold()
    result = defaultdict(set)
    start = 0
    while start < len(stream):
        if not stream[start].isalpha():
            start += 1
            continue
        han = '\u3400' <= stream[start] <= '\u9fff'
        end = start + 1
        while (end < len(stream) and stream[end].isalpha() and
               han == ('\u3400' <= stream[end] <= '\u9fff')):
            end += 1
        width = 2 if han else end-start
        for i in range(start, end-width+1):
            left = stream[i-1] if i > start else ''
            right = stream[i+width] if i+width < end else ''
            result[stream[i:i+width]].add((left, right))
        start = end
    return dict(result)


def _shift(context, other):
    # Both immediate modifiers differ. Missing boundaries prove no distinction.
    return bool(context and other and all(l and r and u and v and l != u and r != v
                                         for l, r in context for u, v in other))


def _ranks(parts, edges):
    loc, words, context = {}, {}, {}
    df = Counter()
    for i, (k, text, new) in enumerate(parts):
        if not (type(k) is str and k.strip() and k not in loc and type(text) is str
                and text.strip() and type(new) is bool):
            raise ValueError('invalid segment')
        loc[k] = i
        context[k] = _atoms(text)
        words[k] = set(context[k])
        df.update(words[k])
    inside, active = set(), set()
    incoming, outgoing = defaultdict(set), defaultdict(set)
    for e in edges:
        a, b = e['src'], e['dst']
        if (a not in loc or b not in loc or a == b or (a,b) in inside or
                e['tier'] not in ('priority','review','context') or e['can_authorize'] is not False):
            raise ValueError('invalid edge')
        inside.add((a,b))
        if e['tier'] != 'context':
            active.add((a,b))
            incoming[b].add(a)
            outgoing[a].add(b)
    covered = {k:set().union(*(words[p] for p in incoming[k])) for k in loc}
    def weight(atoms):
        return sum(1/df[w] for w in sorted(atoms))
    def common(a,b):
        return words[a] & words[b]
    def similarity(a,b):
        return weight(common(a,b))/(weight(words[a] | words[b]) or 1)
    sim = {(a,b):similarity(a,b) for a,b in permutations(loc,2)}
    best = {a:max((sim[a,b] for b in loc if a!=b),default=0) for a in loc}
    risk, extra = [], []
    for a,b in permutations(loc,2):
        shared = common(a,b)
        tie = (loc[a]<loc[b], -abs(loc[a]-loc[b]), -loc[b], -loc[a])
        paths = len(outgoing[a] & incoming[b])
        siblings = len(incoming[a] & incoming[b]) + len(outgoing[a] & outgoing[b])
        if (a,b) in active:
            shifts = {w for w in shared if _shift(context[a][w],context[b][w])}
            contrast = min(best[a],best[b])-sim[a,b]
            collision = weight(shifts)/(weight(shared) or 1)
            backup = paths + siblings
            risk.append((a,b,{
                '同形片段两侧修饰不同，核实指向对象':(collision,contrast,weight(shifts),tie) if shifts else (),
                '两端各有更相似对象，核实选择':(contrast,-sim[a,b],-backup,tie) if contrast>0 else (),
                '直接文本或共同邻接线索较少，核查依据':(-sim[a,b],-backup,tie)}))
        elif (a,b) not in inside:
            unmatched = weight(shared - covered[b])
            if unmatched or paths:
                extra.append((a,b,{
                    '复核现有前提未覆盖的共同表述':(unmatched,paths,sim[a,b],tie) if unmatched else (),
                    '存在两步路径，核查是否也有直接限定':(paths,unmatched,sim[a,b],tie) if paths else ()}))
    return risk,extra


def _pick(items, lane, budget):
    if not items or not budget:
        return []
    queues = {name: sorted((row for row in items if row[2][name]),
                           key=lambda row:row[2][name]) for name in items[0][2]}
    seen = set()
    while True:
        before = len(seen)
        for name, queue in queues.items():
            while queue and queue[-1][:2] in seen:
                queue.pop()
            if not queue:
                continue
            a,b,_ = queue.pop()
            seen.add((a,b))
            yield dict(src=a,dst=b,lane=lane,basis=name,can_authorize=False)
            if len(seen)==budget:
                return
        if len(seen)==before:
            return


def screen(parts, edges, *, budget=CAP, graph_only=False):
    """Take one frozen graph with its own ordered text. Never insert or suppress edges."""
    if type(budget) is not int or not 0 <= budget <= CAP or type(graph_only) is not bool:
        raise ValueError('invalid budget or mode')
    risk,extra = _ranks(parts,edges)
    quota = 0 if graph_only else budget//2
    proposals = list(_pick(extra,'extra',quota))
    return [*_pick(risk,'risk',budget-len(proposals)), *proposals]
