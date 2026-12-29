"""Airflow adapter: archived events -> Network field rules -> delivered files.

No scorer, gold, outcome annotations or future event is required by the adapter.
"""
import sys
from collections import Counter
from pathlib import Path

from core import Network

HERE = Path(__file__).resolve().parent
F = HERE.parents[1] / 'F_下游选择性更新_v1'
# Original parser, domain rules & comparators live in one sealed directory.
sys.path.insert(0, str(F / 'code'))
from feed import rows, stable
from stream import stream
from refine import checked, Guarded
from engine import board, pin, pending, blank, apply, Direct, Replay
sys.path.pop(0)


def intake(messages):
    # Each event is yielded at the message that first makes it available.
    current = None
    def passing():
        nonlocal current
        for current in messages:
            yield current
    for event in checked(passing(), parser=stream):
        if event['type'] == 'fix':
            assert current['id'] == event['id']
            event = dict(event, amends=current['thread'])
        yield event


class Airflow:
    """Only the status of each named key affects business files.

    Every current field lives in the same Network. self.state is only a
    projection for writing files, never an input to the domain functions.
    """
    def __init__(self):
        self.net = Network('airflow', mode='AB')
        self.state = blank()
        self.ops = Counter()
        self.changes = []
        self.routes = Counter()

    def sources(self, *keys, extra=()):
        refs = {}
        for key in keys:
            record = self.net.record(key)
            if record:
                refs.update(dict.fromkeys(record['sources']))
        refs.update(dict.fromkeys(extra))
        return list(refs)

    def step(self, event):
        n = self.net
        sid, start, typ = event['id'], event['round'], event['type']
        n.begin(sid, event['utc'])
        for pkg in event['scope']:
            node = (start + '/' + pkg, 'board')
            current, ticket = (pkg, 'live'), (pkg, 'todo')
            if typ == 'open':
                n.link(node, current)
                n.link(node, ticket)
                n.link(current, ticket)
            old = n.get(node)
            if typ == 'yank':
                # A separate revocation signal never rewrites a historical approval.
                signal = (node[0], 'withdrawal')
                n.link(signal, current)
                n.link(signal, ticket)
                n.put(signal, True, self.sources(node, extra=[sid]))
                work = n.children(signal)
                b = old
            else:
                self.ops['board'] += 1
                b = board(event, pkg, old)
                # A new confirmation is useful for tracing the row, but its
                # value consumers must not reopen a closed downstream ticket.
                corroborates = b == 'OUT' and pkg in event['excluded']
                if b != old or corroborates:
                    refs = [start, sid] + ([event['amends']] if typ == 'fix' else [])
                    n.put(node, b, self.sources(node, extra=refs))
                # Read the changed-field index even for repeated evidence.
                work = [key for key in n.children(node) if
                        (key[1] == 'live' and b == 'LIVE') or
                        (key[1] == 'todo' and b in ('OUT', 'CANCEL', 'CHECK'))]
            # Process version changes before ticket changes. A board-to-ticket
            # route and a version-to-ticket route must not apply a closure twice.
            queued = set(work)
            for key in sorted(work, key=lambda k: k[1]):
                if key[1] != 'live':
                    continue
                self.ops['live'] += 1
                next_live = pin(event, pkg, b, n.get(key))
                if next_live != n.get(key):
                    deps = [node] if typ != 'yank' else [node, key, signal]
                    n.put(key, next_live, self.sources(*deps, extra=[sid]))
                    self.routes['live_writes'] += 1
                    queued.update(n.children(key))
            if ticket not in queued:
                continue
            if b == 'LIVE' and typ != 'yank' and not n.get(ticket):
                continue
            self.ops['todo'] += 1
            previous = n.get(ticket)
            demand = pending(event, pkg, b, n.get(current), previous)
            deps = [node]
            if typ == 'yank' or demand is None:
                deps.extend([current, ticket])
            # Controlled late-arrival probe only: 'effective' must be supplied
            # explicitly by the source. Neither opener age nor a near-match
            # is sufficient to infer an earlier effective decision date.
            if event.get('effective') and demand and b in ('OUT', 'CANCEL'):
                live = n.record(current)
                if live and live['value'] and live['time'] > event['effective']:
                    self.routes['historical_only'] += 1
                    continue
            if demand != previous:
                n.put(ticket, demand, self.sources(*deps, extra=[sid]))
                self.routes['ticket_writes'] += 1
        self.changes = n.commit()
        patch = blank()
        for change in self.changes:
            name, field = change['key']
            if field in patch and 'value' in change['changes']:
                patch[field][name] = change['after']['value']
        apply(self.state, patch)
        return patch


METHODS = {'G4-AB': Airflow, 'I+': Guarded, 'I': Direct, 'K': Replay}
