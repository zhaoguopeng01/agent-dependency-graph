"""Single paired qualification. Nothing outside main foreground turns reaches the API.
Retain complete native messages, tool names, schemas, policy and responses, including
prior tool calls; no answer routing or handcrafted prompt in this transport.
"""
from pathlib import Path
import json,sys,os,fcntl,re,shlex,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from host import *
from business import operate,score_facts
import fee
RECEIPTS=ROOT/'proof/04'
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
def transport(directory):
    def receive(l,o,m,row):
        check(l.jobs.get('paid') and not l.debug and m.get('thread_id')==l.r['main_thread'],'cannot meter this thread')
        buf=prepare(o,row)
        i=len(l.requests)-l.r['main_from']-1
        try:uid,response=fee.run(directory,l.arm,i,buf)
        except RuntimeError as e:
            if str(e).startswith('API rejected'):print(str(e),flush=True)
            raise
        row['billing_id']=uid
        row['usage']=response['usage']
        items=response['output']
        operations(l,items,o,row)
        print(l.arm,i+1,'release',row['phase'],'usage',row['usage']['input_tokens'],row['usage']['output_tokens'],
              'operations',[t[1] for t in row['approved_calls']],flush=True)
        return items,response['usage'],response['id']
    return receive
def test_transport(l,o,row):
    buf=prepare(o,row)
    check(not any(x and x.encode() in buf for x in l.forbidden) and b'client_metadata' not in buf and
          all(t['type'] in ('function','namespace') for t in o['tools']),'privacy or host tool')
    check(fee.amount(buf)<fee.ARM,'development ceiling')
def run(stage,directory,tag):
    from verify_lab import pre_live
    require_profile=pre_live()
    check(require_profile,'no offline qualification')
    check(re.fullmatch('pair[0-9][0-9]',tag),'fresh paired run')
    p=RECEIPTS/tag;p.mkdir(mode=0o700)
    details=[]
    for arm in ('A','D'):
        l=Lab(stage,arm,label='real-tag-v4',debug=False)
        try:
            operate(l,'tag',transport(directory),paid=True)
        except Exception as exc:
            err=dict(name=type(exc).__name__,stack=[[Path(s.filename).name,s.lineno] for s in traceback.extract_tb(exc.__traceback__)])
            l.r['stopped']=err
            print('stopped',arm,err,flush=True)
        data=json.dumps(l.r,ensure_ascii=False,indent=1)
        check(not any(z and z in data for z in l.forbidden),'unsafe record')
        (p/(arm+'.json')).write_text(data+'\n')
        details.append(l.r)
        if 'stopped' in l.r:break
    if len(details)==2:
        x,y=details
        check(x['origin']==y['origin'] and x['task']==y['task'] and x['history']['sha']==y['history']['sha']
              and score_facts_from(x)==score_facts_from(y),'unequal source')
        check(x['requests'][x['main_from']]['common_hash']==y['requests'][y['main_from']]['common_hash'],'first request differs')
    print('accounted',fee.tally([json.loads(r) for r in fee.LOG.read_text().splitlines()]) if fee.LOG.exists() else None,flush=True)
    return len(details)==2 and all('stopped' not in q for q in details)
def score_facts_from(r):return [(x['phase'],x['manifest']) for x in r['published']]
if __name__=='__main__':
    check(__debug__ and len(sys.argv)==4,'authorized paired invocation required')
    raise SystemExit(0 if run(sys.argv[1],Path(sys.argv[2]),sys.argv[3]) else 2)
