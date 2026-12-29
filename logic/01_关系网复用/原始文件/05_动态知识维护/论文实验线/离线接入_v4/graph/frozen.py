"""Private import namespace for the *unchanged* G5.3 manuscript route.

All graph modules are compiled from verified bytes with ordinary Python flags.
The namespace is neither a process sandbox nor a replacement for one. It keeps
archival path mutations, host drivers and nonessential dependencies out of the
interpreter. No code patches, transport imports or inherited validation runs.
"""
import builtins
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import threading
import time
from types import ModuleType, SimpleNamespace

HERE = Path(__file__).resolve().parent
LINE = HERE.parents[2] / '关系网主线'
LOCK = 'aeb1c9a91435b8eccdfb1189581448dfef305330280d52ec914817e87fb5531e'
STDLIB = frozenset('''__future__ collections collections.abc concurrent.futures copy csv
    dataclasses difflib functools graphlib hashlib itertools json math os pathlib re secrets
    sqlite3 stat threading time types unicodedata'''.split())


def check(ok, why):
    if not ok:
        raise ValueError(why)


def hashb(data):
    return hashlib.sha256(data).hexdigest()


def js(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashb(js(value).encode('utf-8'))


def spec(name, desc, fields, req=None):
    return dict(type='function', name=name, description=desc, deferLoading=False,
                inputSchema=dict(type='object', properties=fields,
                                 required=list(fields) if req is None else req,
                                 additionalProperties=False))


def outs(obj):
    rows = [e for e in obj['input'] if e.get('type') == 'function_call_output']
    result = {e['call_id']: e['output'] for e in rows}
    check(len(result) == len(rows), 'duplicate tool output')
    return result


def sealed_bytes(path, expected):
    check(not path.is_symlink() and path.resolve() == path, 'unsafe frozen path')
    data = path.read_bytes()
    check(hashb(data) == expected, 'source fingerprint mismatch: ' + path.name)
    return data


def verify_sources():
    lock = json.loads(sealed_bytes(HERE/'source-lock.json', LOCK))
    files = {name: sealed_bytes(LINE/rel, sha)
             for name, (rel, sha) in lock['modules'].items()}
    for folder, sha in lock['manifests'].items():
        index = sealed_bytes(LINE/folder/'SHA256SUMS', sha).decode('utf-8').splitlines()
        rows = {item: pin for pin, item in (line.split('  ', 1) for line in index)}
        for rel, pin in lock['modules'].values():
            directory, name = rel.split('/', 1)
            if folder == directory:
                check(rows.get(name) == pin, 'file not covered by manifest')
    return lock, files


def disabled(*args, **kwargs):
    raise RuntimeError('Operation outside the isolated manuscript route')


class Frozen:
    """A closed module graph, scoped to the adapter, with no sys.path changes."""

    def __init__(self):
        check(sys.version_info[:2] == (3, 12) and __debug__ and sys.flags.isolated
              and sys.flags.no_site and sys.dont_write_bytecode,
              'Use Python 3.12 -I -S -B')
        self.lock, self.files = verify_sources()
        self.modules = {}
        self.executed = set()
        self._compatibility()
        g52 = self.load('g52')
        self.add('host', ROOT=LINE/'G5_2_v1', G52=g52.G52, fp=g52.fp, fmt=g52.fmt,
                 Vault52=self.load('vault52').Vault52, FileWatch=self.load('watch52').FileWatch,
                 check=check, js=js, spec=spec, clock=time.perf_counter_ns,
                 hashb=hashb, digest=digest, outs=outs)
        self.runtime = self.load('runtime53')
        self.channel = self.load('channel')
        check(self.runtime.VERSION == 'G5.3 / v4.r3', 'unrecognized release')
        check(self.executed == self.files.keys(), 'source closure drift')

    def add(self, name, **values):
        check(name not in self.modules, 'duplicate private module')
        module = self.modules[name] = ModuleType(name)
        module.__dict__.update(values)
        return module

    def _compatibility(self):
        # None of these bindings registers evidence or supplies a verdict.
        # The inherited code's path insertions only touch this private list.
        self.add('sys', path=[], flags=sys.flags, version_info=sys.version_info)
        self.add('lab', __path__=[])
        self.add('business', HIST=None, PUBLIC_RULES={})  # no typed workflows
        self.add('subprocess', run=disabled)
        # Pre-5.x transport and application drivers are never imported. Only
        # inert import-time names needed by the historical class tree exist.
        for name in ('act5', 'context5', 'fields5', 'run4', 'roles4',
                     'controls6', 'freeze6', 'run6'):
            self.add(name)
        self.add('base4', re=re, SOURCE_POLICY='')
        self.add('common5', Network=self.load('core').Network, re=re,
                 defaultdict=defaultdict, Counter=Counter)
        # codec8 legitimately supplies the core JSON format and hashes. Its
        # token meter is never used by this route. Any attempted use fails.
        self.add('tiktoken', get_encoding=lambda key: SimpleNamespace(encode_ordinary=disabled))
        codec = self.load('codec8')
        self.add('shared_s', fmt=codec.fmt, sha=codec.sha,
                 fp=lambda data: codec.sha(codec.fmt(data)), tokens=codec.tokens,
                 recent=disabled, OPEN=16384, TOTAL=128000, ONE=4096,
                 enum=lambda *v: dict(type='string', enum=list(v)),
                 arr=lambda v: dict(type='array', items=v),
                 obj=lambda **v: dict(type='object', properties=v), STR=dict(type='string'),
                 sys=self.modules['sys'], G=LINE, defaultdict=defaultdict)
        self.add('paged_s', PAGE_GUIDE='', cover=disabled)
        self.add('writer_s', Session=disabled)
        # lifecycle9 connects to an archived replay driver. Only transitively
        # imported definitions used by the class hierarchy are forwarded.
        upstream = {k: v for k, v in vars(self.load('maintain9')).items()
                    if not k.startswith('_')}
        self.add('lifecycle9', Graph9=self.load('graph9').Graph9,
                 Delivery9=self.load('query9').Delivery9, **upstream)

    def _import(self, name, globals=None, locals=None, fromlist=(), level=0):
        if level:
            raise ImportError('unexpected relative import')
        if name == 'os' and globals and globals.get('__name__') == 'codec8':
            return SimpleNamespace(environ={})  # keep its cache change private
        if name in STDLIB:
            return builtins.__import__(name, globals, locals, fromlist, level)
        module = self.load(name)
        if name == 'lab.typed':
            self.modules['lab'].typed = module
            if not fromlist:
                return self.modules['lab']
        return module

    def load(self, name):
        if name in self.modules:
            return self.modules[name]
        if name not in self.files:
            raise ImportError('Unlisted dependency: ' + name)
        path = LINE/self.lock['modules'][name][0]
        namespace = dict(vars(builtins), __import__=self._import)
        module = self.add(name, __file__=str(path), __builtins__=namespace)
        code = compile(self.files[name], str(path), 'exec', dont_inherit=True)
        exec(code, vars(module))
        self.executed.add(name)
        return module


_instance = None
_mutex = threading.Lock()


def frozen():
    global _instance
    with _mutex:
        if _instance is None:
            _instance = Frozen()
        return _instance
