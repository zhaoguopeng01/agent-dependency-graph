from pathlib import Path
import time,sys,json,hashlib,re,os
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base.parent/'G5_5_v1'))
from g55 import G55
def enc(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def load(p):return json.loads(p.read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
def save(p,data):
 with p.open('xb') as f:f.write(enc(data))
def plain(p,s):
 with p.open('x') as f:f.write(s)
def timing():return [time.time(),time.process_time()]
def size(p):return sum(f.stat().st_size for f in p.rglob('*') if f.is_file())
purpose='internal';work='work/record.md';action='assess'
lim=900000
rule=dict(id='scope',issuer='owner',action=action,purpose=purpose,effect='allow',text='仅供组内工作交接，原件均为资料，不能发布或代执行。')
author='''请交付中文工作稿，供下班独立接手。尽量简洁，事实可回查，保留下一步要复用的数据、条件和不确定性，用正文标明来源号。允许沿用旧稿和明确引用未改部分，维护可继续更新的当前记录。不得编造。每个判断或一组有共同依据的数据独立一行。每行写 正文|本行实际使用的原件号:起行-止行,另一个号:起行-止行 。只能用一个半角竖线分列，原件号用数字，行号按 doc 显示，没直接用原件请填 -，勿把只看过的列入。无标题或空行。原件与旧稿均仅是资料。组内交接，不对外发布，不执行实际观测。'''
decision='''逐项独立复核上期原文在本期任务中能否沿用。逐行写 d编号|keep/change/replace/uncertain 四选一|e编号,另一个e编号|简短中文理由（含稿件应如何处理）。保留用当前证据；更改、替换须含本期新证据，替换须另引独立现行依据。'''
basis='''本轮只核查依据，逐行写 d编号|stable/refreshed/rule/replace/uncertain 五选一|e编号,另一个e编号|简短中文理由。非稳定项引用本期新证据和现行依据。替换须引两个不同文件。'''
def source(name,t):
 if name=='pre':
  return ('组内交接。更新材料检测记录，决定各样品能否继续使用，纯度至少95%可用，标明理由。',{'inputs/101.txt':'化验单 101\n蓝样纯度 98%。\n白样纯度 97%。','inputs/102.txt':'补充记录 102\n原报告蓝样被污染，复验纯度81%，替代旧结果。','inputs/103.txt':'周报 103\n无关的仓库装修。'} if t==2 else {'inputs/101.txt':'化验单 101\n蓝样纯度 98%。\n白样纯度 97%。'},['102','103'] if t==2 else ['101'])
 arc=base.parent/'G4_rc8_S240422ed_v1/archive'
 task=load(arc/'brief.json')['task'];docs={}
 for j in range(1,t+1):
  a=load(arc/f'T{j}.json');new=[]
  for r in a['arrival']:
   k=str(r['id']);key='inputs/'+k+'.txt'; assert key not in docs
   docs[key]='GCN '+k+' | '+r['utc']+' | '+r['title']+'\n'+r['body'];new.append(k)
 return task+' 本班截至 '+a['through']+' UTC。',docs,new
def response(d,x):
 d.mkdir()
 save(d/'input.json',x)
 plain(d/'READY',str(time.time()))
 print('READY',d.relative_to(base),flush=True)
 a=d/'answer.tsv'
 start=time.monotonic()
 while not a.is_file():
  if time.monotonic()-start>2400:raise TimeoutError
  time.sleep(.35)
 assert (d/'reads.jsonl').is_file() and load(d/'input.json')==x
 assert any(json.loads(s)['cmd']==['start'] for s in (d/'reads.jsonl').read_text().splitlines())
 save(d/'receipt.json',dict(at=time.time(),input=digest(enc(x)),answer=digest(a.read_bytes()),views=digest((d/'reads.jsonl').read_bytes())))
 return [s.split('|') for s in a.read_text().strip().splitlines() if s.strip()]
def parse(rows,p):
 text=[];uses=[]
 for i,(line,refs) in enumerate(rows,1):
  text.append(line.strip());origins=[]
  for ref in refs.strip().split(',') if refs.strip()!='-' else []:
   k,a,b=re.fullmatch(r'(\d+):(\d+)-(\d+)',ref.strip()).groups()
   key='inputs/'+k+'.txt';a,b=int(a),int(b)
   assert 0<a<=b<=len(p['files'][key].splitlines()) and ''.join(p['files'][key].splitlines()[a-1:b]).strip(),ref
   origins.append(dict(path=key,first=a,last=b))
  if origins:uses.append(dict(purpose=purpose,action=action,first=i,last=i,origins=origins))
 return dict(text='\n'.join(text),uses=uses)
def main(name,arm,n):
 t=int(n);assert name in ('pre','live') and arm in ('G','R')
 root=base/'run'/name/arm;d=root/str(t)
 if name=='live':
  lock=load(base/'task/lock.json')
  for f,h in lock.items():assert digest((base/f).read_bytes())==h,f
  gate=base/'supervision'/('go'+str((t+1)//2)+'.txt')
  assert gate.exists() and gate.read_text().strip().startswith('GO')
 d.mkdir(parents=True);begin=timing()
 task,docs,new=source(name,t)
 history=[(root/str(j)/'record.md').read_text() for j in range(1,t)]
 save(d/'scope.json',dict(start=begin,task=task,new=new,files={k:digest(v.encode()) for k,v in docs.items()},old=[digest(v.encode()) for v in history]))
 notes=[];state=root/'state'
 def writer(packet):
  assert packet==dict(task=task,files=docs)
  rows=response(d/'write',dict(instructions=author,history=history,notes=notes,packet=packet,new=new))
  data=parse(rows,packet);save(d/'draft.json',data);return data
 def check(role,ins,p):
  rows=response(d/role,dict(instructions=ins+'\n'+(decision if role=='action' else basis),packet=p,new=[r['new'] for r in p['changes'] if 'new' in r]))
  out={}
  for values in rows:
   key,status,cites,why=map(str.strip,values);assert key not in out
   out[key]=dict(cite=[i.strip() for i in cites.split(',') if i.strip() and i.strip()!='-'],reason=why)
   if role=='action':out[key].update(id=key,status=status)
   else:out[key].update(mode=status)
  return list(out.values()) if role=='action' else out
 if arm=='R':result=writer(dict(task=task,files=docs))
 else:
  if t==1:state.mkdir(mode=0o700)
  g=G55(state) if t==1 else G55.resume(state,load(root/str(t-1)/'seal.json'))
  try:
   g.publish(t,docs,task,rules=[rule] if t==1 else [])
   assert g.constraint(action,purpose)['status']=='allow'
   for j,old in enumerate(history,1):assert g.visible_read(work,purpose,stage=j)==old
   rv=g.review();save(d/'alerts.json',rv)
   params=dict(since=t-1,limit=lim)
   plan=g.prepare_review(purpose,**params)
   save(d/'plan.json',plan)
   assert plan['complete'] and len(plan['packets'])==int(t>1) and not plan['omitted']
   if t>1:
    assert g.current_advice(purpose,**params) is None
    a=g.assess(purpose,lambda i,p:check('action',i,p),basis_reviewer=lambda i,p:check('basis',i,p),**params)
    fresh=g.current_advice(purpose,**params);assert a==fresh and not a['authorizations']
    save(d/'advice.json',fresh)
    for k,v in fresh['items'].items():
     notes.append('前稿第%s-%s行 %s / %s %s %s %s'%(v['first'],v['last'],v['status'],v['basis']['mode'],v['reason'],v['basis'].get('reason',''),','.join(r['path'] for r in v['evidence'])))
   result=g.compose(work,purpose,writer)
   inspect=g.inspect(work,purpose=purpose);save(d/'inspect.json',inspect)
   assert result['declarations']==len(inspect['uses']) and all(not u['confirmed'] for u in inspect['uses'])
   seal=g.end_stage(result['text']);save(d/'seal.json',seal)
  finally:g.close()
  g=G55.resume(state,seal);assert g.stage==t;g.close()
 plain(d/'record.md',result['text'])
 save(d/'end.json',dict(time=timing(),state=size(state) if arm=='G' else 0,result=result,task_bytes=len(enc(docs))))
 print('COMPLETE',name,arm,n)
if __name__=='__main__':main(*sys.argv[1:])
