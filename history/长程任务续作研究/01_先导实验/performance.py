from probe import local
import json,time,urllib.request as u
r=[f"Item {i}, label P{(i*17)%1801:04}, score {(i*3)%79}, approved: {i%2==0}." for i in range(50)]
def obj(d):
    return {"type":"object","required":list(d),"properties":d,"additionalProperties":False}
spec=obj({'report':obj({'label':{'type':'string'},'score':{'type':'integer'}}),'queue':obj({'target':{'type':'string'},'days':{'type':'integer'}})})
for extra in [False,True]:
    req={'model':'qwen3.8:27b-mlx-bf16','messages':[{'role':'user','content':("Pilot diagnostics." if extra else "")+"Select approved item with highest score. Return JSON only with report (label and score) and queue (target=label and days=5).\n"+'\n'.join(r)}],'format':spec,'think':False,'stream':False, 'options':{'temperature':0,'seed':456,'num_ctx':8192,'num_predict':96},'keep_alive':'4m'}
    t=time.time()
    try:
        a=local('chat',req,240)
        print({k:v for k,v in a.items() if k not in ('context','message')},repr(a.get('message',{}).get('content',''))[:200],round(time.time()-t,2))
    except u.HTTPError as e:
        print(e,e.read()[:280]);break
