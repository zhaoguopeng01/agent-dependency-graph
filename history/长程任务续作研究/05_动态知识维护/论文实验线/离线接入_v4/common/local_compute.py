"""Trusted, one-shot Python bootstrap on macOS. Enter a restrictive child policy before reading stdin.
No code from the submitted work is imported during setup. Requires -I -S -B and a disposable root.
"""
import sys,os,ctypes,resource
from pathlib import Path
def enter():
    if sys.platform!='darwin' or not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise RuntimeError('macOS child requires -I -S -B')
    root=Path.cwd().resolve()
    if not (root.name=='worker' and all((root/d).is_dir() and (root/d).resolve()==root/d for d in ('work','scratch','inputs'))):
        raise ValueError('need a disposable worker')
    os.umask(0o077)
    for mode,cap in ((resource.RLIMIT_CORE,0),(resource.RLIMIT_CPU,12),(resource.RLIMIT_FSIZE,33554432),(resource.RLIMIT_NOFILE,64)):
        resource.setrlimit(mode,(cap,cap))
    data=Path(__file__).with_name('runtime.sb').read_bytes()
    # The OS function sets an irreversible process-local policy; the parent is unchanged.
    server=ctypes.CDLL('/usr/lib/libsandbox.dylib',use_errno=True)
    init=server.sandbox_init_with_parameters
    init.argtypes=[ctypes.c_char_p,ctypes.c_uint64,ctypes.POINTER(ctypes.c_char_p),ctypes.POINTER(ctypes.c_char_p)]
    init.restype=ctypes.c_int
    pairs=(ctypes.c_char_p*7)(b'BOX',bytes(root),b'WORK',bytes(root/'work'),b'SCRATCH',bytes(root/'scratch'),None)
    msg=ctypes.c_char_p()
    code=init(data,0,pairs,ctypes.byref(msg))
    if code:raise RuntimeError(('sandbox not active',ctypes.get_errno(),msg.value))
if __name__=='__main__':
    enter()
    os.write(1,b'iv4-child-restricted\n')
    program=sys.stdin.buffer.read()
    sys.argv=['offline-compute']
    exec(compile(program,'<offline-compute>','exec'),{'__name__':'__main__'})
