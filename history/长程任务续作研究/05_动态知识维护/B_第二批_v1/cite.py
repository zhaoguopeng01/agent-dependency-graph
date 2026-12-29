"""Offline per-window inspection. Only show current acceptance key entries and visible records."""
import argparse,json,re,sys,tarfile,functools
from pathlib import Path
from shelf import HERE,source_archives,material,text_or_raw,need,load,sha,byline
def parse(ref):
    m=re.fullmatch(r"([^/]+)/(.+?):L?(\d+)(?:[-–—]L?(\d+))?",ref)
    need(m,ref)
    return m[1],m[2],int(m[3]),int(m[4] or m[3])
def rubric(p,t):
    return {x['id']:{"name":x["name"],**x[f't{t}'],"change":x['change'] if t==2 else 'initial'}
             for x in load(HERE/f"cases/{p}/key.json") if x[f't{t}'] is not None}
def check_refs(p,t,refs):
    rows={a['v']:a for a in material(p,t)}
    required={}
    for ref in refs:
        v,k,l,h=parse(ref)
        need(v in rows and not k.startswith("/") and ".." not in k.split("/") and 1<=l<=h,ref)
        required.setdefault(v,set()).add(k)
    texts={}
    for v,paths in required.items():
        for fname,hsh,prefix in source_archives(p,rows[v]):
            if not any(k.startswith(prefix) for k in paths):continue
            need(sha(fname.read_bytes())==hsh,fname)
            with tarfile.open(fname) as f:
                for m in f:
                    if not m.isfile():continue
                    k=m.name.split('/',1)[-1]
                    if not k.startswith(prefix) or k not in paths:continue
                    text=text_or_raw(f.extractfile(m).read())
                    if type(text)==str:texts[v,k]=byline(text)
    for ref in refs:
        v,k,lo,hi=parse(ref)
        lines=texts.get((v,k),[])
        if not lines or lo>len(lines):
            yield ref,[];continue
        yield ref,[(i,lines[i-1]) for i in range(lo,min(hi,len(lines))+1) if lines[i-1].strip()]
def main():
    q=argparse.ArgumentParser()
    q.add_argument("project",choices=["P1","P2","P3"]);q.add_argument("stage",type=int,choices=[1,2])
    q.add_argument("lookup",nargs="*")
    q.add_argument("--keys",action="store_true")
    q.add_argument("--text",action="store_true")
    q.add_argument("--ids",action="store_true")
    q.add_argument("--answers",nargs="*",default=None)
    a=q.parse_args()
    p,t=a.project,a.stage
    r=rubric(p,t)
    if a.keys or a.ids:print(json.dumps(r if a.keys else list(r),ensure_ascii=False,indent=1))
    if a.answers is not None:
        obj=load(HERE/f"blind/{p}-{t}.json")['answers']
        for ident in a.answers or obj.keys():
            print("##",ident)
            for i,s in enumerate(obj[ident].splitlines(),1):
                if s.strip():print(i,s)
    refs=[]
    for ref in a.lookup or (list(r) if a.text else []):
        refs.extend(r[ref]['refs'] if ref in r else [ref])
    for ref,pairs in check_refs(p,t,dict.fromkeys(refs)):
        print("##",ref)
        if not pairs:print("未找到非空行")
        for i,s in pairs:print(i,s)
if __name__=="__main__":main()
