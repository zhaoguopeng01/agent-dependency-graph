"""An independent calculation of the 38 numeric fields from released snapshots.
Route meanings and selected anchors are human-interpreted values and need blind review.
No model invocation.
"""
from pathlib import Path
import json,hashlib,math,re,statistics as st
from prepare import D,read,sha,write
from revision_sources import make
from revision_run import FILE,ARMS,verify,loc
import revision_prepare as prep
from revision_tasks import SPECS
from recheck import savecsv
LOCK='a047da50a8fcb5df01227bf3216a3a3529ccc7355df83051857f4b760388d329'
def recalc(cs):
 def line(k,offset,doc='A'):
    snapshot=next(r for r in reversed(cs['R'+str(k)]) if r['doc']==doc)
    return dict(zip(snapshot['positions'],snapshot['text'].splitlines()))[offset]
 def numbers(k,offset,doc='A'):
    return list(map(float,re.findall(r'\d+(?:\.\d+)?',line(k,offset,doc))))
 out={}
 counts=[int(line(1,j).split(':')[1].split()[0])for j in range(832,840)];l,h=numbers(1,818)
 out['R1']=[numbers(1,815)[1],h-l+1,sum(counts),counts[-1]]
 out['R2']=[numbers(2,7)[-1],3*numbers(2,3)[-1],numbers(2,23)[0],numbers(2,15)[0]]
 trial=line(3,352).split('：')[-1].split('、')
 out['R3']=[numbers(3,59)[-1],numbers(3,300)[1],len(trial),int('正在跑' not in line(3,362))]
 rows=[numbers(4,i)for i in range(7,17)]
 pending=[r[3]for r in rows]
 k=float(re.search(r'(\d+)k',line(4,54,'B'))[1])
 out['R4']=[sum(r[4]for r in rows),sum(pending),max(pending)*pending.count(max(pending)),1000*k]
 out['R5']=[numbers(5,2,'C')[-1],numbers(5,3,'C')[0],*numbers(5,2,'D')]
 trials=numbers(6,7)[1:4]
 out['R6']=[trials[1],max(trials)-min(trials),round(numbers(6,16)[0]-numbers(6,15)[0],2),numbers(6,10)[0],numbers(6,24)[0]]
 out['R7']=[numbers(7,i)[1]for i in [6,7,8]]+numbers(7,32)[2:4]+[sum(numbers(7,3)[-2:])]
 marks={'二':2,'三':3}
 out['R8']=[marks[re.search('第(.)版',line(8,i,'D'))[1]]for i in [28,30]]+[numbers(8,4)[0],numbers(8,35,'C')[0],sum(numbers(8,3,'B')),sum('以稿写稿' in line(8,i,'D') for i in [28,30,32,34,36,38])]
 return out
def run(close=False):
 assert sha(FILE)==LOCK
 lk,n=verify()
 cs=make()
 assert cs==read(D/'cw_local/projections.json')
 prep.ALL=cs
 values=recalc(cs)
 routes=['PLAN','FALLBACK','BINARY','OLD','SEPARATE','PLAIN','KEEP','STOP']
 required=['A','A','A','ABC','CD','A','A','ABCD']
 for k,v in values.items():
    assert SPECS[k][4]==v,(k,v)
    assert SPECS[k][5]==routes[int(k[-1])-1]
    for arm in ARMS:
        built=prep.prompt(k,arm)
        assert built==read(D/'cw_local/requests'/k/(arm+'.json'))
        assert all(r['text'] in built['text']for r in cs[k]if r['label'] in built['labels'])
    assert all(len(prep.prompt(k,'highlight')['text'])==len(prep.prompt(k,'background')['text'])for k in cs)
 dst=D/'analysis';tot=sum(map(len,values.values()))
 print('independent numeric checks',tot,'versions',sum(map(len,cs.values())),'queries',len(lk['schedule']))
 if n==0:return
 scores=read(dst/'revision_items.json')
 tab={(r['id'],r['arm']):r for r in scores}
 summary=dict(lock=LOCK,checked=n,numbers=tot,profiles=len(cs),versions=sum(map(len,cs.values())),input=0,output=0,seconds=0,cache=0)
 for k,arm in lk['schedule'][:n]:
    i=int(k[-1])-1;p=loc(k,arm)
    req=read(p/'request.json')
    assert req['messages']==[dict(role='user',content=prep.prompt(k,arm)['text'])]
    ans=read(p/'result.json')
    body=json.loads(ans['choices'][0]['message']['content'])
    necessary=set(required[i])
    latest={x['doc']:x['label'] for x in cs[k]}
    cited=body['source_ids']
    ok=(body['numbers']==values[k] and body['route']==routes[i] and all([body['action'].strip(),body['brief'].strip()]) and
        {latest[name] for name in necessary}<=set(cited)<=set(latest.values()) and len(set(cited))==len(cited))
    assert int(ok)==tab[k,arm]['ok'],k
    summary['input']+=ans['usage']['prompt_tokens'];summary['output']+=ans['usage']['completion_tokens']
    summary['cache']+=ans['usage']['prompt_tokens_details']['cached_tokens'];summary['seconds']+=ans['audit']['elapsed_seconds']
 assert len(scores)==n
 summary['seconds']=round(summary['seconds'],3)
 print('verified',summary)
 write(dst/'revision_recheck.json',summary)
 if close:
    files={str(p.relative_to(D)):sha(p) for p in sorted((D/'revision_out').rglob('*')) if p.is_file()}
    name=dst/'revision_predictions.sha256.json'
    if name.exists():assert read(name)==files
    else:write(name,files)
if __name__=='__main__':
 import sys
 run('--close'in sys.argv)
