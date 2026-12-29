"""Development ablations after synthetic examples. Does not alter the original caller."""
from engine import *
import copy
class Guarded(Base):
 def step(self,e):
  self.last=blank()
  for k in e['scope']:
   a=e['round']+'/'+k;old=self.state['board'].get(a)
   self.ops['board']+=1;b=board(e,k,old)
   if old==b and e['type']!='yank':continue
   self.ops['live']+=1;self.ops['todo']+=1
   l=pin(e,k,b,self.state['live'].get(k));q=pending(e,k,b,l,self.state['todo'].get(k))
   self.put('board',a,b);self.put('live',k,l);self.put('todo',k,q)
  return self.last
def checked(xs,parser=feed):
 """A conditional instruction alerts the reviewer; no automatic exclusion until resolved.
 Limited to opener replies. Do not erase explicit current exclusions in mixed texts."""
 seen={}
 def passing():
  for x in xs:
   seen[x['id']]=x
   yield x
 for e in parser(passing()):
  if e['type']=='notice':
   x=seen[e['id']];r=e['round'];text=x['top'].split('\n\nOn ')[0]
   if re.search(r'\b(if|unless|provided that|subject to|depending on|in case|assuming|would|might|possibly)\b|\?',text,re.I):
    sentences=re.split(r'(?<=[.!?])\s+',text)
    accept=[]
    for s in sentences:
     if re.search(r'\b(if|unless|provided that|subject to|depending on|in case|assuming|would|might|possibly)\b|\?',s,re.I):continue
     accept.extend(excludes(' '.join(s.split()),e['candidates'],[]))
    accept=sorted(set(accept)&set(e['excluded']))
    e={**e,'type':'notice' if accept else 'note','scope':accept,'excluded':accept,
      'warnings':e['warnings']+['review conditional scope']}
  yield e
def tests():
 s=read('audit/adverse/synthetic.json')
 for i,clause,should in [('unless','amazon will be excluded unless resolved.',False),
 ('direct','amazon will be excluded from this release due to bugs found.',True),
 ('question','amazon is excluded?',False),
 ('two','amazon is excluded. If necessary I will send a follow-up.',True),
 ('second','amazon is excluded from this vote. slack will be excluded if tests fail.',True)]:
  z=copy.deepcopy(s['if_only']);z['mail'][-1]['top']=clause
  if should:
   z['expected']['board']['A/amazon']='OUT';z['expected']['todo']['amazon']='A/OUT'
  if i=='second':
   z['mail'][0]['top']+='\nhttps://pypi.org/project/apache-airflow-providers-slack/3.0.0rc1/'
   z['expected']['board']['A/slack']='DRAFT'
  s[i]=z
 res={}
 for name,z in s.items():
  res[name]={}
  for trigger in [feed,checked]:
   a=list(trigger(z['mail']))
   for m,C in {**METHODS,'I+':Guarded}.items():
    model=C()
    for e in a:model.step(e)
    res[name][m+'/'+trigger.__name__]=dict(match=z['expected']==model.state,delta=diff(z['expected'],model.state),alert=a[-1]['warnings'])
  print(name,[k for k,d in res[name].items()if not d['match']])
 save('eval/boundary.json',res)
 assert list(checked(rows()))==list(feed(rows()))
 print('real stream unchanged')
if __name__=='__main__':tests()
