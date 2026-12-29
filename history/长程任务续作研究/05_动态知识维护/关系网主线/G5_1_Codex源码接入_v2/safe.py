"""Runs only a byte-identical offline test copy. No global profile, login or inherited shell."""
import os, tempfile, shutil, subprocess, hashlib, socket, json, re, sys
from pathlib import Path
from contextlib import contextmanager
STAGE=Path(os.environ.get("G51_STAGE","/private/tmp/g51src_u3Qx6Mn0"))
EXE=STAGE/'official'
BRIDGE=None
PIN='dff4bebb18d09865a49a8175b4872cbeebeef752e60cdce0d061fa94ad5ab7bf'
HERE=Path(__file__).resolve().parent
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def check(test,why):
    if not test:raise RuntimeError(why)
def write(p,obj):
    with p.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=1);f.write('\n')
def ident():
    s=EXE.stat()
    return [sha(EXE),s.st_size,s.st_ino,s.st_mtime_ns]
def profile(home,port):
    check(re.fullmatch(r'/private/tmp/g51_[a-zA-Z0-9_]+/isolated',str(home)) and
          1024<port<=65535,'unexpected target')
    return f'''(version 1)
(allow default)
(deny file-read* (subpath "/Users") (subpath "/Applications") (subpath "/Volumes")
  (subpath "/private/var/root") (subpath "/private/var/folders") (subpath "/private/tmp")
  (subpath "/Library/Keychains") (subpath "/opt") (subpath "/usr/local"))
(deny file-write*)
(allow file-read-metadata (literal "/private/tmp") (literal "{home.parent}"))
(allow file-read* file-write* (subpath "{home}"))
(allow file-write-data (literal "/dev/null") (literal "/dev/tty") (subpath "/dev/fd"))
(deny network*)
(allow network-outbound (remote ip "localhost:{port}"))
(deny mach-lookup (global-name "com.apple.securityd") (global-name "com.apple.securityd.xpc")
 (global-name "com.apple.secd") (global-name "com.apple.security.agent")
 (global-name "com.apple.coreservices.launchservicesd"))
(deny process-exec)
(allow process-exec (literal "{home}/bin/codex") (literal "/bin/sh") (literal "/bin/bash")
 (literal "/bin/zsh") (literal "/bin/echo") (literal "/bin/cat") (literal "/bin/sleep")
 (literal "/usr/bin/printf") (literal "/usr/bin/env") (literal "/usr/bin/curl"))
'''
class Box:
    def __init__(self,root,port):
        self.top=root;d=root/'isolated';self.d=d
        for name in ['home','ch','bin','work','tmp','cache','conf','data','state']:
            (d/name).mkdir(mode=0o700,parents=True)
        self.exe=d/'bin/codex';self.work=d/'work';self.home=d/'ch'
        self.env={'HOME':str(d/'home'),'CFFIXED_USER_HOME':str(d/'home'),'CODEX_HOME':str(self.home),
                  'TMPDIR':str(d/'tmp')+'/', 'PATH':str(d/'bin')+':/usr/bin:/bin',
                  'SHELL':'/bin/bash','TERM':'dumb','LANG':'en_US.UTF-8','LC_ALL':'C',
                  'XDG_CACHE_HOME':str(d/'cache'),'XDG_CONFIG_HOME':str(d/'conf'),
                  'XDG_STATE_HOME':str(d/'state'),'XDG_DATA_HOME':str(d/'data'),
                  'NO_PROXY':'127.0.0.1','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null',
                  'DO_NOT_TRACK':'1','OTEL_SDK_DISABLED':'true'}
        policy=profile(d,port)
        if BRIDGE:
            port2,secret=BRIDGE
            check(1024<port2<=65535 and port2!=port and re.fullmatch('[a-f0-9]{48}',secret),'port')
            policy+=f'(allow network-outbound (remote ip "localhost:{port2}"))\n'
            self.env['CODEX_LAB_G51']=f'{port2}:{secret}'
        self.args=['/usr/bin/sandbox-exec','-p',policy]
        self.kw=dict(cwd=self.work,env=self.env)
        shutil.copyfile(EXE,self.exe)
        self.exe.chmod(0o500)
        check(sha(self.exe)==PIN and self.exe.stat().st_ino!=EXE.stat().st_ino,'copy pin mismatch')
        if EXE.name!='official':
            subprocess.run(['/usr/bin/codesign','--verify',str(self.exe)],check=True,env=self.env,cwd=self.work)
        else:subprocess.run(['/usr/bin/codesign','--verify','-R=anchor apple generic and certificate leaf[subject.OU] = "2DC432GLL2"',str(self.exe)],check=True,env=self.env,cwd=self.work)
    def cmd(self,*args,timeout=12):
        c=subprocess.run(self.args+list(map(str,args)),**self.kw,stdin=subprocess.DEVNULL,
              capture_output=True,timeout=timeout)
        return c
    def qualify(self):
        marker=self.top/'canary';marker.write_text('sentinel')
        inside=self.cmd('/bin/sh','-c','echo OK > ok; /bin/cat ok')
        check(inside.returncode==0 and inside.stdout.strip()==b'OK',('scratch',inside.returncode,inside.stderr[:300]))
        blocked=self.cmd('/bin/cat',marker)
        blocked_write=self.cmd('/bin/sh','-c','echo blocked > '+str(marker))
        check(blocked.returncode!=0 and not blocked.stdout and blocked_write.returncode!=0 and
            marker.read_text()=='sentinel','boundary failure')
        # Verify User tree denial using only our own research script, never client files.
        user=self.cmd('/bin/cat',Path(__file__).resolve())
        check(user.returncode!=0 and not user.stdout,'user tree visible')
        with socket.socket() as denied:
            denied.bind(('127.0.0.1',0));denied.listen(1);denied.setblocking(False)
            u='http://127.0.0.1:'+str(denied.getsockname()[1])+'/'
            resp=self.cmd('/usr/bin/curl','-q','-sS','--max-time','1',u)
            try:conn,_=denied.accept()
            except BlockingIOError:pass
            else:conn.close();raise RuntimeError('reached wrong listener')
            check(resp.returncode!=0,'loopback restriction')
        x=self.cmd(self.exe,'--version')
        check(x.returncode==0 and x.stdout.strip()==b'codex-cli 0.179.0',('version',x.returncode,x.stdout,x.stderr[:320]))
        return dict(binary=PIN,version='0.179.0',write_inside=True,deny_sibling_read=True,
                    deny_sibling_write=True,deny_user_read=True,deny_other_listener=True,
                    clean_environment=sorted(self.env))
@contextmanager
def box(port):
    initial=ident();check(initial[0]==PIN,'original changed')
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g51_') as t:
        root=Path(t)
        b=Box(root,port)
        yield b
    check(not root.exists() and ident()==initial,'cleanup or executable drift')
