"""Point reads against a live G4 relation network. No task mutation, writer or scores.

Evidence10 is branch-local. Advance the existing graph through its transaction API.
Only text is a model-facing evidence payload. Other return fields are local audit data.
"""
from collections import Counter, defaultdict
from pathlib import Path
import sys
import re

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'G4_rc9_v1'))
from query9 import _ranges, _signature, _KIND, fmt, sha, tokens

from library_s import _numbered
from guard10 import Guard10, explicit_notices

def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


class Evidence10:
    """Look up a bounded ordered list of explicit keys in an existing graph."""
    def __init__(self, g, d=None):
        self.g, self.d = g, d
        self.counters = Counter()
        self._seen = {}
        self._events = 0
        self._opposed = defaultdict(dict)
        self._legacy = not isinstance(g, Guard10)

    def _index(self, z):
        g = self.g
        _require(z.epoch == g.epoch, 'lookup requires the matching temporal snapshot')
        _require(len(g.net.trace) >= self._events, 'branch changed, rebuild the reader')
        _require(len(z.db) == len(g.bank.docs)+len(g.bank.alias), 'incomplete temporal snapshot')
        # Read new document bodies only. Tombstones and immutable IDs are inherited
        # from the graph. An independent historical reader receives a separate graph.
        for event in g.net.trace[self._events:]:
            for patch in event['patch']:
                kind, sid = patch['key']
                if kind != 'source':
                    continue
                doc = g.bank.docs[sid]
                if self._legacy:
                    self._check(z, sid, doc['version'])
                    for ref in explicit_notices(dict(doc, id=sid)):
                        self._opposed[g.bank.alias.get(ref,ref)][sid] = doc['at']
                    self.counters['legacy_notice_reads'] += 1
                self._seen[sid] = doc['version']
                self.counters['sources_indexed'] += 1
        self._events = len(g.net.trace)
        _require(len(self._seen) == len(g.bank.docs), 'unindexed receipt')
        # Ensure the desk did not substitute new files under old identifiers.
        _require(self._seen.keys() | g.bank.alias.keys() == z.db.keys(), 'archive id mismatch')
        _require(all(re.fullmatch(r'T[1-9]\d*', t) and int(t[1:]) < z.t for t in z.history),
                 'future history')

    def _check(self, z, sid, v):
        doc = self.g.bank.docs[sid]
        _require(sid in z.db, 'missing source')
        observed = z.db[sid]
        _require(sid == observed['id'] and doc['at'] == observed['utc'] <= z.epoch
                 and v == doc['version'] == sha(fmt([observed['title'], observed['body']]))
                 and (doc['title'],doc['body']) == (observed['title'],observed['body']),
                 'source version or clock mismatch')

    def _render(self, z, sid, ns):
        doc = z.db[sid]
        header = f"[{sid}] {doc['utc']} {doc['title']}"
        return ('' if ns is None else '〔节选〕') + _numbered(header, doc['body'].splitlines(), ns)

    def _pointer(self, z, k, row, checked):

        if self.d is None:
            return None
        opts = []
        for t, name, n, typ, stamp in self.d.posts.get(k, ()):
            if t not in z.history or name == 'notes.md':
                continue
            files = z.history[t]
            if t not in checked:
                _require(self.d.files[t] == sha(fmt(files)), 'history changed')
                checked.add(t)
            _require(name in files and 1 <= n <= len(files[name].splitlines()), 'broken historical link')
            opts.append((typ, -int(t[1:]), name != 'record.md', f'{t}/{name}#{n}', stamp))
        if not opts:
            return None
        typ, _, _, loc, stamp = min(opts)
        return [loc, _KIND[typ], '同版' if stamp == _signature(row) else '旧版']

    def _proof(self, z, k, purpose, scopes, checked):
        g = self.g
        if k not in g.table:
            return None, 'unknown'
        root = g.table[k]
        if k in scopes and scopes[k] != root['scope']:
            return None, 'scope'
        if 'purposes' in root and purpose not in root['purposes']:
            return None, 'purpose'
        state = root['state']
        if state not in ('valid', 'revoked'):
            return None, state
        resolution = g.resolve(k, purpose)
        proof = resolution['proof']
        if state == 'revoked':
            # A retraction is evidence to read, never permission to use old data.
            proof = [dict(key=k, pins=root['pins'], versions={s:g.bank.docs[s]['version'] for s in root['pins']})]
        elif resolution['state'] != 'valid' or not proof:
            return None, 'unverified'
        cited, conflicts = {}, set(resolution.get('action_review', ()))
        for sid in conflicts:
            self._check(z, sid, self._seen[sid])
        for node in proof:
            name = node['key']
            row = g.table[name]
            registered = g.net.fields['claim', name]
            _require(row==dict(registered['value']['row'], state=registered['status'])
                     and g.rules[name]==registered['value']['groups'], 'stale graph view')
            _require(row['time'] <= z.epoch and row['key'] == name, 'invalid claim timestamp or identifier')
            if name in scopes and scopes[name] != row['scope']:
                return None, 'scope'
            if not node['pins']:
                return None, 'missing source'
            _require(row['pins'] == node['pins'], 'stale proof')
            pins = {}
            for sid, ns in node['pins'].items():
                self._check(z, sid, node['versions'][sid])
                lines = z.db[sid]['body'].splitlines()
                _require(ns and all(type(n) is int and 1<=n<=len(lines) for n in ns), 'unresolved pointer')
                pins[sid] = [n for n in ns if lines[n-1].strip()]
                if not pins[sid]:
                    return None, 'blank pointer'
                for other, when in self._opposed.get(sid,{}).items():
                    # Only a new, expressly addressed contrary source can hold the action.
                    # Same-day ambiguity is held unless the new document is addressed.
                    if other not in row['pins'] and when[:10] >= row['time'][:10]:
                        self._check(z, other, self._seen[other])
                        conflicts.add(other)
            cited[name] = pins
        # Require an intact declared path. Never pool incomplete AND groups across alternatives.
        if state == 'valid':
            _require(set(resolution['support']) <= cited.keys(), 'missing proof member')
            grounded = {p for p in cited if not g.rules.get(p)}
            while True:
                now = {p for p in cited if any(group and set(group)<=grounded for group in g.rules.get(p,[]))}
                if now <= grounded:
                    break
                grounded |= now
            _require(grounded == cited.keys(), 'self-support or incomplete dependency')
        reason = 'revoked' if state=='revoked' else ('review' if conflicts else '')
        item = dict(key=k, state=reason or 'valid', scope=root['scope'], support=resolution['support'],
                    evidence={p:{s:_ranges(ns) for s,ns in m.items()} for p,m in cited.items()},
                    contrary=sorted(conflicts), pointer=self._pointer(z, k, root, checked))
        return (item, cited, resolution['hit']), ''

    def query(self, z, keys, purpose, limit=4096, scopes=None):
        """Budget in o200k_base. Never crop a proof. A local 'covered' entry means
        all pinned nonempty lines returned. 'usable' additionally excludes held rows.
        An on-demand lookup grants no new authority or independent semantic judgment."""
        _require(isinstance(keys,(list,tuple)) and all(isinstance(k,str) and k.strip() for k in keys),
                 'ordered claim keys required')
        _require(type(limit) is int and limit>0 and isinstance(purpose,str) and purpose.strip(),'bad lookup')
        _require(scopes is None or isinstance(scopes,dict),'provide expected scopes by claim key')
        self._index(z)
        wanted = list(dict.fromkeys(keys))
        accepted, active, held, history, hits, skipped = [], [], {}, {}, [], {}
        refs = {}
        checked = {}
        draft_hashes = set()
        def encode(rows, shown):
            summary = '查询条目 '+str(len(wanted))+'，完整取证 '+str(len(rows))+'，未齐 '+str(len(wanted)-len(rows))+'。'
            intro = '仅 valid 可在范围内复核使用。review 暂停沿用旧建议，revoked 已撤回。旧稿指针只作候选。'
            body = [summary, intro, *(fmt(item) for item in rows)]
            for sid, ns in sorted(shown.items()):
                body.append('版本 '+self._seen[sid][:12]+'\n'+self._render(z,sid,ns))
            return '\n'.join(body)
        for key in wanted:
            path, err = self._proof(z,key,purpose,scopes or {},draft_hashes)
            if err:
                skipped[key]=err
                continue
            item, proof, hit = path
            merged = dict(refs)
            for pins in proof.values():
                for sid, ns in pins.items():
                    if merged.get(sid,[]) is not None:
                        merged[sid] = sorted(set(ns)|set(merged.get(sid,[])))
            for sid in item['contrary']:
                merged[sid]=None
            material=encode(accepted+[item],merged)
            cost=tokens(material)
            if cost>limit:
                skipped[key]='budget'
                checked[key]=cost
                continue
            refs=merged
            accepted.append(item)
            if item['state']=='valid':
                active.append(key)
            else:
                held[key]=item['state']
            if hit:
                hits.append(key)
            if item['pointer']:
                history[key]=item['pointer']
        text=encode(accepted,refs)
        if skipped:
            missing = '未齐 ' + fmt(skipped)
            if tokens(text+'\n'+missing)<=limit:
                text+='\n'+missing
            elif not accepted and tokens(missing)<=limit:
                text=missing
        if tokens(text)>limit:
            text='依据不足' if tokens('依据不足')<=limit else ''
        return dict(text=text,tokens=tokens(text),covered=[i['key'] for i in accepted],usable=active,
                    pending=skipped,shown=refs,held=held,hits=hits,history=history,
                    versions={i:self._seen[i] for i in refs},required_with_previous=checked)

    def historical_line(self, z, key, purpose, location, limit=4096, scopes=None):
        """Trace a candidate line. Supply the current evidence and warning as a
        unit, never an isolated old suggestion. Candidate matching is not proof."""
        check = self.query(z,[key],purpose,limit,scopes)
        r = dict(text='', tokens=0, pending=check['pending'].get(key), authorized=False)
        if key not in check['covered']:
            return r
        pointer = check['history'].get(key)
        if not pointer or pointer[0] != location:
            return dict(r,pending='unknown pointer')
        name, no = location.rsplit('#',1)
        t, f = name.split('/',1)
        line = z.history[t][f].splitlines()[int(no)-1]
        text = check['text'] + '\n旧稿候选，仅追溯，不沿用。' + fmt([location, line])
        n = tokens(text)
        if n > limit:
            return dict(r,pending='budget')
        return dict(r,text=text,tokens=n,stamp=self.d.files[t],
                    current=check['held'].get(key,'valid'),location=location)
