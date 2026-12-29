"""One disposable macOS process per computation. Files are the caller's authorized view only."""
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata

from .util import require, digest

PYTHON = '/Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python'
BASE = Path(__file__).resolve().parent
ROOTS = ('inputs','tools','archive','work','scratch')
READY = b'iv4-child-restricted\n'

def _fold(name):
    return unicodedata.normalize('NFD', name).casefold()

def _valid(files):
    require(type(files) is dict, 'expected file mapping')
    occupied = {}
    leaves = set()
    for name, text in files.items():
        require(type(name) is str and type(text) is str, 'text paths and UTF-8 text required')
        require('\0' not in text and not any(ord(c)<32 or c in '\\:' for c in name), 'invalid file')
        parts = name.split('/')
        require(name=='CURRENT.md' or (len(parts)>1 and parts[0] in ROOTS), 'unknown root')
        require(all(p and p not in ('.','..') and p==p.strip() for p in parts), 'unsafe path')
        for i in range(1,len(parts)+1):
            prefix='/'.join(parts[:i])
            key=_fold(prefix)
            require(occupied.setdefault(key,prefix)==prefix, 'ambiguous paths')
            if i<len(parts):
                require(key not in leaves, 'directory is already a file')
        leaves.add(key)
    for prefix in occupied:
        require(prefix.rpartition('/')[0] not in leaves, 'directory is already a file')

def _readback(root):
    """Only after child exit. Refuse links, devices, or references outside this worker."""
    data={}
    for directory in ROOTS:
        node=root/directory
        require(node.lstat() and stat.S_ISDIR(node.lstat().st_mode), 'missing public folder')
    def visit(folder):
        for obj in sorted(folder.iterdir()):
            info=obj.lstat()
            require(not stat.S_ISLNK(info.st_mode), 'links disallowed')
            if stat.S_ISDIR(info.st_mode):
                visit(obj)
            else:
                require(stat.S_ISREG(info.st_mode) and info.st_nlink==1, 'expected regular file')
                key=str(obj.relative_to(root))
                data[key]=obj.read_bytes().decode('utf-8')
    visit(root)
    _valid(data)
    return data

def _readonly(files):
    return {k:v for k,v in files.items() if not k.startswith(('work/','scratch/'))}

def _execute(private,files,program):
    """Private is a host-created isolated directory, never supplied by the model."""
    _valid(files)
    require(type(program) is str and program.strip(), 'source required')
    require(sys.platform=='darwin' and sys.flags.isolated and sys.dont_write_bytecode,
            'requires macOS and -I -B')
    worker=private/'worker'
    worker.mkdir(mode=0o700)
    for d in ROOTS:
        (worker/d).mkdir(mode=0o700)
    for path,txt in files.items():
        obj=worker/path
        obj.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with obj.open('xb') as fp:
            fp.write(txt.encode('utf-8'))
        obj.chmod(0o600 if path.startswith(('work/','scratch/')) else 0o400)
    # Keep production paths, policy and interpreter bootstrap outside the visible view.
    launcher=private/'launch'
    launcher.mkdir(mode=0o700)
    for name in ('local_compute.py','runtime.sb'):
        (launcher/name).write_bytes((BASE/name).read_bytes())
    env=dict(HOME=str(worker),TMPDIR=str(worker/'scratch'),LANG='en_US.UTF-8',PATH='/usr/bin:/bin')
    started=time.perf_counter_ns()
    with tempfile.TemporaryFile(dir=private) as out, tempfile.TemporaryFile(dir=private) as err:
        try:
            completed=subprocess.run([PYTHON,'-I','-S','-B','../launch/local_compute.py'],
                    input=program.encode('utf-8'),stdout=out,stderr=err,
                    env=env,cwd=worker,close_fds=True,start_new_session=True,timeout=30,check=False)
            code=completed.returncode
        except subprocess.TimeoutExpired:
            code=124
        elapsed=time.perf_counter_ns()-started
        out.seek(0); err.seek(0)
        stdout=out.read(); stderr=err.read()
        if not stdout.startswith(READY):
            raise RuntimeError('macOS worker failed to confirm isolation; no fallback: '+
                               stderr[:512].decode('utf-8',errors='replace'))
        stdout=stdout[len(READY):]
    recovered=_readback(worker)
    require(_readonly(files)==_readonly(recovered),'read-only view changed')
    committed=recovered if code==0 else files.copy()
    return dict(code=code,stdout=stdout.decode('utf-8',errors='replace'),
                stderr=stderr.decode('utf-8',errors='replace'),files=committed,
                accounting=dict(elapsed_ns=elapsed,input_bytes=sum(len(t.encode()) for t in files.values()),
                    output_bytes=len(stdout)+len(stderr),program_sha256=digest(program),
                    view_sha256=digest(files),working_copy_sha256=digest(committed),
                    committed=code==0))

def run(files:dict[str,str],program:str)->dict:
    """Fresh materialization. No credentials, shell, host project tree, API, or in-process fallback."""
    with tempfile.TemporaryDirectory(prefix='iv4-',dir='/private/tmp') as private:
        return _execute(Path(private),files.copy(),program)
