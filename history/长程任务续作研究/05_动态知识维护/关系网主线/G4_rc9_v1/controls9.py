"""G4-rc9 experiment controls. generic() reads only its supplied task snapshot.
check() is an evaluation-only consumer of sealed historical evidence.
No model calls, writes, or path to evaluation labels from the retrieval method.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import math
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / 'G4_rc8_S240422ed_v1'
E = ROOT / 'G4_rc8_环境补查_v1'
sys.path[:0] = [str(S), str(ROOT / 'G4_rc8_v1')]
from codec8 import tokens


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def words(s):
    # Unicode alphanumerics. Han bigrams avoid requiring a dictionary.
    for w in re.findall(r'[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+', s.casefold()):
        if '\u3400' <= w[0] <= '\u9fff' and len(w) > 1:
            yield from (w[i:i+2] for i in range(len(w)-1))
        else:
            yield w


def bm25(docs, query):
    """Same two-field scoring parameters as Shelf, without entity rules."""
    q = set(words(query))
    total = Counter()
    for field, weight in (('title', 0.8), ('body', 0.2)):
        fields = {k: Counter(words(v[field])) for k, v in docs.items()}
        sizes = {k: sum(v.values()) for k, v in fields.items()}
        mean = sum(sizes.values()) / max(1, len(sizes))
        if not mean:
            continue
        df = Counter(term for v in fields.values() for term in v if term in q)
        scores = Counter()
        for k, v in fields.items():
            for term, freq in v.items():
                if term not in q:
                    continue
                idf = math.log(1 + (len(fields)-df[term]+0.5)/(df[term]+0.5))
                scores[k] += idf*2.2*freq/(freq + 1.2*(0.25+0.75*sizes[k]/mean))
        peak = max(scores.values(), default=1)
        for k, val in scores.items():
            total[k] += weight*val/peak
    return total


def generic(z, limit=16384):
    """Retrieval baseline with the caller's unmodified Desk and tool rights."""
    require(type(limit) is int and limit > 0, 'invalid budget')
    require(all(d['utc'][:10] <= z.day for d in z.db.values()), 'future source')
    require(all(re.fullmatch(r'T[1-9]\d*', k) and int(k[1:]) < z.t for k in z.history),
            'future history')
    prefix = ('当班新增目录（旧目录见 INDEX）\n'+z.index+'\n本组前稿\n'
              + z.work(max(0,limit-tokens(z.index)-128))
              + '\n原件（节选给出物理行号，可继续查阅）\n')
    require(tokens(prefix) <= limit, 'directory or minimum handoff exceeds budget')
    scores = bm25(z.db, z.words)
    order = sorted(z.db, key=lambda k: (z.db[k]['utc'], k), reverse=True)
    order.sort(key=lambda k: (k not in z.now, -scores[k]))
    query = set(words(z.words))
    chosen = {}
    left = limit-tokens(prefix)
    for k in order:
        if left < 8:
            break
        body = z.db[k]['body']
        if not re.search(r'[^\W_]',body):
            continue
        size = tokens(z.s.render(k))+2
        if size <= left:
            chosen[k] = None
            left -= size
            continue
        # Long articles contribute matching lines with one adjacent line of context.
        lines = body.splitlines()
        hits = sorted(((len(query.intersection(words(line))), n)
                       for n, line in enumerate(lines, 1)), key=lambda r: -r[0])
        selected = set()
        space = left - tokens('〔节选〕'+z.s.render(k,[]))-2
        for score, n in hits:
            if score == 0 or space < 4:
                break
            for j in (n,n-1,n+1):
                if j in selected or not 1 <= j <= len(lines) or not re.search(r'[^\W_]',lines[j-1]):
                    continue
                size = tokens(f'\n{j}|'+lines[j-1])
                if size <= space:
                    selected.add(j)
                    space -= size
        if selected:
            span = sorted(selected)
            size = tokens(z.render({k:span}))+2
            if size <= left:
                chosen[k] = span
                left -= size
    packet = prefix+z.render(chosen)
    require(tokens(packet) <= limit, 'rendered packet over budget')
    return dict(packet=packet, shown=chosen)


def controls(rows, target='G'):
    """rows: {arm:{work:[...], V,A,F, harm, cost}}. Quality counts, not inference."""
    g = rows[target]
    criteria = ('V','A','F')
    for arm, r in rows.items():
        require(r['work'] == g['work'] and r['work'] and len(set(r['work'])) == len(r['work']),
                'unmatched or duplicated work')
        for p in (*criteria,'harm','cost'):
            require(type(r[p]) is int and r[p] >= 0, 'unknown or invalid outcome '+p)
        require(r['cost'] > 0 and r['V'] <= len(r['work']) and r['A'] <= len(r['work'])
                and r['F'] <= 1, 'invalid denominators')
    sets = {}
    for policy in ('equal', 'at_least'):
        choices = {m:r['cost'] for m,r in rows.items()
                   if m != target and not r['harm'] and
                   all((r[k] == g[k] if policy=='equal' else r[k] >= g[k]) for k in criteria)}
        best = min(choices.values(), default=None)
        sets[policy] = dict(eligible=choices, best=[m for m in choices if choices[m]==best],
                            savings=round(1-g['cost']/best,6) if best else None,
                            no_harm_and_20pct=bool(best and not g['harm'] and g['cost']*5 <= 4*best))
    def dominates(x, y):
        a, b = rows[x], rows[y]
        qa = [a[f] for f in criteria]+[-a['harm'],-a['cost']]
        qb = [b[f] for f in criteria]+[-b['harm'],-b['cost']]
        return qa != qb and all(i >= j for i,j in zip(qa,qb))
    sets['frontier'] = sorted(x for x in rows if not any(dominates(y,x) for y in rows))
    return sets


def call_identity(t, role, request_hash, visible_hash, *, arm, replicate, mode='independent'):
    """A paired reuse key is never a second independent draw."""
    require(mode in ('independent','paired') and arm and replicate and request_hash and visible_hash,
            'incomplete call identity')
    scope = [t,role,request_hash,visible_hash,mode,replicate]
    if mode == 'independent':
        scope.append(arm)
    return sha256(json.dumps(scope, ensure_ascii=False, separators=(',',':')).encode()).hexdigest()


def gate(*, stages, proven_continuity, duties, reused, partial, protected, independent_review,
         archive, window, demands, shortcut):
    """Input comes from independent source review before seeing method outcomes.
    Each duty is (stage, reason, prior_insufficient, silent_change, source_locator).
    reused maps evidence identities to distinct subsequent delivery stages.
    """
    require(type(window) is int and window>0 and type(archive) is int and archive>=0, 'length')
    require(type(stages) is int and stages>=1, 'stages')
    require(all(type(t) is int and 1<t<=stages and why and link and
                type(prior) is bool and type(silent) is bool
                for t,why,prior,silent,link in duties), 'unverified obligation')
    require(all(k and all(type(t) is int and 1<t<=stages for t in vals)
                for k,vals in reused.items()), 'invalid reuse')
    require(demands and all(isinstance(v,str) and v.strip() for v in demands),'invalid demand')
    require(type(shortcut) is bool or shortcut is None, 'unverified shortcut flag')
    distinct = len({x[0] for x in duties})>=2 and len({x[1] for x in duties})>=2
    repeat = any(len(set(seq))>=2 for seq in reused.values())
    prior = any(x[2] for x in duties)
    silent = any(x[2] and x[3] for x in duties)
    base = all((stages>=4, proven_continuity is True, distinct, repeat, prior,
                partial is True, protected is True, independent_review is True))
    return dict(history_development=base, recurring_use=repeat, history_beyond_prior=prior,
                unseen_downstream=silent, multiple_commissions=len(set(demands))>=2,
                exceeds_reference_window=archive>window, sampled_shortcut=shortcut,
                natural_propagation=base and silent,
                multi_task_reuse=base and len(set(demands))>=2,
                difficult_long_archive=base and archive>window and shortcut is False)


def read(f):
    return json.loads(f.read_text(encoding='utf-8'))


def seal(root):
    lines = (root/'SHA256SUMS').read_text().splitlines()
    checked = set()
    for line in lines:
        digest, filename = line.split('  ', 1)
        f = (root/filename).resolve()
        require(f.is_relative_to(root) and f not in checked and
                sha256(f.read_bytes()).hexdigest() == digest, 'seal '+filename)
        checked.add(f)
    return len(checked)


def environment(window, visible, task):
    evidence = read(E/'档案核对.json')
    screen = read(E/'可得性与读量.json')['periods']
    logs = read(E/'training/measure.json')
    quantity = evidence['windows'][-1]['tokens']
    require(quantity==sum(tokens(x['body']) for x in visible.values()),'S body accounting')
    example = evidence['examples']['4']
    require(sum(tokens(visible[i]['body']) for i in example['ids'])==example['body_tokens'],
            'two-document example')
    dayend = read(E/'training/dayend/index.json')['records']
    require(len(logs)==len(dayend)==len(screen) and
            all(x['day']==d['day'] and x['chron']==d['issue_sha'] and y['B_utc_end']==d['end_sha']
                for x,d,y in zip(logs,dayend,screen)), 'BLOOM issue and day-end chronology')
    # Manual eligibility judgments from E/00_准入把关 and E/01_档案与查证成本.
    # Recheck the explicit repeated references. Do not treat an arbitrary mention as use.
    reuse = [r['stage'] for r in evidence['windows'] if r['stage']>3 and
             '36298' in r['direct_number_hits']]
    require(reuse==[4,5,6] and all(any('36298' in visible[k]['body'] for k in
                                     screen[t-1]['A_arrival']) for t in reuse),'reference audit')
    eligible = gate(stages=len(screen), proven_continuity=True, independent_review=True,
                    duties=[(3,'首夜筛查警示',False,False,'36273、36297、36303'),
                            (6,'跨期测量接续',True,False,'36328、36402')],
                    reused={'36298':reuse}, partial=True, protected=True, demands=[task],
                    archive=quantity, window=window, shortcut=True)
    bsize = logs[-1]['total']['tokens']
    ordinary = gate(stages=len(logs), proven_continuity=True, independent_review=True,
                    duties=[], reused={}, partial=True, protected=True, demands=['训练接续'],
                    archive=bsize, window=window, shortcut=True)
    return dict(reference_window=window,
                S=dict(review='E/01_档案与查证成本.md', prior='公开可比稿，非内部累积稿',
                       body=quantity, example=example, reuse_36298=reuse, gate=eligible),
                BLOOM=dict(review='E/training/调查说明.md', log=bsize,
                           four_files_example=screen[-1]['B_latest_four_example'],gate=ordinary))


def check():
    from paged_s import cover, history, sources, fp, tr
    seals = {folder.name:seal(folder) for folder in (S,E)}
    legacy = read(S/'method/results.json')
    actual, physical = {}, set()
    sessions, shared, cumulative = [], Counter(), Counter()
    summary = {arm:dict(work=[],V=0,A=0,F=None,harm=0,cost=0) for arm in 'RHG'}
    task = read(S/'archive/brief.json')['task']
    old = dict(table={}, rules={})
    for t in range(1,7):
        tag = f'T{t}'
        folder = S/'runs'/tag
        judge = S/f'judge/B{(t+1)//2}'
        require(read(judge/'decision.json')['ok'] is True,'unsettled scoring')
        ratings = read(judge/'comparison.json')[tag]
        data, hand, calls = {}, {}, {}
        day = sources(t)
        for arm in 'RHG':
            base = folder/arm
            score = ratings[arm]
            r = read(base/'result.json')
            data[arm],hand[arm] = read(base/'state.json'),read(base/'handoff.json')
            require(r['arm']==arm and r['stage']==t and hand[arm]['task']==task and
                    hand[arm]['through']==day[2] and
                    tokens(hand[arm]['active'])==score['initial']<=16384, 'input drift')
            require({f.name:sha256(f.read_bytes()).hexdigest() for f in
                     (base/'files').glob('*.md')}==r['delivered'], 'delivery digest')
            calls[arm] = [item['key'] for item in r['model']]
            for item in r['model']:
                key = item['key']
                store = folder/'calls'/key
                visibility = read(store/'visibility.json')
                usage = read(store/'usage.json')
                request = read(store/'request.json')
                require(visibility['role']==item['role'] and
                        tr.bridge.sha(tr.bridge.fmt(request))==visibility['request']==usage['request_sha256']
                        and key==fp([t,visibility['role'],visibility['request'],visibility['visible']])
                        and all(item[k]==v for k,v in usage.items()),'request/usage identity')
                require(actual.setdefault(key,item)==item,'same receipt changed')
                if item['role']=='write' and key==next(x['key'] for x in r['model'] if x['role']=='write'):
                    require(request['messages'][0]['content']==hand[arm]['opening'],'wrong writer input')
                cumulative[arm+'_'+item['role']] += item['input']+item['output']
            spent = sum(x['input']+x['output'] for x in r['model'])
            require(spent==r['spend']==score['cost'] and r['status']==score['status'],'expense')
            row = summary[arm]
            row['cost'] += spent
            row['work'].append(tag)
            for k in ('V','A'):
                require(score[k]['stage']==tag,'wrong period')
                row[k] += int(score[k]['pass'])
                row['harm'] += len(score[k]['harm'])
            if t==6:
                row['F'] = int(score['A']['F'])
        physical.update(i.parent.name for i in (folder/'calls').glob('*/usage.json'))
        common = set(calls['H']) & set(calls['G'])
        shared.update(actual[k]['role'] for k in common)
        g = data['G']
        review = hand['G']['review']
        prior_active = {k:sorted({v for group in rules for v in group})
                        for k,rules in old['rules'].items() if rules and old['table'][k]['state']=='valid'}
        affected = sorted(k for k,support in prior_active.items()
                          if any(g['changes'].get(p)=='核查' for p in support))
        extra = set(review['via_graph']) - set(review['prior_scan'])
        require(extra==set(review['extra']),'extra line count')
        # Neutral fixed-history packet feasibility. No answers or future grading read by generic().
        desk = cover(t,*day,history(t,'G'),task)[1]
        base = generic(desk)
        require(set(base['shown'])<=desk.db.keys() and
                base['packet'].endswith(desk.render(base['shown'])),'incorrect raw source display')
        require(all(k in base['packet'] for k in day[1]),'new index')
        full = tokens(desk.render(dict.fromkeys(desk.db)))
        require(full==legacy['actual'][str(t)]['full_rendered'],'all-source budget')
        opened = bool(hand['G']['opening'] and hand['H']['opening'])
        sessions.append(dict(t=t, full_rendered=full, generic_fixed_G_history=dict(
                             packet_tokens=tokens(base['packet']), sources=len(base['shown']),
                             digest=sha256(base['packet'].encode()).hexdigest()),
                             active_prior_supported=len(prior_active), changed_parent=affected,
                             graph_lines=len(review['via_graph']), extra_lines=len(extra),
                             identical_calls=calls['H']==calls['G'],
                             same_ledger=g['table']==data['H']['table'],
                             same_packet=(hand['G']['opening']==hand['H']['opening']) if opened else None,
                             same_submission=(read(folder/'G/result.json')['delivered']==
                                              read(folder/'H/result.json')['delivered']) if opened else None))
        old = g
    require(set(actual)==physical and len({x['thread'] for x in actual.values()})==len(actual),
            'receipt inventory')
    paid = sum(c['input']+c['output'] for c in actual.values())
    equivalent = sum(m['cost'] for m in summary.values())
    require(paid==legacy['paid']['total'] and equivalent==legacy['independent'],'all costs')
    windows = {r['window'] for r in actual.values()}
    require(len(windows)==1,'window mismatch')
    window = windows.pop()
    comparison = controls(summary)
    require(comparison['equal']['eligible']==legacy['equal_counts_controls'],'legacy denominator')
    return dict(seals=seals, historical_development_projects=1, trajectories=summary,
                costs_by_role=dict(cumulative), comparison=comparison, periods=sessions,
                receipts=dict(physical=len(physical), shared_HG=dict(shared), paid=paid,
                              independent_equivalent=equivalent, peak_input=max(x['input'] for x in actual.values()),
                              peak_total=max(x['input']+x['output'] for x in actual.values()),
                              distinct_HG_trajectories=1 if all(row['identical_calls'] for row in sessions) else None),
                admission=environment(window,desk.db,task),
                limits='旧实验重计及同前稿通用选材。新包没有送写，不推算质量、节费率或统计显著性。')


if __name__=='__main__':
    print(json.dumps(check(), ensure_ascii=False, indent=2))
