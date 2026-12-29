"""Offline, single-trajectory host of G5.3's unchanged generic channel.

Only the orchestration layer owns GraphAdapter. Never expose its Python object,
snapshot, handles, storage directory, or checkpoint to a task participant.
"""
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time
from types import SimpleNamespace
from unicodedata import normalize

from .frozen import LOCK, check, digest, frozen, hashb, js, outs


def _path(name, *, draft=False):
    check(type(name) is str and name == name.strip() and name
          and not any(ord(c) < 32 or c in '\\:' for c in name)
          and all(piece not in ('', '.', '..') for piece in name.split('/')),
          'expected a clean relative path')
    if draft:
        check(_fold(name.split('/')[0]) != 'evidence', 'reserved publication tree')
    return name


def _fold(name):
    return normalize('NFD', name).casefold()


def _normal_text(text, *, nonempty=False):
    check(type(text) is str and '\0' not in text and (not nonempty or text.strip()),
          'UTF-8 text required')
    return text.encode('utf-8')


def _checked_file(file):
    info = file.lstat()
    check(file.is_absolute() and file == file.resolve() and stat.S_ISREG(info.st_mode)
          and info.st_nlink == 1, 'private file changed')
    return file


def _new_file(file, data):
    with file.open('xb') as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


class _LocalConsumer:
    """Fixed local steps. A step receives the actual serialized history first.

    Each input is the current *local* working transcript. No service/model
    request or receipt is implied. A tool call does not deliver its own output.
    """
    @staticmethod
    def receive(packet, action):
        request = json.loads(packet)
        history = request['input']
        check(history and history[0]['role'] == 'user' and len(history) % 2 == 1,
              'incomplete local request')
        ids = set()
        for i in range(1, len(history), 2):
            invoke, answer = history[i:i+2]
            check(invoke['type'] == 'function_call'
                  and answer['type'] == 'function_call_output'
                  and invoke['call_id'] == answer['call_id']
                  and invoke['call_id'] not in ids, 'broken local transcript')
            json.loads(invoke['arguments'])
            json.loads(answer['output'])
            ids.add(invoke['call_id'])
        check(action['call_id'] not in ids, 'non-unique call')
        return request, deepcopy(action)


class _Host:
    def __init__(self, top, thread):
        self.thread = thread
        self.parents = {thread}
        self.turn = None
        self.operator = None
        self.lock = threading.RLock()
        self.b = SimpleNamespace(top=top, work=top/'working')
        self.d = True
        self.jobs = {}
        self.history = []
        self.requests = []
        self.tools = {}
        self.r = dict(cold=[], edits=[], scans=[], requests=[], dynamic=[])
        self.events = []
        self.task = None

    def tool(self, schema, handler):
        check(schema['name'] == 'g_evidence', 'unexpected tool')
        self.tools[schema['name']] = handler

    def begin(self, stage, task):
        self.turn = 'phase-' + str(stage)
        self.task = dict(role='user', content=[dict(type='input_text', text=task)])
        self.history = [self.task]
        self.events = []

    def clear_context(self):
        # Forget locally retained outputs, leaving the original receipts alone.
        # The graph is solely responsible for detecting absent links.
        self.history = [self.task]
        self.events.append(dict(event='discard-history'))

    def call(self, name, arguments):
        with self.lock:
            c = self.operator
            call_id = self.turn + '-' + str(len(self.requests)+1)
            command = dict(type='function_call', call_id=call_id, name=name,
                           arguments=js(arguments))
            packet = js(dict(input=self.history)).encode('utf-8')
            request, action = _LocalConsumer.receive(packet, command)
            meta = dict(thread_id=self.thread, turn_id=self.turn,
                        request_kind='turn', compact=False, recipient='local-fixed')
            mark = digest(request['input'])
            self.requests.append((request, meta))
            self.r['requests'].append(dict(request=dict(input_hash=mark, input_bytes=len(packet)),
                                           metadata=deepcopy(meta), done=True, actions=[action]))
            q = dict(threadId=self.thread, turnId=self.turn, callId=action['call_id'],
                     tool=action['name'], arguments=json.loads(action['arguments']))
            ok, result = self.dynamic(q)
            # Record exactly what was returned, prior to any outer projection.
            output = dict(type='function_call_output', call_id=call_id, output=js(result))
            self.history.extend((action, output))
            self.events.append(dict(event='local-step', phase=c.version,
                                    input_hash=mark, input_bytes=len(packet), metadata=meta,
                                    action=action, ok=ok, output=output))
            return json.loads(output['output'])

    def dynamic(self, q):
        check(q['threadId'] == self.thread and q['turnId'] == self.turn
              and self.thread in self.operator.inflight, 'no active task')
        t = time.perf_counter_ns()
        handler = self.tools[q['tool']]
        ok, result = handler(q['arguments'], self.thread)
        self.r['dynamic'].append(dict(thread=self.thread, turn=self.turn, id=q['callId'],
            tool=q['tool'], issued=self.operator.version, args=deepcopy(q['arguments']),
            ok=ok, result=deepcopy(result), elapsed_ns=time.perf_counter_ns()-t))
        return ok, result


class GraphAdapter:
    """One private writer. End a stage before publishing the next full release."""
    def __init__(self, root: Path):
        self._init(Path(root), None)

    @classmethod
    def resume(cls, root: Path, checkpoint: dict):
        """Reopen the caller's exact sealed stage. No replay or inferred inputs."""
        obj = cls.__new__(cls)
        obj._init(Path(root), deepcopy(checkpoint))
        return obj

    def _init(self, root, prior):
        self._start = time.perf_counter_ns()
        self._cpu = time.process_time_ns()
        self._f = frozen()
        self._active = False
        self._closed = False
        self._prior = prior
        self._restored_from = prior
        self._recovery_meter = {}
        self._broken = False
        self._stage = -1
        self._root = root.absolute()
        check(self._root.resolve() == self._root and not self._root.is_symlink(),
              'use a resolved private path')
        if prior is None:
            self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
            check(not any(self._root.iterdir()), 'a new empty trajectory root is required')
            self._root.chmod(0o700)
            self._lock = (self._root/'writer.lock').open('xb')
        else:
            self._lock = _checked_file(self._root/'writer.lock').open('rb')
        try:
            fcntl.flock(self._lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._audit = self._root/'audit'
            self._work = self._root/'working'
            self._db = self._root/'research.db'
            if prior is None:
                self._audit.mkdir(mode=0o700)
                self._work.mkdir(mode=0o700)
                self._scope = 'offline-' + secrets.token_hex(16)
                self._host = _Host(self._root, 'writer-' + secrets.token_hex(12))
                self._channel = self._f.runtime.attach(self._host, self._scope, track=None)
            else:
                self._restore(prior)
            self._work_seal = self._channel.out._scan()
            self._host.tools.update(read_public=self._read_public, read_draft=self._read_draft,
                                    write_draft=self._write_draft, delete_draft=self._delete_draft)
        except BaseException:
            if hasattr(self, '_channel'):
                self._channel.executor.shutdown(wait=True)
            self._lock.close()
            raise

    def _restore(self, cp):
        check(type(cp) is dict and type(cp.get('stage')) is int
              and cp.get('frozen') == LOCK, 'wrong checkpoint')
        for folder in (self._work, self._work/'evidence', self._audit):
            check(folder.resolve() == folder and folder.is_dir(), 'wrong trajectory tree')
        data = _checked_file(self._audit/f"{cp['stage']}.json").read_bytes()
        check(hashb(data) == cp['audit_sha256'], 'foreign or changed audit record')
        record = json.loads(data)
        check(cp == dict(record['seal'], audit_sha256=hashb(data)),
              'checkpoint identity mismatch')
        self._scope = cp['scope']
        self._stage = cp['stage']
        host = self._host = _Host(self._root, cp['thread'])
        _checked_file(self._db)
        vault = self._f.load('vault52').Vault52
        with vault(self._db, expected=cp['tip']) as db:
            g = db.restore(cp['tip'], audit=True)
            check(g.scope == self._scope and g.x['heads']['observer']['release'] == self._stage,
                  'trajectory version mismatch')
            inventory = g.x['heads']['observer']['files']
            drafts = g.x['heads'].get('drafts', {})
            self._recovery_meter['archive_read'] = dict(db.stats)
        watch = self._f.load('watch52').FileWatch
        def load_tree(watcher, pins):
            items = watcher._scan()
            check(items.keys() == pins.keys(), 'changed file inventory')
            files = {}
            for p, stamp in items.items():
                body = watcher._read(p, stamp)
                check(hashb(body) == pins[p], 'changed file at checkpoint')
                files[p] = body.decode('utf-8')
            return files
        visible = load_tree(watch(self._work/'evidence'), inventory)
        existing = load_tree(watch(self._work, excluded=['evidence']), drafts)
        self._recovery_meter['file_bytes'] = sum(len(v.encode()) for group in (visible,existing) for v in group.values())
        host.jobs.update(inventory=inventory, visible=visible, revision=self._stage)
        # The original constructor always opens an empty store. Keep that
        # bootstrap store isolated, then use the normal trusted start() path.
        with tempfile.TemporaryDirectory(dir=self._root) as empty:
            host.b.top = Path(empty)
            c = self._channel = self._f.runtime.attach(host, self._scope, track=None)
            c.stop()
            host.b.top = self._root
            c.path, c.tip = self._db, cp['tip']
            c.version, c.pins = self._stage, dict(inventory)
            c.start()
        check(c.g.scope == cp['scope'] and c.g.x == g.x, 'restoration drift')
        self._recovery_meter['elapsed_ns'] = time.perf_counter_ns() - self._start

    def _check(self, active=True):
        check(not self._closed and not self._broken, 'closed or interrupted trajectory')
        if active:
            check(self._active, 'no active stage')

    def _index(self):
        l = self._host
        return self._channel.index(l.thread, None, list(outs(dict(input=l.history))))

    def publish(self, stage: int, files: dict[str, str], task: str):
        self._check(False)
        check(not self._active and type(stage) is int and stage > self._stage
              and type(files) is dict and files, 'expected a fresh nonempty release')
        _normal_text(task, nonempty=True)
        drafts = self._channel.g.x['heads'].get('drafts', {})
        paths = {_fold(k) for k in drafts}
        for name, text in files.items():
            _path(name)
            check(_fold(name) not in paths, 'duplicate or ambiguous source path')
            paths.add(_fold(name))
            check(len(_normal_text(text, nonempty=True)) <= self._channel.watch.extent,
                  'source exceeds frozen observer bound')
        l = self._host
        with l.lock:
            try:
                self._assert_no_side_writes()
                self._f.channel.put(l, stage, files)
                l.begin(stage, task)
                self._stage = stage
                self._channel.task(task, l.thread)
                index = self._index()
                self._active = True
                return index
            except BaseException:
                self._broken = True
                raise

    def _assert_no_side_writes(self):
        c = self._channel
        check(c.out._scan() == self._work_seal, 'work changed outside the local host')

    def _call(self, name, args):
        self._check()
        try:
            self._assert_no_side_writes()
            return self._host.call(name, args)
        except BaseException:
            self._broken = True
            raise

    def read(self, path: str):
        self._check()
        _path(path)
        if path in self._host.jobs['inventory']:
            return self._call('read_public', dict(files=[path]))['material'][path]
        _path(path, draft=True)
        check(path in self._channel.g.x['heads'].get('drafts', {}), 'no such file')
        return self._call('read_draft', dict(path=path))['text']

    def _read_public(self, args, who):
        c = self._channel
        data = {}
        for path in args['files']:
            b = c.watch._read(path, c.watch.cache[path][0])
            check(hashb(b) == c.pins[path], 'unpublished content')
            data[path] = b.decode('utf-8')
        c.record_sources(who, args['files'])
        return True, dict(revision=c.version, material=data, approved=False, absent=[])

    def _read_draft(self, args, who):
        c = self._channel
        path = args['path']
        b = c.out._read(path, c.stamps[path])
        check(hashb(b) == c.g.x['heads']['drafts'][path], 'unexpected draft content')
        return True, dict(path=path, text=b.decode('utf-8'))

    def write(self, path: str, text: str):
        self._check()
        _path(path, draft=True)
        check(len(_normal_text(text)) <= self._channel.out.extent, 'draft exceeds observer bound')
        check(_fold(path) not in {_fold(k) for k in self._host.jobs['inventory']},
              'source and draft must be distinct')
        return self._call('write_draft', dict(path=path, text=text))

    def _write_draft(self, args, who):
        path, b = args['path'], args['text'].encode('utf-8')
        c = self._channel
        paths = c.out._scan()
        check(set(paths) == set(c.g.x['heads'].get('drafts', {})), 'unobserved file')
        target = self._work/path
        check(target.resolve() == target and target.is_relative_to(self._work)
              and (not target.exists() or path in paths), 'unsafe work path')
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        stage = self._root/'draft.incoming'
        _new_file(stage, b)
        stage.replace(target)
        self._index()
        self._work_seal = c.stamps.copy()
        check(c.g.x['heads']['drafts'][path] == hashb(b), 'write not observed')
        return True, dict(path=path, sha256=hashb(b), bytes=len(b))

    def delete(self, path: str):
        self._check()
        _path(path, draft=True)
        check(path in self._channel.g.x['heads'].get('drafts', {}), 'no such draft')
        return self._call('delete_draft', dict(path=path))

    def _delete_draft(self, args, who):
        path = args['path']
        self._read_draft(args, who)
        _checked_file(self._work/path).unlink()
        self._index()
        self._work_seal = self._channel.stamps.copy()
        return True, dict(path=path, deleted=True)

    def query(self, op: str, **kwargs):
        self._check()
        check(op in ('list', 'next', 'basis', 'search', 'open', 'previous', 'check'),
              'not an authorized read operation')
        schema = self._f.runtime.TOOL['inputSchema']['properties']
        check(kwargs.keys() <= schema.keys(), 'unknown argument')
        for key, value in kwargs.items():
            expected = int if schema[key]['type'] == 'integer' else str
            check(type(value) is expected and value in schema[key].get('enum', [value]),
                  'invalid tool argument')
        return self._call('g_evidence', dict(op=op, **kwargs))

    def clear_context(self):
        self._check()
        self._host.clear_context()

    def snapshot(self):
        """Detached audit projection. Never hand this to the local consumer."""
        self._check(False)
        c = self._channel
        g, r = c.g, c.r
        s, w = r['v4r3'], r['v4r2']
        def source(row):
            return {k: row[k] for k in ('head','version','file_digest','active',
                                       'readable','hash','node') if k in row}
        sources = {p: dict(source(v), past=[source(z) for z in v['past']])
                   for p, v in g.x['sources'].items()}
        drafts = {d['name']: dict(d, state=g.draft_state(d), work=d.get('work', []))
                  for d in g.x['actions'].values() if d['type']=='draft'}
        calls = []
        for event, req in zip(r['dynamic'], r['requests'], strict=True):
            args, result = event['args'], event['result']
            calls.append(dict(id=event['id'], phase=event['issued'], tool=event['tool'],
                 op=args.get('op'), ok=event['ok'], args_hash=digest(args),
                 input_hash=req['request']['input_hash'], output_hash=digest(result),
                 result_bytes=len(js(result).encode()), elapsed_ns=event['elapsed_ns']))
        meters = dict(elapsed_ns=time.perf_counter_ns()-self._start,
                      process_cpu_ns=time.process_time_ns()-self._cpu, source_scan=dict(c.watch.stats),
                      work_scan=dict(c.out.stats), storage=dict(c.vault.stats),
                      db_bytes=self._db.stat().st_size, cold=r['cold'],
                      tool_bytes=sum(z['result_bytes'] for z in calls),
                      tool_calls=len(calls), recovery=self._recovery_meter, local_input_bytes=sum(
                          v['request']['input_bytes'] for v in r['requests']))
        return deepcopy(dict(stage=self._stage, active=self._active,
            version=s['version'], track=c.track, native_class=type(c).__name__,
            sources=sources, drafts=drafts, reviews=g.x['reviews'], receipts=g.x['receipts'],
            registrations=s['registration'], views=s['views'], edits=r['edits'],
            returned=w['returned'], obligations=w['obligations'], missed=w['missed'],
            review_queue=w.get('review_queue', []), impact=w['impact'], invalidation=r['invalidation'],
            rechecks=r['rechecks'], readbacks=r['readbacks'], scans=r['scans'], calls=calls,
            observed_reads=g.x['readings'], meters=meters, model_delivery=None,
            local_recipient='local-fixed', restored_from=self._restored_from))

    def end_stage(self, answer=''):
        self._check()
        _normal_text(answer)
        l, c = self._host, self._channel
        with l.lock:
            try:
                self._assert_no_side_writes()
                c.finish(l.thread, l.turn, answer)
                self._active = False
                check(not c.window.anchor and not c.window.proposed
                      and not c.pending and not c.inflight, 'unfinished native turn')
                seal = dict(frozen=LOCK, scope=self._scope, thread=l.thread,
                            tip=c.tip, stage=self._stage)
                payload = dict(seal=seal, task=l.task, steps=l.events, answer=answer,
                               previous=self._prior, audit=self.snapshot())
                body = js(payload).encode('utf-8')
                _new_file(self._audit/f'{self._stage}.json', body)
                self._prior = dict(seal, audit_sha256=hashb(body))
                return deepcopy(self._prior)
            except BaseException:
                self._broken = True
                raise

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._channel.close()
            finally:
                self._lock.close()
