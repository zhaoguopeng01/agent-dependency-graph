import urllib.request as u, json, time
def local(p,d=None,timeout=120):
    op=u.build_opener(u.ProxyHandler({}))
    r=op.open(u.Request('http://127.0.0.1:11434/api/'+p,data=(json.dumps(d).encode() if d else None),headers={'Content-Type':'application/json'}),timeout=timeout)
    return json.load(r)
if __name__=='__main__':
    print([(m['name'],m['digest']) for m in local('tags')['models'] if m['name'].startswith('qwen3')])
    req={'model':'qwen3.8:27b-mlx-bf16','messages':[{'role':'user','content':'Return a JSON object with "selected" set to the name of the colour with most votes. Votes: teal 6, red 2. Do not explain.'}],'format':'json','think':False,'stream':False, 'options':{'temperature':0,'seed':456,'num_ctx':8192,'num_predict':40},'keep_alive':'3m'}
    for _ in range(2):
        t=time.time()
        try:
            a=local('chat',req,240)
            print({k:v for k,v in a.items() if k not in ('context','message')},repr(a.get('message',{}).get('content',''))[:200],round(time.time()-t,2))
        except u.HTTPError as e:
            print(e,e.read()[:280]);break
