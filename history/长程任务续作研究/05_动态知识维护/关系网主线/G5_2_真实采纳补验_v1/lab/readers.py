"""Symmetric read-only policy. A native Codex PreToolUse denial is a tool
failure, not a model outage. This module never makes a network request."""
from pathlib import Path
import sys,re,shlex,json,os,contextlib
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'lab'),str(Path(__file__).resolve().parents[1])]
from host import Lab,check,js,fp,hashb,outs,shell,say,call,normal
import funded
REASON='Reader unavailable in this read-only experiment. Use the listed readers or read_public.'
class ReadOnlyLab(Lab):
    """Add one reviewed, blocking hook to the temporary foreground home only.
    A tool response, including a refusal, must have an exact matching call.
    Nothing is rewritten on either side of the Responses transport.
    """
    def install_reader(self):
        check(self.rpc is None and self.b.home==self.b.d/'ch' and self.b.d.parent.parent==Path('/private/tmp'),'lab scope')
        self.permits=self.b.home/'approved-readers'
        self.permits.touch(mode=0o600,exist_ok=False)
        config=self.b.home/'config.toml'
        check(not config.is_symlink() and config.is_file() and '[[hooks.' not in config.read_text(),'fresh config required')
        # No shell interpolation of model arguments. Only exact application-generated
        # IDs are eligible. Native Codex applies the hook before creating a process.
        response=js(dict(hookSpecificOutput=dict(hookEventName='PreToolUse',
                        permissionDecision='deny',permissionDecisionReason=REASON)))
        script=('/usr/bin/grep -F -q -f '+shlex.quote(str(self.permits))+
                ' || /usr/bin/printf "%s\\n" '+shlex.quote(response))
        declaration=('\n[[hooks.PreToolUse]]\nmatcher = "^Bash$"\n[[hooks.PreToolUse.hooks]]\n'
                   'type = "command"\ncommand = '+json.dumps(script)+'\ntimeout = 5\n')
        with config.open('a') as f:f.write(declaration)
        def inspect(trust):
            out=self.rpc.ask('hooks/list',dict(cwds=[str(self.b.work)]))['data']
            check(len(out)==1 and not out[0].get('errors') and len(out[0]['hooks'])==1,'sole local hook')
            hook=out[0]['hooks'][0]
            check(hook['enabled'] and not hook.get('async') and hook.get('command')==script and
               hook['sourcePath']==str(config) and hook['matcher']=='^Bash$' and
               hook['key']==str(config)+':pre_tool_use:0:0' and
               hook['trustStatus'].lower()==trust,'hook identity')
            return hook
        try:
            super().start()
            h=inspect('untrusted')
        finally:self.stop()
        with config.open('a') as f:f.write('\n[hooks.state.'+json.dumps(h['key'])+']\ntrusted_hash = '+json.dumps(h['currentHash'])+'\n')
        super().start()
        z=inspect('trusted')
        check(h['currentHash']==z['currentHash'],'changed hook')
        self.locked=hashb(config.read_bytes())
        self.r['reader']={'profile':fp(normal(script)),'config':self.locked,'trusted':True,'commands':[]}
        self.decisions={};self.checked=set()
    def start(self):
        if self.jobs.get('foreground_only') or ('native_generation' in self.jobs and self.jobs['native_generation']==False):
            self.install_reader()
        else:super().start()
    def guard(self,items,obj,row):
        check(self.locked==hashb((self.b.home/'config.toml').read_bytes()),'profile changed')
        allowed=[];declined=[];add=[]
        for z in items:
            if z.get('type')!='function_call' or z.get('namespace') or z.get('name')!='exec_command':
                allowed.append(z);continue
            check(any(t.get('name')=='exec_command' and t['type']=='function' for t in obj['tools']),'tool unavailable')
            a=json.loads(z['arguments']);cid=z['call_id']
            check(re.fullmatch(r'call_[a-zA-Z0-9_-]{5,100}',cid) and cid not in self.decisions,'duplicate or missing command id')
            # No privilege, arbitrary interpreter or workspace change. The native
            # refusal path is reserved for ordinary reader syntax only.
            check(type(a) is dict and set(a)<={'cmd','workdir','yield_time_ms','max_output_tokens','login','tty','shell','sandbox_permissions','justification','prefix_rule'} and
                  a.get('workdir') in (None,'.',str(self.b.work)) and a.get('shell') in (None,'/bin/bash','/bin/sh','/bin/zsh') and
                  a.get('sandbox_permissions','use_default')=='use_default' and not a.get('tty') and
                  type(a.get('cmd')) is str and 0<len(a['cmd'])<=1600 and '\0' not in a['cmd'],'command scope')
            approved=True
            try:funded.read_command(self,a)
            except (RuntimeError,ValueError,IndexError):
                approved=False
                declined.append(cid)
            if approved:add.append(cid);allowed.append(z)
            self.decisions[cid]=dict(id=cid,approved=approved,sha=fp(a['cmd']),phase=row['phase'])
            self.r['reader']['commands'].append(self.decisions[cid])
        funded.operations(self,allowed,obj,row)
        row['reader_denials']=declined
        if declined and sum(x['type']=='function_call' and x['name']=='submit_revision' for x in items):
            row['mixed_with_declined']=True
        self.permits.write_text(''.join('"tool_use_id":"'+cid+'"\n' for cid in sorted(add)))
    def receive_receipts(self,o):
        for cid,content in outs(o).items():
            if cid in self.checked or cid not in self.decisions:continue
            denial=str(content).strip().rstrip('.')==('Command blocked by PreToolUse hook: '+REASON).rstrip('.')
            detail=self.decisions[cid]
            check(detail['approved']!=denial,'native denial missing or valid reader rejected')
            detail.update(receipt=fp(content),denied=denial)
            self.checked.add(cid)
    def stop(self):
        rpc=self.rpc
        super().stop()
        if rpc is None or not hasattr(self,'decisions'):return
        expected='ERROR codex_core::tools::router: error=Command blocked by PreToolUse hook: '+REASON.rstrip('.')
        logged=[re.sub(r'\x1b\[[\d;]*m','',s).strip() for s in rpc.err if 'ERROR' in s]
        denials=sum(s.endswith(expected) for s in logged)
        prior=self.r['exits'][-1]
        known=sum(q.get('denied',False) for q in self.decisions.values())
        prior.update(matched_reader_denials=denials,unexplained_after_reader_check=len(logged)-denials)
        check(known==denials==prior['unexpected_errors']==len(logged),'different native error or missing reader receipt')
    def validate(self):
        super().validate()
        check(self.checked==set(self.decisions),'unobserved tool results')
        made={a['id'] for a in self.r['rpc'] if a['kind']=='commandExecution' and a['method']=='item/started'}
        check(all(cid not in made for cid,x in self.decisions.items() if not x['approved']),'non-reader started')

def probe(stage,arm,debug=False):
    l=ReadOnlyLab(stage,arm,label='reader-v4-test',debug=debug)
    l.jobs['foreground_only']=True
    with l.run():
        if l.d:
            from channel import attach,put
            attach(l);put(l,1,{'title.txt':'visible material'})
        else:(l.b.work/'evidence/title.txt').write_text('visible material')
        l.start();l.open()
        items=[shell('cat evidence/title.txt'),shell('rg --files evidence'),shell('ls evidence'),shell('cat evidence/title.txt')]
        groups=[[items[0]],[items[1]],[items[2],shell('sort evidence/title.txt')],[items[3]],[say('Finished.')]]
        def sequence(l,o,m,row):
            l.receive_receipts(o)
            row['phase']=1
            out=groups.pop(0)
            l.guard(out,o,row)
            return out
        l.policy=sequence
        l.act('Read only previously released evidence.')
        check(not groups,'reader checks unfinished')
        check([v['denied'] for v in l.r['reader']['commands']]==[False,True,False,True,False],'decisions')
        check(all('visible material' in str([outs(o).get(t['call_id']) for o,m in l.requests]) for t in (items[0],items[-1])),'reader unavailable')
    return l.r
if __name__=='__main__':
    assert __debug__
    for arm in ('A','D'):
        r=probe(sys.argv[1],arm)
        print(arm,r['cleanup'],[(x['approved'],x['denied']) for x in r['reader']['commands']],flush=True)
        if len(sys.argv)>2:
            assert re.fullmatch('[a-z0-9_]{1,20}',sys.argv[2])
            path=Path(__file__).resolve().parents[1]/'proof/06'/sys.argv[2]
            path.mkdir(exist_ok=True)
            with (path/(arm+'.json')).open('x') as f:json.dump(r,f,ensure_ascii=False,indent=1)

