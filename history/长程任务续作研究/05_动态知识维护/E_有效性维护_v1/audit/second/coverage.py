"""Offline evidence availability in this fixed sample. No agent is evaluated."""
import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
with (HERE.parents[1] / 'data' / 'asof.json').open(encoding='utf-8') as stream:
    archive = json.load(stream)


def period(doc):
    stamp = doc['utc']
    return (int(stamp[5:7]) - 5) * 2 + 1 + int(int(stamp[8:10]) >= 16)


def events(doc, project):
    if project == 'gw':
        tokens = re.findall(r'(?i)\bS\d{6}[A-Z]+\b', doc['title'])
        return {'S' + token[1:].lower() for token in tokens}
    expr = r'(?i)\b(?:IceCube|IC)[\s_-]*(?:Cascade[\s_-]*)?(\d{6}[A-Z])\b'
    return {token.upper() for token in re.findall(expr, doc['title'])}


def official(doc, project):
    lead = ' '.join(doc['body'].split())[:120]
    marker = 'The LIGO Scientific Collaboration' if project == 'gw' else 'IceCube Collaboration'
    return marker in lead


def ids(seq):
    return {d['id'] for d in seq}


def join(seq):
    return '|'.join(sorted(seq)) or '-'


def audit(project, row):
    n, event = int(row['period']), row['event']
    records = sorted((d for d in archive if period(d) <= n and event in events(d, project)),
                     key=lambda d: d['utc'])
    own = [d for d in records if official(d, project)]
    outside = [d for d in records if not official(d, project)]
    assert (outside[-1]['id'] if outside else '-') == row['external']
    assert bool(own) == (row['action'] != 'CHECK')
    fields = ('authority map kindref external' if project == 'gw'
              else 'authority position search external').split()
    sources = {f: {row[f]} for f in fields if row[f] != '-'}
    # LVK explicitly continuing analysis of this candidate can establish KEEP.
    if row['action'] == 'KEEP':
        for d in own:
            body = ' '.join(d['body'].split())
            pattern = r'We have conducted further (?:offline )?analysis .*?candidate ' + event + r'\b'
            if re.search(pattern, body):
                sources['authority'].add(d['id'])

    for field, valid in sources.items():
        assert valid <= ids(outside if field == 'external' else own)
    # The source-classification and map fields each require their latest version.
    if project == 'gw' and row['action'] in ('KEEP', 'LOW'):
        for ref, check in [('kindref', 'in order of descending probability'),
                           ('map', '90% credible region')]:
            assert [d['id'] for d in own if check in ' '.join(d['body'].split())][-1] == row[ref]
    if row['action'] == 'TRACK':
        assert [d['id'] for d in own if 'direction refined to' in d['body']] == [row['position']]
        assert [d['id'] for d in own if 'Astrotrack_' in d['body']] == [row['authority']]
        assert [d['id'] for d in own if '2 days of data' in d['body']] == [row['search']]

    def missing(kept, exact=False):
        return join(f for f, valid in sources.items()
                    if not kept.intersection({row[f]} if exact else valid))

    latest = ids(records[-1:])
    pair = ids(own[-1:] + outside[-1:])
    current = ids(d for d in records if period(d) == n)
    old = [f for f in sources if row[f] not in current]
    assert current and latest <= current and latest <= pair
    return dict(project=project, period=n, event=event, action=row['action'],
                latest=join(latest), missing_latest=missing(latest),
                pair=join(pair), missing_pair=missing(pair),
                missing_latest_plus_external_title=missing(latest | ids(outside[-1:])),
                old_refs=join(f + '=' + row[f] for f in old),
                current_substitution=join(f + '=' + join(sources[f] & current)
                                          for f in old if sources[f] & current),
                missing_current=missing(current),
                missing_latest_exact=missing(latest, exact=True),
                missing_pair_exact=missing(pair, exact=True))


if __name__ == '__main__':
    rows = []
    for project in ('gw', 'ic'):
        with (HERE / (project + '.csv')).open(encoding='utf-8') as stream:
            rows.extend(audit(project, row) for row in csv.DictReader(stream))
    assert len({(r['project'], r['period'], r['event']) for r in rows}) == len(rows) == 57
    for project in ('gw', 'ic', 'both'):
        sample = [r for r in rows if project == 'both' or r['project'] == project]
        print(project, 'total', len(sample),
              {key: sum(r[key] == '-' for r in sample) for key in rows[0] if key.startswith('missing_')})
        old = [r for r in sample if r['old_refs'] != '-']
        print('old', len(old), 'any substitution', sum(r['current_substitution'] != '-' for r in old),
              'fully replaceable', sum(r['missing_current'] == '-' for r in old))
    with (HERE / 'coverage.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
