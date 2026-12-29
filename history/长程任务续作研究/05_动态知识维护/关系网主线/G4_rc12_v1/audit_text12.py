"""Replay sealed inputs. This audit never starts the extraction client.
Old judgments and reference directions are read only after predictions.
"""
from collections import Counter
from local12 import HERE, P11, fp, read, require, write
from text12 import Text12, suggest as suggest12
from network11 import Network11, candidate_receipt
from disagreement11 import states
from subject11 import DOCS, source
from structure11 import suggest
import score11

METHODS = ('old','new','focus')
LIMIT = 65536

def _pair(e):
    return e['src'], e['dst']

def _replay(method, sources, votes):
    base, candidate = Network11(), Text12()
    changes, conflicts, diffs, observations = [], [], [], []
    last, previous_version, sizes = {}, {}, []
    three = method == 'typed'
    for round_id in range(1,4):
        at = f'{round_id:02d}'
        base.g.advance(at, [], {}, {})
        candidate.g.advance(at, [], {}, {})
        size = 0
        for doc in DOCS:
            parts = sources[doc]
            receipts = [votes[m,round_id,doc] for m in (METHODS if three else [method])]
            args = (doc, at, parts, receipts)
            old = base.extract(*args, threshold=2 if three else 1)
            new = candidate.extract(*args, threshold=2 if three else 1)
            before, after = states(old), states(new)
            require(old['diagnostic']['disputed'] == new['diagnostic']['disputed'], 'changed tally')
            require(all(not e['can_authorize'] for e in new['edges']), 'candidate authorized')
            size += len(before)
            left, right = [{_pair(e):e for e in result['edges']} for result in (old,new)]
            for pair in sorted(left.keys() | right.keys()):
                if left.get(pair) != right.get(pair):
                    diffs.append(dict(doc=doc, round=round_id, pair=list(pair),
                                      before=left.get(pair), after=right.get(pair)))
            index = candidate.discrepancy_read(doc,LIMIT)
            require(not index['over'] and not index['can_authorize'], 'issue index unavailable')
            queue = {(i['kind'],i['reason'],*_pair(i)):i for i in index['items']}
            require(len(queue) == index['count'], 'duplicate unresolved items')
            if doc in last:
                for pair in sorted(last[doc].keys() | before.keys()):
                    was, current = last[doc].get(pair), before.get(pair)
                    if was == current:
                        continue
                    item = queue['drift','state changed',*pair]
                    require(item['changes'][-1] == [previous_version[doc],new['version'],was,current],
                            'missing state transition')
                    changes.append(dict(doc=doc, round=round_id, pair=list(pair), was=was,
                                        current=current, ticket=item['ticket']))
            last[doc], previous_version[doc] = before, new['version']
            legacy = {_pair(i) for i in base.discrepancy_read(doc,LIMIT)['items']}
            for d in old['diagnostic']['disputed']:
                pair, reason = _pair(d), d.get('reason','below threshold')
                issue = queue['panel',reason,*pair]
                event = issue['changes'][-1]
                require(event['observation'] == round_id and
                        sorted(x[1] for x in event['ballots']) == sorted(r['stamp'] for r in receipts)
                        and event['votes'] == d.get('votes',{}), 'incomplete ballot history')
                if reason == 'type conflict':
                    # Resolve just this item on an isolated cold copy. No decision
                    # or state change is fed back to either replay.
                    probe = Text12.restore(candidate.checkpoint())
                    probe.record_review(doc,issue['ticket'],'offline-test','check ticket isolation')
                    remain = {i['ticket'] for i in probe.discrepancy_read(doc,LIMIT)['items']}
                    require(remain == {i['ticket'] for i in index['items']} - {issue['ticket']},
                            'another item closed')
                    conflicts.append(dict(doc=doc, round=round_id, pair=list(pair),
                        votes=d['votes'], legacy_same_direction=pair in legacy,
                        ticket=issue['ticket'], reviewed_on_copy=True))
            observations.append(dict(doc=doc, round=round_id, method=method,
                old=old, new=new, reviewable=after, index_only_tokens=index['needed']))
        sizes.append(size)
        snapshot = candidate.checkpoint()
        candidate = Text12.restore(snapshot)
        require(snapshot == candidate.checkpoint(), 'restart drift')
    indexes = [candidate.discrepancy_read(doc,LIMIT) for doc in DOCS]
    counts = Counter(i['reason'] for idx in indexes for i in idx['items'])
    return dict(changes=changes, conflicts=conflicts, diffs=diffs, legacy_sizes=sizes,
                counts=dict(counts), final_index_tokens=sum(idx['needed'] for idx in indexes)), observations

def _labels():
    gold, _, _, previous, _, _, _ = score11._reference()
    extra = {}
    for stem in ('judgment','extra'):
        a,b = [read(P11 / f'{stem}_{s}.json') for s in ('A','B')]
        require(a.keys() == b.keys(), 'incomplete blind pair')
        for uid in a:
            extra[uid] = a[uid][0] if a[uid][0] == b[uid][0] else '分歧'
    return gold, previous, extra

def _scope(sources, predictions, controls):
    gold, previous, extra = _labels()
    baseline, records, removed = {}, {}, []
    for name, parts in sources.items():
        original = controls[name][0]
        current = controls[name][1]
        sections = current['diagnostic']['sections']
        records[name] = sections
        positions = {k:i for i,(k,_,_) in enumerate(parts)}
        heads = {x['heading']:x for x in sections}
        prior_structure = suggest(parts)
        kept = {_pair(e) for e in suggest12(parts)}
        require(kept <= {_pair(e) for e in prior_structure}, 'new structural edge')
        for e in prior_structure:
            a,b = _pair(e)
            if (a,b) in kept:
                continue
            require(e['kind'] == '范围' and a in heads, 'unrelated structural loss')
            k = (name,a,b)
            uid = fp(k)[:9]
            scope = heads[a]
            require(scope['start'] <= positions[b] < scope['stop'] and not scope['can_authorize'],
                    'scope not retained')
            removed.append(dict(doc=name, src=a, dst=b, reference=k in gold,
                                prior=previous.get(k), extra=extra.get(uid)))
            if k in previous or extra.get(uid) != '不成立':
                continue
            old = {_pair(e) for e in original['diagnostic']['suggestions']}
            active = {_pair(e) for e in current['edges'] + current['diagnostic']['suggestions']}
            require((a,b) in old and (a,b) not in active, 'broadcast survived')
            baseline[k] = dict(doc=name, src=a, dst=b, blind_id=uid, heading=scope['heading'],
                               index=positions[b], scoped=True, broadcast=False)
    require(len(baseline) == 19, 'unexpected broadcast denominator')
    residual, structural = set(), set()
    for item in predictions:
        name, out = item['doc'], item['new']
        candidates = {(name,*_pair(e)) for e in out['diagnostic']['suggestions']}
        edges = {(name,*_pair(e)) for e in out['edges']}
        require(not ((edges | candidates) & baseline.keys()), 'known invalid heading reintroduced')
        require(out['diagnostic']['sections'] == records[name], 'panel influenced scope')
        heads = {s['heading'] for s in records[name]}
        for e in out['edges']:
            key = name,*_pair(e)
            if e['src'] not in heads or key in previous or extra.get(fp(key)[:9]) != '不成立':
                continue
            require('semantic' in e['reason'], 'new rule-only false direction')
            residual.add((item['method'], item['round'], *key))
        for e in item['old']['diagnostic']['suggestions']:
            key = name,*_pair(e)
            if key in gold and key not in candidates | edges:
                structural.add((item['method'],item['round'],*key))
    return dict(records=records, denied_broadcast=list(baseline.values()),
                original_count=len(baseline), remaining=0, retained_in_scope=len(baseline),
                structural_only_removed=len(removed),
                structural_only_lost_reference=[x for x in removed if x['reference']],
                extra_denied_semantic_occurrences=[list(x) for x in sorted(residual)],
                extra_denied_semantic_pairs=len({x[2:] for x in residual}),
                reference_lost_suggestions=[list(x) for x in sorted(structural)])

def report():
    sources = {k:source(k) for k in DOCS}
    votes = {}
    for m in METHODS:
        for j in range(1,4):
            for k in DOCS:
                obj = read(P11/'runs'/m/k/str(j)/'checked.json')
                require((obj['doc'],obj['method'],obj['round']) == (k,m,j) and not obj['invalid'],
                        'bad sealed extraction')
                votes[m,j,k] = candidate_receipt(sources[k],obj['edges'],m)
    replay, predictions = {}, []
    for method in (*METHODS, 'typed'):
        summary, records = _replay(method,sources,votes)
        replay[method] = summary
        predictions.extend(records)
    # Independent zero-semantic control: account for rule-only changes even
    # if every archived method already named the same direction.
    controls, losses = {}, []
    for name,p in sources.items():
        values = []
        for cls in (Network11, Text12):
            n = cls()
            n.g.advance('01',[],{},{})
            values.append(n.extract(name,'01',p,[candidate_receipt(p,[],'empty')]))
        controls[name] = values
        a,b = [{_pair(e):e for e in x['edges']} for x in values]
        for pair in sorted(a.keys() | b.keys()):
            if a.get(pair) != b.get(pair):
                losses.append(dict(doc=name, pair=list(pair), before=a.get(pair), after=b.get(pair)))
    scope = _scope(sources, predictions, controls)
    gold, _, _, _, _, actual, _ = score11._reference()
    for x in losses:
        key = x['doc'], *x['pair']
        x.update(reference=key in gold, known_impact=key in actual)
    changes, conflicts = replay['old']['changes'], replay['typed']['conflicts']
    categories = Counter('add' if x['was'] is None else 'drop' if x['current'] is None
                         else 'retag' for x in changes)
    missing = sum(not x['legacy_same_direction'] for x in conflicts)
    require(categories == {'add':26,'drop':9,'retag':14} and
            replay['old']['counts'] == {'state changed':37}, 'old transitions changed')
    require(len(conflicts) == 7 and missing == 4, 'conflict denominator changed')
    require(all(not r['diffs'] for r in replay.values()), 'unexpected archived direction loss')
    for method,value in replay.items():
        if method != 'typed':
            value['conflicts_checked'] = len(value.pop('conflicts'))
        if method != 'old':
            value['changes_checked'] = len(value.pop('changes'))
    return dict(archived_receipts=len(votes), model_calls=0,
        transitions=len(changes), categories=dict(categories),
        type_conflicts=len(conflicts), legacy_no_ticket_in_direction=missing,
        replay=replay, scope=scope, empty_semantic_rule_changes=losses)

if __name__ == '__main__':
    result = report()
    write(HERE/'text_result.json', result)
    print(result['categories'], result['type_conflicts'], result['scope']['retained_in_scope'])
