"""Post-hoc scoring of locked extraction receipts. No fresh predictions or labels."""
from collections import Counter
from local12 import HERE, P11, fp, read, require, write
import trials12
import subject11
import score11

DOCS = trials12.DOCS
METHODS = ('old', 'dual')


def _receipts():
    """Replay both arms in offline mode. Keep the parent request and engine intact."""
    lock = read(HERE/'extract.lock.json')
    require(trials12.plan() == lock, 'request or code drift')
    client = lock['client']
    seen = set()
    result = {}
    for name in METHODS:
        rows = []
        costs = []
        by_doc = {k: [] for k in DOCS}
        for j in range(1, 4):
            predictions = {}
            cost = Counter()
            for k in DOCS:
                if name == 'dual':
                    folder = HERE/'live'/k/str(j)
                    item = trials12.one(k, j, False, 'live')
                else:
                    folder = subject11.step('old', k, j)
                    item = subject11.one('old', k, j, False)
                usage = item['usage']
                raw = read(folder/'try1/answer.json')['raw']
                audit = raw['audit']
                require(raw['model'] == client['name'] and audit['effort'] == client['effort']
                        and audit['binary_sha256'] == client['client']
                        and audit['per_call_ephemeral'] and audit['isolated_dynamic_tools']
                        and not any(audit[x] for x in ('tools_requested', 'inherited_sources',
                                   'base_instructions', 'developer_instructions')), 'different client')
                require(item['edges'] and not item['invalid'] and usage['events'] == 1
                        and usage['stop'] == 'stop' and not usage['retries']
                        and usage['thread'] not in seen, 'invalid or duplicate extraction')
                seen.add(usage['thread'])
                predictions[k] = item['edges']
                cost.update({f: usage[f] for f in ('input', 'output', 'reason', 'cached')})
                by_doc[k].append(usage['input'] + usage['output'])
            rows.append(predictions)
            costs.append(dict(cost, total=cost['input'] + cost['output']))
        result[name] = rows, costs, by_doc
    require(len(seen) == 18, 'incomplete experiment')
    return result


def _blind(checked):
    """Use the full pair key. The blind ID alone is insufficient for new pairs."""
    ratings = {}
    for mask, prefix in [('mask11', 'judgment'), ('mask_extra', 'extra')]:
        a, b = [read(P11/f'{prefix}_{who}.json') for who in 'AB']
        table = read(P11/(mask + '.json'))
        require(a.keys() == b.keys() == set().union(*(x['pairs'].keys() for x in table.values())),
                'missing blind vote')
        for k, doc in table.items():
            parts = subject11.source(k)
            for mark, (i, j) in doc['pairs'].items():
                p = (k, parts[i-1][0], parts[j-1][0])
                require(fp(p)[:9] == mark and p not in ratings and
                        all(q[mark][0] in score11.DEF and q[mark][1] for q in (a, b)), 'invalid vote')
                ratings[p] = a[mark][0] if a[mark][0] == b[mark][0] else '分歧'
    extra = {p: v for p, v in ratings.items() if p not in checked}
    previous = read(P11/'blind_result.json')['directions']
    require(len(ratings) == previous['n'] and len(extra) == previous['unseen']
            and dict(Counter(extra.values())) == previous['unseen_labels'], 'blind reference drift')
    return extra


def coverage(pairs, checked, extra):
    """Separate primary rejudgments, earlier supplemental votes and uncovered pairs."""
    pending = pairs - checked.keys()
    count = Counter(extra[p] for p in pending if p in extra)
    return dict(directions=len(pairs), checked=score11._counts(pairs, checked, score11.DEF),
                additional=dict(sorted(count.items())), covered=sum(count.values()),
                uncovered=score11.serial(pending - extra.keys()),
                rejected=score11.serial({p for p in pairs if checked.get(p) == '不成立'}),
                additional_rejected=score11.serial({p for p in pending if extra.get(p) == '不成立'}))


def _subset(sets, gold, k, *, events=False):
    # wrong3 uses the same original as wrong2, with a different evaluation time.
    def scope(items):
        return {p for p in items if p[0] == k or (events and k == 'wrong2' and p[0] == 'wrong3')}
    return score11._stability([scope(s) for s in sets], scope(gold))


def _summarize(name, data, extra):
    rows, costs, by_doc = data
    predictions = [score11._predict(x) for x in rows]
    runs = [p[0]['reviewable'] for p in predictions]
    semantic = [p[0]['semantic'] for p in predictions]
    alerts = [p[1] for p in predictions]
    gold, _, _, checked, impacts, actual, _ = score11._reference()
    rounds = [score11.score(row) for row in rows]
    stability = score11.stability(rows)
    total = sum(x['total'] for x in costs)
    if name == 'old':
        require(dict(cost=costs, total=total, rounds=rounds, stability=stability)
                == read(P11/'compare_result.json')['old'], 'parent calibration')
    per_round = []
    for review, raw, sc in zip(runs, semantic, rounds):
        lane = sc['lanes']['reviewable']
        counts = coverage(review, checked, extra)
        require(counts['checked'] == lane['checked'] and len(raw) == sc['lanes']['semantic']['directions'],
                'stage mismatch')
        per_round.append(dict(confirmed=lane['confirmed_ref'], distant=lane['distant_ref'],
                              semantic=sc['lanes']['semantic']['confirmed_ref'], reviewable=counts,
                              events=sc['events'], missed_ref=lane['missed_ref']))
    stable = set.intersection(*runs)
    union = set.union(*runs)
    documents = {}
    for k in DOCS:
        s = [set(p for p in run if p[0] == k) for run in runs]
        documents[k] = dict(cost=by_doc[k], total=sum(by_doc[k]),
                            reviewable=_subset(runs, gold, k), semantic=_subset(semantic, gold, k),
                            events=_subset(alerts, actual, k, events=True),
                            rejected_each=[sum(checked.get(p) == '不成立' for p in run) for run in s],
                            stable=coverage(set.intersection(*s), checked, extra),
                            union=coverage(set.union(*s), checked, extra))
    summary = dict(cost=costs, total=total, rounds=per_round, by_doc=documents,
                   stability=stability, stable=coverage(stable, checked, extra),
                   union=coverage(union, checked, extra),
                   stable_events=score11._counts(set.intersection(*alerts), impacts, score11.EVENTS),
                   union_events=score11._counts(set.union(*alerts), impacts, score11.EVENTS))
    return summary, dict(reviewable=runs, semantic=semantic, events=alerts)


def changes(old, dual):
    """Inputs are *failure* sets per round. Absence in one round is not a full repair."""
    require(len(old) == len(dual) == 3, 'expected three independent rounds')
    old_all, new_all = set.intersection(*old), set.intersection(*dual)
    old_any, new_any = set.union(*old), set.union(*dual)
    entries = []
    for p in sorted(old_any | new_any):
        entries.append(dict(key=list(p), old=[i for i, s in enumerate(old, 1) if p in s],
                            dual=[i for i, s in enumerate(dual, 1) if p in s]))
    return dict(old_all=score11.serial(old_all), dual_all=score11.serial(new_all),
                fixed_every_round=score11.serial(old_all - new_any),
                fixed_some_rounds=score11.serial((old_all & new_any) - new_all),
                persistent=score11.serial(old_all & new_all),
                newly_stable=score11.serial(new_all - old_all),
                new_in_any_round=score11.serial(new_any - old_any), failure_rounds=entries)


def _comparison(a, b, extra):
    gold, _, _, checked, _, actual, _ = score11._reference()
    rejected = {p for p, v in checked.items() if v == '不成立'}
    supplemental = {p for p, v in extra.items() if v == '不成立'}
    out = {}
    for name, stage, universe, omission in [
            ('legacy_false', 'reviewable', rejected, False),
            ('first_reference_miss', 'reviewable', gold, True),
            ('impacted_miss', 'events', actual, True),
            ('additional_false', 'reviewable', supplemental, False)]:
        def failures(method):
            return [universe - run if omission else universe & run for run in method[stage]]
        out[name] = changes(failures(a), failures(b))
        if stage == 'reviewable':
            for item in out[name]['failure_rounds']:
                p = tuple(item['key'])
                item['semantic_present'] = {key: [i for i, s in enumerate(method['semantic'], 1) if p in s]
                                            for key, method in [('old', a), ('dual', b)]}
    for stage, ref in [('reviewable', gold), ('events', actual)]:
        before = set.intersection(*a[stage]) & ref
        after = set.intersection(*b[stage]) & ref
        out[stage] = dict(stable_gain=score11.serial(after-before),
                          stable_loss=score11.serial(before-after))
    return out


def report():
    data = _receipts()
    checked = score11._reference()[3]
    extra = _blind(checked)
    old, a = _summarize('old', data['old'], extra)
    dual, b = _summarize('dual', data['dual'], extra)
    prior = read(P11/'blind_result.json')['directions']['per_run']['old']
    require(prior == [v['reviewable']['additional'] for v in old['rounds']], 'blind calibration')
    contrast = _comparison(a, b, extra)
    measure = dual['stability']
    tests = dict(stable_hits=measure['lanes']['reviewable']['confirmed_all'] >= 58,
                 stable_events=measure['events']['confirmed_all'] >= 39,
                 stable_false=len(contrast['legacy_false']['dual_all']) < 3,
                 never_found=len(contrast['first_reference_miss']['dual_all']) < 3,
                 tokens=dual['total'] <= 23117)
    return dict(old=old, dual=dual, changes=contrast, tests=tests, numeric_pass=all(tests.values()),
                saved=old['total']-dual['total'], saved_percent=round(100*(1-dual['total']/old['total']), 2),
                legacy_unjudged_union_change=dual['union']['checked']['未判']-old['union']['checked']['未判'],
                scope='三份开发稿，各三轮，统一使用 rc11 评分和 rc10 图规则。先前补判单列，未补判不推为错误或正确。')


if __name__ == '__main__':
    result = report()
    write(HERE/'dual_result.json', result)
    print(result['tests'], result['saved'])
