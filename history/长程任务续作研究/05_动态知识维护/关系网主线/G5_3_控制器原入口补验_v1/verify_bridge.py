"""Differential replay of just the old request-size site. Python -I -B; never import a paid driver."""
import ast, fcntl, hashlib, json, os, re, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):
    raise SystemExit('Use python3 -I -B')
HERE=Path(__file__).resolve().parent
LINE=HERE.parent
PRIOR=LINE/'G5_2_真实采纳补验_v1'
CURRENT=LINE/'G5_3_v1'
FEE='lab/fee.py'
PROFILE='suppl/run_profile.py'
def hd(b):return hashlib.sha256(b).hexdigest()
def sha(path):return hd(path.read_bytes())
def source_gate():
    pins={PRIOR/FEE:'01d1657c7b2ef383abfd25585e766e6852e226ea8529d06e650f493a2f8c1578',
          PRIOR/PROFILE:'61cda272075c5ec5267e63509653dc1f05fbe17858107b791462f1ae45e96cf2',
          LINE/'登记快照_v26.json':'84e8983c55c23ddf350897d8625679e2c01493bdcfdb40eca7c5dc92ac6471b3',
          HERE/'fee_and_profile.patch':'e064dea1170a89f53e6aa813da4ca150b3ad152a0364a908d2b643413906c4f3',
          HERE/'request_bound.py':'e9670b7f8e0615715195e92f60ee8a402d24b60fddecc2c41ba66edd5156f396',
          CURRENT/'SHA256SUMS':'206711f60c396b55374a5b16f381273ff54089aa4d1fbbb377ac1fd13fe8cba4'}
    for line in (CURRENT/'SHA256SUMS').read_text().splitlines():
        h,n=line.split('  ',1)
        if n.startswith('transport/'):pins[CURRENT/n]=h
    for path,h in pins.items():assert path.resolve()==path and sha(path)==h
    return len(pins)

def disallow_calls(event,args):
    if event.startswith(('socket.','subprocess.','os.exec','os.spawn','os.posix_spawn','os.system')):
        raise AssertionError('External operations disabled')
sys.addaudithook(disallow_calls)
source_gate()
sys.path[:0]=[str(HERE),str(CURRENT)]
from transport import _legacy as old, replay53
from transport.controller53 import sample_request
from transport._meter import Context, check, wire_limit
import request_bound
assert Path(request_bound.__file__).resolve()==HERE/'request_bound.py'

def patches(originals):
    # Strict application of each unified hunk in memory; no filesystem edit.
    lines=(HERE/'fee_and_profile.patch').read_text().splitlines(keepends=True)
    edited={}
    while lines:
        assert lines[0].startswith('--- a/')
        name=lines.pop(0)[6:].strip()
        assert name in originals and name not in edited and lines.pop(0).strip()=='+++ b/'+name
        rows=originals[name].splitlines(keepends=True)
        shift=0
        while lines and lines[0].startswith('@@ '):
            i,m,j,n=map(int,re.fullmatch(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@',lines.pop(0).strip()).groups())
            old_lines=[];new_lines=[]
            while lines and not lines[0].startswith(('--- a/','@@ ')):
                row=lines.pop(0)
                assert row[0] in ' +-'
                if row[0]!='+':old_lines.append(row[1:])
                if row[0]!='-':new_lines.append(row[1:])
            assert (m,n)==(len(old_lines),len(new_lines))
            assert i+shift==j and rows[j-1:j-1+m]==old_lines
            rows[j-1:j-1+m]=new_lines
            shift+=n-m
        edited[name]=''.join(rows)
        ast.parse(edited[name])
    assert set(edited)==set(originals)
    return edited

def function(nodes,name):
    found=[node for node in nodes if type(node) is ast.FunctionDef and node.name==name]
    assert len(found)==1
    return found[0]

def fragment(source):
    # Compile no CLI, credentials, imports from the old harness, networking or other functions.
    f=ast.parse(source[FEE]).body
    pieces=[function(f,n) for n in ('require','digest','charge','tally','amount','run')]
    assert not any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id in ('key','preflight') for z in pieces for x in ast.walk(z))
    assert not any(isinstance(x,ast.Name) and x.id in ('http','ssl') for z in pieces for x in ast.walk(z))
    prof=ast.parse(source[PROFILE]).body
    invoke=function(function(prof,'transport').body,'invoke')
    start=next(i for i,x in enumerate(invoke.body) if ast.unparse(x)=='cap(a, i, ledger, buf)')
    stop=next(i for i,x in enumerate(invoke.body) if isinstance(x,ast.Assign) and ast.unparse(x.targets[0])=='(uid, result)')
    assert stop-start in (1,2)
    step=ast.parse('def step(directory,a,i,ledger,buf,report_for_wire):\n    return uid,result').body[0]
    step.body=invoke.body[start:stop+1]+step.body
    def module(nodes):return compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),'<local size replay>','exec')
    return module(pieces),module([function(prof,'cap'),step])

def listed(file):
    return [json.loads(s) for s in file.read_text().splitlines()]

class Exercise:
    def __init__(self,program,ledger,observed=None):
        assert not ledger.exists()
        ledger.touch(mode=0o600,exist_ok=False)
        self.path=ledger
        self.received=[]
        self.denials=[]
        def receive(directory,body):
            assert directory is None and type(body) is bytes
            rec=listed(ledger)[-1]
            assert rec['event']=='reserve' and rec['sha']==hd(body) and rec['bytes']==len(body)
            assert rec['max']==old.amount(body)
            self.received.append((rec['arm'],rec['index'],len(body),hd(body)))
            usage=(observed or {}).get((rec['arm'],rec['index']),dict(input_tokens=10000,output_tokens=20))
            return dict(simulated=True),dict(id='local_'+str(rec['id']),model=old.MODEL,status='completed',
                                              service_tier='default',usage=usage)
        env=dict(os=os,fcntl=fcntl,json=json,hashlib=hashlib,datetime=datetime,timezone=timezone,LOG=ledger,
                 CAP=old.CAP,ARM=old.ARM,MAX_OUT=old.MAX_OUT,MODEL=old.MODEL,send=receive)
        exec(program[0],env)
        self.fee=SimpleNamespace(**{k:env[k] for k in ('run','tally','amount','ARM','CAP','LOG')})
        assert self.fee.run.__globals__['send'] is receive
        c=SimpleNamespace(listed=listed)
        scope=dict(fee=self.fee,sha=sha,check=check,c=c,OLD=PRIOR/'proof'/'04'/'budget.jsonl',
                   INITIAL='688064e6595e753c9b72c29784f86e66ad03be7049bc5fe051cfbfa014a03f73',
                   EXPECTED=old.EXPECTED,BALANCE=old.BALANCE)
        exec(program[1],scope)
        self.step=scope['step']
    def call(self,a,i,buf,provider):
        return self.step(None,a,i,self.path,buf,provider)
    def deny(self,reason,a,i,buf,provider,*,direct=False):
        before=(sha(self.path),list(self.received))
        try:
            if direct:self.fee.run(None,a,i,buf,context_report=provider(buf) if provider else None)
            else:self.call(a,i,buf,provider)
        except RuntimeError as e:
            assert str(e)==reason,(str(e),reason)
        else:raise AssertionError('negative control accepted')
        assert before==(sha(self.path),self.received)
        self.denials.append(reason)

def report(buf):
    return Context(hd(buf),10000,262144)
def encode(obj):
    return old.js(old.payload(obj)).encode()

def run_blind(temp,legacy,patched,docs):
    controls=Exercise(legacy,temp/'unmodified')
    trial=Exercise(patched,temp/'corrected')
    track={}
    for a in ('A','D'):
        doc=docs[a]
        rows=doc['requests'][doc['main_from']:]
        for i,row in enumerate(rows):
            obj=replay53.synthesize(a,row); buf=encode(obj)
            assert len(buf)==row['forward']['bytes'] and hd(buf)!=row['forward']['wire_sha']
            if len(buf)>190000:
                assert (a,i,len(buf),len(obj['input']))==('D',12,190174,95)
                controls.deny('limit',a,i,buf,report)
            else:controls.call(a,i,buf,report)
            trial.call(a,i,buf,report)
            assert trial.received[-1]==(a,i,len(buf),hd(buf))
        track[a]=len(rows)
    assert track==dict(A=12,D=13)
    assert len(controls.received)==24 and len(trial.received)==25
    assert controls.received==trial.received[:24]
    def untime(x):
        return [{k:v for k,v in r.items() if k!='utc'} for r in listed(x.path)]
    assert untime(controls)==untime(trial)[:48]
    assert all(x.fee.tally(listed(x.path))['unresolved']==0 for x in (controls,trial))
    return dict(sizes=track,unchanged_received=len(controls.received),unchanged_stopped='D13_limit',
                patched_received=len(trial.received),matching_ledger_rows_except_time=48,
                final=dict(bytes=trial.received[-1][2],synthetic_sha=trial.received[-1][3],
                           items=95,simulated_reserve=listed(trial.path)[-2]['max']))
def tests(temp,patched):
    for a in 'AD':
        x=Exercise(patched,temp/('checks'+a))
        buf=encode(sample_request(a,target_bytes=190174,native_fixture=True))
        x.deny('missing context reporter',a,0,buf,None)
        x.deny('context_unverified',a,0,buf,None,direct=True)
        x.deny('context_unverified',a,0,buf,lambda b:None)
        x.deny('context_unverified',a,0,buf,lambda b:Context('other',10000,262144))
        x.deny('context_unverified',a,0,buf,lambda b:Context(hd(b),True,262144))
        x.deny('context_length',a,0,buf,lambda b:Context(hd(b),10000,13071))
        x.deny('context_over_reservation',a,0,buf,lambda b:Context(hd(b),len(b)+32769,262144))
        x.deny('wire_type',a,0,bytearray(buf),report)
        x.deny('transport_bytes',a,0,b'',report,direct=True)
        x.deny('transport_bytes',a,0,b'0'*4000001,report,direct=True)
        x.deny('budget gate',a,0,b' '*3809826+buf,report,direct=True)
        x.deny('equal cap',a,0,b' '*3809826+buf,report)
        x.deny('trial request cap',a,21,buf,report)
        x.deny('limit',a,-1,buf,report,direct=True)
        x.deny('limit',a,24,buf,report,direct=True)
        x.deny('model profile',a,0,buf.replace(b'medium',b'low'),report)
        x.deny('privacy check failed',a,0,buf.replace(b'Offline',b'/Users/'),report)
        assert not listed(x.path)
        for i,size in enumerate((189999,190000,190001,190174)):
            body=encode(sample_request(a,target_bytes=size,native_fixture=True))
            x.call(a,i,body,lambda b:Context(hd(b),10000,13072))
            assert x.received[-1]==(a,i,size,hd(body))
        x.deny('trial request cap',a,3,buf,report)
        assert len(x.received)==4 and len(x.denials)==18
        assert x.fee.tally(listed(x.path))['unresolved']==0
    return dict(negative_per_arm=len(x.denials),positive_sizes_per_arm=[z[2] for z in x.received])
def main():
    assert sys.argv[1:] in ([],['--record'])
    initial=source_gate()
    replay53.verify_sources()
    docs,prev=replay53.archive()
    orig={name:(PRIOR/name).read_text() for name in (FEE,PROFILE)}
    rev=patches(orig)
    new,oldrun=fragment(rev),fragment(orig)
    with tempfile.TemporaryDirectory(prefix='size53_') as d:
        temp=Path(d)
        cases=run_blind(temp,oldrun,new,docs)
        boundaries=tests(temp,new)
    assert not temp.exists()
    assert source_gate()==initial
    assert prev==replay53.archive()[1]
    out=dict(archive_checked=initial,archived_attempts=prev['charged'],archived_nanoUSD=prev['nanoUSD'],
             sizes=cases,boundary=boundaries,applied_to_original=False,excerpt_only=True,
             carrier='in-memory stub, synthetic context',client_runs=0,real_calls=0,real_charge_nanoUSD=0)
    result=HERE/'result.json'
    if sys.argv[1:]:
        with result.open('x') as fh:json.dump(out,fh,indent=2);fh.write('\n')
    else:
        assert json.loads(result.read_text())==out
        for line in (HERE/'SHA256SUMS').read_text().splitlines():
            h,n=line.split('  ',1)
            assert Path(n).name==n and (HERE/n).resolve()==HERE/n and sha(HERE/n)==h
    print(json.dumps(out))
if __name__=='__main__':main()

