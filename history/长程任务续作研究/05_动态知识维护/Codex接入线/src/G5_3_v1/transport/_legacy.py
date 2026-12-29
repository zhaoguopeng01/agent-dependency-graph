"""Pinned, pure controller definitions from the sealed G5.2 supplement.

Keep the original bodies for mechanical parity checks. Do not import the old
drivers, build tools, HTTP client, credential helpers or global log handles.
"""
import hashlib
import json
from pathlib import Path
import re
import shlex
from types import SimpleNamespace

# lab/isolated.py
def check(test,why):
    if not test:raise RuntimeError(why)

# lab/host.py
def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def hashb(b):return hashlib.sha256(b).hexdigest()
def digest(x):return hashb(js(x).encode())
def outs(obj):
    return {x['call_id']:x['output'] for x in obj['input'] if x.get('type')=='function_call_output'}

# lab/fee.py
MODEL='gpt-5.4-mini-2026-03-17'
CAP=3_000_000_000
ARM=1_500_000_000
MAX_OUT=3072
def require(x,reason):
    if not x:raise RuntimeError(reason)
def charge(u):
    t=u['input_tokens'];w=u.get('input_tokens_details',{}).get('cached_tokens',0);out=u['output_tokens']
    require(all(type(i) is int for i in (t,w,out)) and 0<=w<=t and 0<=out<=MAX_OUT,'invalid metering')
    return (t-w)*750+w*75+out*4500
def tally(log):
    entries={}
    for row in log:
        uid=row['id']
        if row['event']=='reserve':
            require(uid not in entries and 0<row['max']<=ARM,'duplicate reservation')
            entries[uid]=dict(arm=row['arm'],charge=row['max'],resolved=False)
        elif row['event']=='finish':
            earlier=entries[uid]
            require(earlier['arm']==row['arm'] and not earlier['resolved'],'bad funding entry')
            if row['charge'] is not None:
                require(0<=row['charge']<=earlier['charge'] and charge(row['usage'])==row['charge'],'incorrect billing')
                entries[uid]=dict(arm=row['arm'],charge=row['charge'],resolved=True)
        else:raise RuntimeError('unknown event')
    totals={k:sum(z['charge'] for z in entries.values() if z['arm']==k) for k in 'AD'}
    return dict(total=sum(totals.values()),arms=totals,unresolved=sum(not z['resolved'] for z in entries.values()),
                attempts=len(entries))
def amount(buf):
    return (len(buf)+32768)*750+MAX_OUT*4500
fee = SimpleNamespace(MAX_OUT=MAX_OUT, CAP=CAP, ARM=ARM)

# lab/funded.py
def payload(o):
    required={'model','stream','input','tools','tool_choice','parallel_tool_calls','reasoning','store','include'}
    check(required<=set(o) and set(o)<=required|{'prompt_cache_key','client_metadata','instructions'},'unknown request fields')
    check(o['model']==MODEL and o['reasoning']['effort']=='medium' and o['store'] is False and
          o.get('stream') and 'reasoning.encrypted_content' in o['include'],'unsupported session mode')
    p={k:v for k,v in o.items() if k not in {'prompt_cache_key','client_metadata'}}
    # Only the local client transport changes. No request metadata about the client
    # installation, account or local routing reaches OpenAI.
    p.update(stream=False,max_output_tokens=fee.MAX_OUT,service_tier='default')
    check(p['input']==o['input'] and p['tools']==o['tools'] and p.get('instructions')==o.get('instructions'),'model input rewritten')
    return p
def prepare(obj,row):
    p=payload(obj);buf=js(p).encode();back=json.loads(buf)
    check(back['input']==obj['input'] and back['tools']==obj['tools'] and back.get('instructions')==obj.get('instructions'),'bridge identity')
    row['forward']=dict(wire_sha=hashb(buf),bytes=len(buf),role_hash=digest(back['input']),
          tools_hash=digest(back['tools']),instructions=hashb(back.get('instructions','').encode()),
          zapped=sorted(set(obj)-set(p)),added=sorted(set(p)-set(obj)),stream=False,
          reasoning=back['reasoning'],tool_choice=back['tool_choice'],parallel=back['parallel_tool_calls'],
          tool_ids=sorted(outs(back)),count=len(back['input']))
    check(row['forward']['role_hash']==row['request']['input_hash'] and row['forward']['tools_hash']==row['request']['tool_hash'] and
        row['forward']['instructions']==row['request']['instructions'],'upstream mismatch')
    return buf
def read_command(l,args):
    """Defense in depth: accept only local read commands on the released text.
    Never rewrite a model command to obtain a passing score. Unexpected tool use stops.
    """
    check(set(args)<={'cmd','workdir','yield_time_ms','max_output_tokens','login','tty','shell','sandbox_permissions','justification','prefix_rule'}
          and args.get('sandbox_permissions','use_default')=='use_default' and
          args.get('workdir') in (None,'.',str(l.b.work)) and args.get('shell') in (None,'/bin/bash','/bin/sh','/bin/zsh'),'unavailable shell profile')
    cmd=args['cmd'];check(type(cmd) is str and len(cmd)<=1600 and not re.search(r'[<>\x60$\\\x00{}()]',cmd),'non-reading syntax')
    atoms=re.split(r'&&|\|\||[;|\n]',cmd)
    check(len(atoms)<15,'command length')
    accepted={'cat','ls','pwd','head','tail','wc','find','sed','grep','echo','printf'}
    for part in atoms:
        if not part.strip():continue
        words=shlex.split(part)
        tool=Path(words[0]).name
        check(tool in accepted and words[0] in {tool,'/bin/'+tool,'/usr/bin/'+tool},'only local readers')
        if tool=='find':
            check(all(v not in {'-delete','-exec','-execdir','-ok','-okdir','-fprint','-fls','-fprintf','-ls'} for v in words[1:]),'metadata only')
        if tool=='sed':
            check(len(words)>=4 and words[1]=='-n' and re.fullmatch(r'\d+(,\d+)?p',words[2]),'numeric line range only')
        for part in words[1:]:
            check(not ('..' in part or part.startswith(('/','~','@')) or '\n' in part or '\r' in part or
                       re.search(r'[&<>\x60$\\]',part)),'outside published workspace')
            if '/' in part:
                check(part.startswith(('evidence/','./evidence/','./')) and '//' not in part,'scope')
    return True
def operations(l,items,obj,row):
    exposed=set()
    for s in obj['tools']:
        if s['type']=='function':exposed.add((None,s['name']))
        else:
            check(s['type']=='namespace','network-capable service not allowed')
            for t in s['tools']:exposed.add((s['name'],t['name']))
    names_only=[]
    for z in items:
        if z['type'] in ('message','reasoning'):continue
        check(z['type']=='function_call','nonlocal output')
        args=json.loads(z['arguments']);name=z['name'];ns=z.get('namespace')
        check((ns,name) in exposed,'unexpected function')
        names_only.append([ns,name])
        if ns=='memories':
            check(not l.d and name in ('read','search','list'),'out of memory scope')
            x=args.get('path') or ''
            check(type(x) is str and '..' not in x and not x.startswith(('~','/')),'out of memory scope')
        elif ns is None:
            if name=='exec_command':read_command(l,args)
            elif name in ('submit_revision','read_public','g_evidence'):check(name in l.dynamic_names,'missing function')
            elif name in ('write_stdin','list_agent_models'):
                check(name=='list_agent_models' or args.get('chars','')=='','input not allowed')
            else:raise RuntimeError('unsupported local operation')
        else:raise RuntimeError('not a permitted local action')
    check(len(names_only)<=16,'tool batch limit')
    if names_only.count([None,'submit_revision'])>1:row['parallel_submissions']=True
    row['approved_calls']=names_only
original_ops = operations

# lab/verify_lab.py
def forward(q):
    o=q['request'];f=q['forward']
    assert f['instructions']==o['instructions'] and f['role_hash']==o['input_hash'] and f['tools_hash']==o['tool_hash']
    assert f['zapped']==['client_metadata','prompt_cache_key'] and f['added']==['max_output_tokens','service_tier']
    assert not f['stream'] and f['reasoning']==o['reasoning'] and f['reasoning']['effort']=='medium'
    assert f['tool_ids']==o['output_ids'] and f['count']==len(o['items'])
    assert q['role_hash']==o['input_hash'] and o['model']==MODEL and f['bytes']>25000
    assert set(o['transport_metadata_keys'])<=set('originator root_turn_id session_id thread_id turn_id x-codex-installation-id x-codex-turn-metadata x-codex-window-id'.split())

# suppl/profile_probe.py
def tools(o):
    live=[]
    for v in o['tools']:
        if v['type']=='function':live.append(v['name'])
        elif v['type']=='namespace':live.extend(v['name']+'.'+z['name'] for z in v['tools'])
        else:raise AssertionError('unexpected tool type')
    return live

# suppl/run_profile.py
EXPECTED={'A':60926550,'D':6696000}
BALANCE=1_500_000_000-max(EXPECTED.values())
prior = SimpleNamespace(EXPECTED=EXPECTED, BALANCE=BALANCE)

# recovery/drive.py
def fence(a,s,upper):
    assert a in ('A','D') and type(upper) is int and upper>0
    check(s['unknown']==0,'unreconciled reservation')
    check(all(0<=s['counts'][k]<=21 for k in 'AD') and s['counts']['A']>=1 and s['counts'][a]<21,'pair03 request cap')
    check(s['total']==sum(prior.EXPECTED.values())+sum(s['spent'].values()),'cross-book total')
    for k in 'AD':
        amt=s['spent'][k]+(upper if k==a else 0)
        check(0<=amt<=prior.BALANCE and amt+prior.EXPECTED[k]<=fee.ARM,'arm budget')
    check(s['total']+upper<=fee.CAP,'all attempts budget')

# recovery/client.py
native={'list','read','search'}
def local_abs(base,name):
    if type(name) is not str or not name.startswith('/'):return False
    if not re.fullmatch(r'/private/tmp/g52_[A-Za-z0-9_]+/isolated/ch/memories',str(base)):return False
    root=str(base)
    if not (name==root or name.startswith(root+'/')):return False
    if any(t in name for t in ('//','..','\0','\\','\r','\n','\t')) or len(name)>200:return False
    return Path(name).is_relative_to(base)
def safe_operations(l,items,obj,row):
    upstream=[];retained=[]
    for item in items:
        if item.get('type')=='function_call' and item.get('namespace')=='memories':
            a=json.loads(item['arguments']);x=a.get('path') or ''
            check(not l.d and item['name'] in native and type(x) is str,'only native memory reads in A')
            if local_abs(l.b.home/'memories',x):
                check(any(z.get('name')=='memories' and z['type']=='namespace' and
                     any(t.get('name')==item['name'] for t in z['tools']) for z in obj['tools']),'memory not available')
                retained.append(item)
                continue
        upstream.append(item)
    original_ops(l,upstream,obj,row)
    if retained:
        # Only the cross-check is split. The exact returned items are passed
        # to native Codex, including the invalid path, once and unchanged.
        row['expect_native_rejection']=[t['call_id'] for t in retained]
        row['approved_calls']=[[z.get('namespace'),z['name']] for z in items if z.get('type')=='function_call']
        check(len(row['approved_calls'])<=16,'tool batch limit')
