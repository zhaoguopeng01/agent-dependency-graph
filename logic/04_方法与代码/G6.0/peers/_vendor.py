"""Rebuild the exact offline-only subset from an existing local sparse repository."""
from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output

HERE = Path(__file__).resolve().parent
FREEZE = HERE.parents[1] / '对照方法/StateGraph/freeze'
REV = '53f84ad0fac90e1c0644252dd1247d695c220a70'
BASE = 'baselines/cupmem'
DEST = HERE / '_cup'
PARTS = ('memory/', 'write/', 'store_layer/', 'prompt_lib/', 'retrieval/')
CORE = ('query/__init__.py', 'query/readout.py', 'core/__init__.py', 'core/config.py', 'core/temporal.py', 'core/engine_utils.py')


def git_read(*args):
    return check_output(['git', '--no-lazy-fetch', '--no-optional-locks', '-C', str(FREEZE), *args])


def restore():
    tree = git_read('ls-tree', '-r', '--name-only', f'{REV}:{BASE}/cup_mem').decode().splitlines()
    names = {f'cup_mem/{k}': k for k in tree if
             k.endswith('.py') and (k.startswith(PARTS) or k in CORE)}
    names['LICENSE'] = 'LICENSE'
    manifest = {}
    for source, name in sorted(names.items()):
        raw = git_read('show', f'{REV}:{BASE}/{source}')
        path = DEST / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if path.read_bytes() != raw:
                raise ValueError(f'Existing file diverges: {name}')
        else:
            path.write_bytes(raw)
        manifest[name] = sha256(raw).hexdigest()
    out = json.dumps(dict(commit=REV, sha256=manifest), indent=2, sort_keys=True) + '\n'
    path = HERE / 'cup-source.json'
    if path.exists() and path.read_text() != out:
        raise ValueError('Source list changed')
    if not path.exists():
        path.write_text(out)
    print(len(names), 'source files (including license) verified')


if __name__ == '__main__':
    restore()
