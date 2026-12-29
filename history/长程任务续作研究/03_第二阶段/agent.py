"""Run unrestricted research loops using the existing client. No archived control is imported."""
import sys,json,os,hashlib,re,time,subprocess
from pathlib import Path
from workspace import ROOT,load,Office
from prepare import sha,write,now
API=ROOT.parent/'02_模型接口'
sys.path.insert(0,str(API))
import gpt_api
MODEL='gpt-6.2-sol'
EFFORT='medium'
def strings(names):return {n:{'type':'string'} for n in names.split()}
def obj(attrs):return {'type':'object','properties':attrs,'required':list(attrs),'additionalProperties':False}
def arr(spec):return {'type':'array','items':spec}
SCHEMA=obj({'ops':arr({'type':'string'}),'brief':arr(obj(strings('id value doc note'))),
            **strings('ticket'),'queue':arr(obj(strings('id action')))})
def compact(d):return json.dumps(d,ensure_ascii=False,separators=(',',':'))
def atomic(p,d):
 if p.exists():raise FileExistsError(p)
 p.parent.mkdir(exist_ok=True,parents=True)
 tmp=p.with_suffix('.part')
 with tmp.open('x') as f:f.write(compact(d)+'\n')
 tmp.rename(p)
def digest(text):return hashlib.sha256(text.encode()).hexdigest()
def power():
 status=subprocess.run(['/usr/bin/pmset','-g','batt'],capture_output=True,text=True).stdout
 v=re.search(r'(\d+)%',status)
 if 'Battery Power' in status and v and int(v[1])<40:raise RuntimeError('Connect power to continue')
def validate(r):
 a=r['audit'];u=r['usage']
 assert a['base_instructions']==a['developer_instructions']=='' and a['authentication']=='chatgpt'
 assert a['isolated_dynamic_tools'] and a['per_call_ephemeral'] and a['local_transport_verified']
 assert a['tools_requested']==a['inherited_sources']==0 and a['effort']==EFFORT and r['model']==MODEL
 assert not set(a['agent_items'])-{'userMessage','agentMessage','reasoning'}
 assert a['binary_sha256']==load(API/'.audit/runtime.json')['sha256']
 assert r['choices'][0]['finish_reason']=='stop' and type(u['prompt_tokens'])==int
def call(prompt,path):
 body=gpt_api.payload(prompt,model=MODEL,effort=EFFORT,schema=SCHEMA)
 p=path/'request.json';q=path/'result.json'
 if q.exists():
    if load(p)!=body:raise RuntimeError('saved prompt mismatch')
    r=load(q)
 else:
    if p.exists():raise RuntimeError('inspect unresolved transport before retrying '+str(p))
    power();atomic(p,body)
    try:
        r=gpt_api.complete(body)
    except Exception as e:
        atomic(path/'transport.json',{'when':now(),'type':type(e).__name__,'no_fallback':True})
        raise
    atomic(q,r)
 validate(r)
 return r
def files(a):
 lines=['# 跟进简报','']
 for row in a.get('brief',[]):lines.append(' · '.join([row['id'],row['value'],row['doc']])+'\n'+row['note']+'\n')
 return {'brief':'\n'.join(lines),'queue':compact({'ticket':a.get('ticket',''),'queue':a.get('queue',[])})}
def render(instruction,log):
 # All results remain available by page number. Keep the active view below a normal turn's context.
 text='';dropped=[]
 for i in range(len(log)-1,-1,-1):
    if len(text)+len(log[i])>125000 and text:dropped.append(i+1)
    else:text=log[i]+text
 note=('早期检索记录 '+str(sorted(dropped))+' 已折叠，可按原结果页码 more 取回。\n' if dropped else '')
 return instruction+('\n先前检索（同一任务）：\n'+note+text if log else '')+'\n请继续，返回下一批检索操作，或一次交齐完整文件。'
def session(folder,desk,extra='',max_new=None):
 if (folder/'final.json').exists():return 0
 log=[];tokens_in=tokens_out=0;seconds=0;new=0
 instruction=desk.instructions()+extra
 while True:
    path=folder/('turn-%03d'%(len(log)+1))
    live=not (path/'result.json').exists()
    if live and max_new is not None and new>=max_new:return new
    prompt=render(instruction,log)
    r=call(prompt,path);new+=int(live)
    u=r['usage'];tokens_in+=u['prompt_tokens'];tokens_out+=u['completion_tokens'];seconds+=r['audit']['elapsed_seconds']
    a=json.loads(r['choices'][0]['message']['content'])
    if not a['ops']:
        texts=files(a)
        (folder/'brief.md').write_text(texts['brief'])
        (folder/'queue.json').write_text(texts['queue'])
        atomic(folder/'final.json',dict(start=desk.info(),turns=len(log)+1,new_input=tokens_in,output=tokens_out,
           seconds=round(seconds,4),answer=a,trace=desk.traces,attached=bool(extra),finished=now()))
        print('done',folder.parent.name,folder.name,len(log)+1,tokens_in,tokens_out,round(seconds,1),now(),flush=True)
        return new
    response=desk.request(a['ops'])
    log.append('操作 '+compact(a['ops'])+'\n'+response+'\n')
    z=path/'observation.txt'
    if z.exists():assert z.read_text()==response
    else:z.write_text(response)
def check():
 if not __debug__:raise RuntimeError('enable assertions')
 lk=load(ROOT/'tc.lock.json')
 for k,s in lk['files'].items():
    if sha(ROOT/k)!=s:raise RuntimeError(k+' changed')
 return lk
def run(n,mode='all'):
 lk=check();gpt_api.qualify()
 tasks=load(ROOT/'meta/tasks.json')
 number=0
 for code in lk['batches'][n-1]:
    t=tasks[code];base=ROOT/'out'/code
    for arm in ['v1','v2']+lk['order'][code]:
        if mode=='history' and arm not in ('v1','v2'):continue
        if mode=='final' and arm in ('v1','v2'):continue
        dest=base/arm
        if (dest/'final.json').exists():continue
        phase={'v1':0,'v2':1}.get(arm,2)
        previous=[{'brief':(base/k/'brief.md').read_text(),'queue':(base/k/'queue.json').read_text()} for k in ['v1','v2'][:phase]]
        desk=Office(t,phase,arm,previous)
        add=''
        if arm=='evidence':
            add=(ROOT/'supplement'/f'{code}.txt').read_text()
        number+=session(dest,desk,add,max_new=22-number)
        if number>=22:
            print('check usage before continuing',flush=True)
            return
 print('batch complete',n,mode,number,flush=True)
if __name__=='__main__':
 if sys.argv[1]=='verify':print('verified',len(check()['files']))
 else:run(int(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'all')
