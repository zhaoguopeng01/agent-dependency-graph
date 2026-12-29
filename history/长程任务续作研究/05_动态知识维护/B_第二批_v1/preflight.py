"""Check material isolation and mock roundtrip in temporary directories without sending requests."""
import sys,io,json,tempfile,contextlib
from pathlib import Path
from unittest.mock import patch
import trial as T
from shelf import ReleaseShelf
from desk import Desk, LIMIT
from collect import need,sha

def dry_run(s,m):
    counter=0
    def fake(model,prompt,schema,folder):
        nonlocal counter
        counter+=1
        need(counter<=2,"loop")
        msg=json.dumps(dict(ops=["news @","files @ *.rst"] if counter==1 else [],
                      handoff="" if counter==1 else f"test-{s.p}-{s.t}-{m}",notes=""))
        req=T.bridge.request("G",prompt,schema)
        usage=dict(input=10,output=5,reason=0,cached=0,retries=0,wall=0.01,request_sha256=sha(T.bridge.fmt(req).encode()))
        T.put(folder/"request.json",req)
        T.put(folder/"try1/answer.json",{"raw":{"t":msg,"u":usage}})
        T.put(folder/"usage.json",usage)
        return msg,usage
    with patch.object(T.bridge,"infer",fake),patch.object(T.bridge,"unwrap",lambda m,z:(z['t'],z['u'])),contextlib.redirect_stdout(io.StringIO()):
        live=T.perform(s,m,False)
        offline=T.perform(s,m,True)
        need(live==offline,(s.p,s.t,m))
def preflight():
    T.frozen()
    with tempfile.TemporaryDirectory(dir="/private/tmp",prefix="b2-qa-") as root:
        home=Path(root)
        with patch.object(T,"RUN",home/'runs'),patch.object(T,"MASK",home/"mask"),patch.object(T,"LOCK",home/"lock"):
            (home/"lock").write_text("not-live")
            for p in T.DATA:
                for t in (1,2):
                    s=ReleaseShelf(p,t)
                    a=Desk(s,"R",None);f=Desk(s,"F",None)
                    ob=a.fetch(["topic *"])
                    need(not ob['queued'] and ob==f.fetch(["topic *"]),p)
                    need(len(a.prompt([ob],0,0)[0])<=LIMIT,p)
                    need(all(k in s.files and 1<=i<=len(s.files[k].split('\n')) for k,i in ob['seen']),p)
                    need(not f.fetch(["read /etc/passwd","read ../../key.json"])['seen'],p)
                    if t==1:
                        future=set(x['v'] for x in T.DATA[p]['rows'] if x['stage']==2)
                        for v in future:
                            need(not list(s.keys(v+"/*")),v)
                            need(not f.fetch(["grep "+v+"/* experimental","read "+v+"/PKG-INFO"])["seen"],v)
                            need(not f.fetch(["news "+v,"topic "+v])["seen"],v)
                            need(not f.fetch(["diff "+v+" @ PKG-INFO"])["seen"],v)
                    for cmd in ["files @","read @/PKG-INFO:1-4","grep @/PKG-INFO Name:","news NEW"]:
                        r=f.fetch([cmd]);need("无匹配" not in r["text"],(cmd,p))
                        if r["queued"]:
                            more=f.fetch(["more "+str(r["queued"][0])])
                            need(more["shown"]==[r["queued"][0]],cmd)
                    for m in T.POLICY:dry_run(s,m)
                    need(T.anonymous(p,t,f"{p}-{t}",False)==T.anonymous(p,t,f"{p}-{t}",True),p)
                    print(p,t,len(s.files),len(ob['text']),"ok",flush=True)
                    del s,a,f
if __name__=="__main__":preflight()
