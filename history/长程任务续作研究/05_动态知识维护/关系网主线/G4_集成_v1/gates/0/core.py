"""G4-rc1. One project per network. 'off' retains the old G3 handoff verbatim."""
from copy import deepcopy
from collections import defaultdict
import hashlib
import json


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


class Network:
    def __init__(self, project, mode='off'):
        if mode not in ('off','A','AB') or not project:
            raise ValueError('unapproved configuration')
        self.project, self.mode = project, mode
        self.archive, self.events, self.trace = {}, [], []
        self.legacy = {}
        self.fields, self.links = {}, defaultdict(dict)
        self.waiting, self.resolved, self.seen = set(), set(), set()
        self._open = False

    def load_g3(self, result):
        """Import an entire G3 snapshot. Verify parent prefix, not chronological filename."""
        state = result['state']
        if self._open or result['prev_hash'] != digest(self.export_g3()):
            raise ValueError('wrong state parent')
        ids = {x['id']: x for x in state['archive']}
        if (len(ids) != len(state['archive']) or state['archive'][:len(self.archive)] != list(self.archive.values())
            or state['events'][:-1] != self.events or len(state['events']) != len(self.events)+1):
            raise ValueError('inconsistent history')
        for item in state['events'][-1]['items']:
            refs = item['context']+item['policy']+sum(item['evidence'],[])
            if set(refs) - ids.keys():
                raise ValueError('dangling handoff reference')
        self.archive = deepcopy(ids)
        self.events = deepcopy(state['events'])
        self.legacy = {k:deepcopy(v) for k,v in state.items() if k not in ('archive','events')}
        self.trace.append(dict(event='G3/T'+str(result['stage']), parent=result['prev_hash'],
                         state=digest(state),issue=result['issue'],answer=digest(result['answer'])))
        if digest(self.export_g3()) != digest(state):
            raise ValueError('lossy import')

    def export_g3(self):
        if not self.events:
            return None
        return deepcopy(dict(archive=list(self.archive.values()), events=self.events, **self.legacy))
