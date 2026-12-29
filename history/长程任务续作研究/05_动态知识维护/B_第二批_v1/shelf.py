"""Read-only, versioned public archives. No evaluator import or access to the local file tree via queries."""
from __future__ import annotations
from pathlib import Path, PurePosixPath
import re,tarfile,fnmatch,difflib,hashlib,json
from collect import HERE,REG,need,sha,load

DATA=load(REG/"selection.json")
EXTRA=load(REG/"supplement.json")
DOCLIST={r["v"]:r for r in load(REG/"gitdocs.json")}
# Translations of task nouns only. Same query available to every method.
TERMS={
"P1":"csv|customer|time zone|timezone|utc|decimal|channel|groupby|group by|slice|excel|pyarrow",
"P2":"jpeg|png|imagemath|crop|resize|transparen|font|text|color|quality|subsampling",
"P3":"json|dict|alias|field name|datetime|date|timestamp|validat|serializ|serialis|export|input",
}

def source_archives(p,row):
    yield REG/p/row["name"],row['sha'],""
    v=row['v']
    if p=="P1":
        yield REG/"P1git"/(v+".tar.gz"),DOCLIST[v]["sha"],"doc/"
    if p=="P3":
        ref,=[x for x in EXTRA[p] if x["v"]==v]
        yield REG/"P3docs"/(v+".tar.gz"),ref["sha"],"docs/"

def documents(p,r):
    for path,digest,prefix in source_archives(p,r):
        need(sha(path.read_bytes())==digest,str(path))
        with tarfile.open(path) as f:
            for m in f:
                if not m.isfile():continue
                name=m.name.split('/',1)[1]
                if not name.startswith(prefix):continue
                need(not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts,name)
                yield name,f.extractfile(m).read()

def material(p,t):
    need(p in DATA and t in (1,2),(p,t))
    return [r for r in DATA[p]['rows'] if r['stage']<=t]

def text_or_raw(b):
    try:
        return b.decode('utf8') if b"\0" not in b else b
    except UnicodeDecodeError:return b

def terms(q):
    return [s.strip().casefold() for s in q.split('|') if s.strip()]

def has(line,needles):
    v=line.casefold()
    return any(k in v for k in needles)

def byline(s):
    return s.split("\n")

class ReleaseShelf:
    def __init__(self,p,t):
        self.p,self.t=p,t
        self.rows=material(p,t)
        self.versions=[x["v"] for x in self.rows]
        self.current=self.rows[-1]['v']
        need(self.current==DATA[p]['window'][t-1],p)
        self.new={r['v'] for r in self.rows if r["stage"]==t}
        self.files={}
        self.names={}
        self.hashes={}
        self.sizes={}
        intern={}
        self.count=[]
        for r in self.rows:
            v=r['v']
            paths=[]
            stats=dict(v=v,utc=r["utc"],files=0,text=0,chars=0,bytes=0)
            for name,b in documents(p,r):
                k=v+"/"+name
                need(k not in self.files,k)
                digest=sha(b)
                if digest not in intern:intern[digest]=text_or_raw(b)
                s=intern[digest]
                self.files[k]=s
                self.hashes[k]=digest
                self.sizes[k]=len(b)
                paths.append(k)
                stats['files']+=1;stats['bytes']+=len(b)
                if type(s) is str:
                    stats["text"]+=1;stats["chars"]+=len(s)
            self.names[v]=sorted(paths)
            self.count.append(stats)
        self.manifest=sha(json.dumps(self.hashes,ensure_ascii=False,sort_keys=True).encode())
        self.news_index={v:self.release_records(v) for v in self.versions}
        self.task=(HERE/"cases"/p/"委托.md").read_text().strip()

    def release_records(self,v):
        if self.p=="P1":
            path=f"{v}/doc/source/whatsnew/v{v}.rst"
            need(path in self.files,path)
            return [(path,1,len(byline(self.files[path])))]
        if self.p=="P2":
            user=f"{v}/docs/releasenotes/{v}.rst"
            hist=v+"/CHANGES.rst"
            heads=[i for i,s in enumerate(byline(self.files[hist]),1) if re.match(r"^\d+\.\d+\.\d+\s+\(",s)]
            need(self.files[hist].splitlines()[heads[0]-1].startswith(v+' '),hist)
            return [(user,1,len(byline(self.files[user]))),(hist,heads[0],heads[1]-1)]
        hist=v+"/HISTORY.md"
        s=byline(self.files[hist])
        # Include announcements of prereleases of this series that sit below the stable notice.
        heads=[(i,m[1]) for i,l in enumerate(s,1) if (m:=re.match(r"^##\s+v?(\d+\.\d+\.\d+)\b(?:\s|\()",l))]
        start=next(i for i,n in heads if n==v)
        end=next(i for i,n in heads if i>start)
        return [(hist,start,end-1)]

    def snapshot(self):
        return dict(version=self.current,releases=self.count,manifest=self.manifest)

    def listing(self):
        return "\n".join(f"{r['v']} {r['utc'][:10]}  {r['files']} 个文件，其中 {r['text']} 份 UTF-8 文本"+
            ("　本轮新增" if r['v'] in self.new else "") for r in self.count)

    def scope(self,scope):
        if scope.casefold() in ("*","all"):return list(reversed(self.versions)),"*"
        a,sep,b=scope.partition('/')
        if a in self.versions:return [a],b or "*"
        if re.fullmatch(r"\d+\.\d+\.\d+",a):return [],"*"
        if a.lower() in ("@","now","current"):return [self.current],b or "*"
        if a.lower()=='new':return [v for v in reversed(self.versions) if v in self.new],b or "*"
        if a in ("*","ALL","all") and sep:return list(reversed(self.versions)),b or "*"
        return [self.current],scope

    def keys(self,scope):
        versions,pat=self.scope(scope)
        if pat.endswith('/'):pat+='*'
        for v in versions:
            k=v+"/"+pat
            if k in self.files:yield k;continue
            if not any(ch in pat for ch in "*?[") and any(name.startswith(k+"/") for name in self.names[v]):
                k+="/*"
            matcher=re.compile(fnmatch.translate(k)).match
            for key in self.names[v]:
                if matcher(key):yield key

    def news(self,scope,topic):
        vs,pattern=self.scope(scope)
        if pattern!="*":return
        words=terms(TERMS[self.p])
        for v in vs:
            for k,start,end in self.news_index[v]:
                lines=byline(self.files[k])
                if topic:
                    idx=set()
                    for i in range(start,end+1):
                        if has(lines[i-1],words):idx.update(range(max(start,i-2),min(end,i+2)+1))
                else:idx=range(start,end+1)
                for i in sorted(idx):
                    if lines[i-1].strip():yield k,i,lines[i-1]

    def scan(self,op,pat,query):
        words=terms(query)
        for key in self.keys(pat):
            s=self.files[key]
            if op in ('list','files','find'):
                if not words or has(key,words):
                    kind=str(s.count('\n')+1)+" 行" if type(s) is str else "二进制"
                    yield None,0,f"{key}  {kind}  {self.sizes[key]} 字节"
                continue
            if type(s) is not str:continue
            if words and not has(s,words):continue
            for n,x in enumerate(byline(s),1):
                if not x.strip():continue
                if op=='outline' and not re.match(r'^(\s*(?:class|def|async def) |#+ |[A-Z][\w /-]{1,95}$)',x):continue
                if not words or has(x,words):yield key,n,x

    def read(self,tokens):
        for token in tokens or ['@']:
            name,_,area=token.partition(":")
            found=False
            for k in self.keys(name):
                found=True;s=self.files[k]
                if type(s) is bytes:
                    yield None,0,k+" 为二进制，可用 bytes 按偏移读。";continue
                seq=byline(s)
                if area:
                    m=re.fullmatch(r"L?(\d{1,9})(?:-L?(\d{0,9}))?",area)
                    if not m:
                        yield None,0,"行号请用 :10-30";continue
                    a=max(1,int(m[1]))
                    b=min(len(seq),int(m[2]) if m[2] else len(seq) if '-' in area else a)
                else:a,b=1,len(seq)
                for i in range(a,b+1):
                    if seq[i-1].strip():yield k,i,seq[i-1]
            if not found:yield None,0,"该范围无文件 "+name

    def diff(self,params):
        if len(params)!=3:
            yield None,0,"用法 diff 旧版 新版 相对文件";return
        va,vb,name=params
        a,b=(self.current if v=="@" else v for v in (va,vb))
        if a not in self.versions or b not in self.versions:
            yield None,0,"无此版本";return
        ka,kb=a+'/'+name,b+'/'+name
        if ka not in self.files and kb not in self.files:
            yield None,0,"无此文件";return
        if self.hashes.get(ka)==self.hashes.get(kb):
            yield None,0,"两版内容相同 "+ka+" "+kb;return
        x,y=self.files.get(ka,""),self.files.get(kb,"")
        if type(x) is not str or type(y) is not str:
            yield None,0,"两版内容不同，含二进制";return
        left,right=byline(x),byline(y)
        yield None,0,"旧版 "+ka+" → 新版 "+kb+"（下列为原行，未显示无关上下文）"
        for group in difflib.SequenceMatcher(None,left,right).get_grouped_opcodes(2):
            for code,i,j,k,l in group:
                if code in ('delete','replace'):
                    for n in range(i,j):
                        if left[n].strip():yield ka,n+1,left[n]
                if code in ('insert','replace','equal'):
                    for n in range(k,l):
                        if right[n].strip():yield kb,n+1,right[n]

    def operation(self,command):
        tok=command.strip().split(None,2)
        if not tok:return
        op=tok[0].lower()
        area=tok[1] if len(tok)>1 else "@"
        words=tok[2] if len(tok)>2 else ""
        if op in ('read','open','cat'):yield from self.read(command.split()[1:])
        elif op in ('list','files','find','grep','outline'):yield from self.scan(op,area,words)
        elif op in ('topic','news'):yield from self.news(area,op=="topic")
        elif op=='diff':yield from self.diff(command.split()[1:])
        elif op=='bytes':
            k=area
            if k.startswith('@/'):k=self.current+k[1:]
            b=self.files.get(k)
            if type(b) is not bytes or not words.isdigit() or len(words)>10:
                yield None,0,'用法 bytes 版本/文件 起始字节偏移（从0起）';return
            off=int(words)
            yield None,0,f"{k} 从 {off} 字节起的十六进制\n"+b[off:off+8192].hex()
        elif op in ('releases','versions'):yield None,0,self.listing()
        else:yield None,0,"无此操作。可用 files、grep、read、diff、topic、news、more、bytes。"
