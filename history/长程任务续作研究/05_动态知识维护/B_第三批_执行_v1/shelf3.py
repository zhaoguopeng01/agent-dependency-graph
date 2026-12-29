"""Read-only public B3 window. Nothing supplied by a participant becomes a Git command."""
from __future__ import annotations
import difflib, fnmatch, hashlib, json, os, re, subprocess, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path

PREP = Path(__file__).resolve().parents[1] / "B_第三批_准备_v1"
HELP = """档案命令（空格分隔，不用 shell）。版本可写 @ 当期主线、prev 上期主线、任一可见提交号（至少7位）、PR编号如 PR12（其最近公开 head，可能缺档）。文件范围可写 版本/路径，目录或 * 通配，默认当期主线。*/路径 查所有可见提交，同路径同内容只列最近一个代表。关键词按字面包含，忽略大小写，| 分隔备选。
refs [编号或关键词]　各期主线、提案和实验分支版本目录，含公开时刻和缺档。log [版本或*] [路径]　提交历史。commit 提交号　提交说明和改动清单。diff 旧版 新版 [路径]　逐行差异，不指定路径则列改动清单。
files 范围 [路径关键词]　列文件、字节、内容标识。grep 范围 关键词　搜文本行。outline 范围 [关键词]　搜标题、类和函数。read 版本/路径:起行-止行　可省行段或读多文件，如 read @/README.md:1-30 @/run.sh。bytes 版本/路径 偏移　按零基偏移读二进制十六进制。
events new 或 events *　当期新增或全部议题与提案目录。thread 编号　完整讨论及变更（可列多号）。event 事件行号　单个原始事件，可列多号。search 关键词　查全部事件含讨论正文。events all　全部事件目录含推送。topic　当期和上期主线根说明原文及新增议题提案目录。"""

def need(flag, msg):
    if not flag:
        raise ValueError(msg)

def load_objects(bundle):
    # The only Git invocation is during archive setup. No checkout, hooks, network or user-generated arguments.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root/"snapshot.bundle"
        path.write_bytes(bundle)
        env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
                   GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
        def git(*args):
            return subprocess.run(["git","-c","core.hooksPath=/dev/null","--git-dir="+str(root/"archive.git"),*args],
                env=env, cwd=tmp, check=True, stdout=subprocess.PIPE).stdout
        git("init","--quiet","--bare","--initial-branch=master","--template=")
        git("fetch","--quiet","--no-tags","--no-write-fetch-head",str(path),"refs/heads/*:refs/heads/*")
        git("fsck","--full","--no-dangling","--no-progress")
        raw = git("cat-file","--batch-all-objects","--batch")
        i = 0
        while i < len(raw):
            j = raw.index(b"\n",i)
            sha,kind,size = raw[i:j].decode().split()
            j += 1
            k = j+int(size)
            yield sha,kind,raw[j:k]
            i = k+1

def parse_tree(raw):
    i = 0
    while i < len(raw):
        j = raw.index(b"\0",i)
        mode, name = raw[i:j].split(b" ",1)
        need(name not in (b"..",b".") and b"/" not in name, "invalid Git path")
        yield mode==b"40000", name.decode("utf8"), raw[j+1:j+21].hex()
        i = j+21

def parse_commit(raw):
    header, _, msg = raw.decode("utf8","replace").partition("\n\n")
    lines = header.splitlines()
    tree = next(l[5:] for l in lines if l.startswith("tree "))
    parents = [l[7:] for l in lines if l.startswith("parent ")]
    author = next(l[7:].split(" <")[0] for l in lines if l.startswith("author "))
    stamp = int(next(l.rsplit(" ",2)[1] for l in lines if l.startswith("committer ")))
    return dict(tree=tree, parents=parents, author=author, msg=msg.strip(),
                time=datetime.fromtimestamp(stamp,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

def words(query):
    return [s.strip().casefold() for s in query.split("|") if s.strip()]

def matches(s, keys):
    if not keys:
        return True
    line = s.casefold()
    return any(key in line for key in keys)

def pattern(pat):
    p = pat.removeprefix("./").rstrip("/")
    if p in ("",".","*"):
        return lambda _: True
    if any(c in p for c in "*?["):
        return re.compile(fnmatch.translate(p)).fullmatch
    return lambda name: name==p or name.startswith(p+"/")

class Shelf:
    def __init__(self,tag):
        need(isinstance(tag,str) and re.fullmatch(r"T[1-6]",tag),"invalid window")
        self.tag = tag
        name = "windows/"+tag+".zip"
        pin = json.loads((PREP/"准备清单.json").read_bytes())["files"][name]["sha256"]
        self.manifest = hashlib.sha256((PREP/name).read_bytes()).hexdigest()
        need(self.manifest==pin, "window digest")
        with zipfile.ZipFile(PREP/name) as z:
            need(z.namelist()==["index.json","events.jsonl","history.bundle"],"entries")
            self.index = json.loads(z.read("index.json"))
            self.events = [json.loads(row) for row in z.read("events.jsonl").splitlines()]
            self.through = self.index["through"]
            self.current = self.index["master"]
            self.refs = self.index["snapshots"]
            self.mains = [r for r in self.refs if r["name"].startswith("main/")]
            self.previous = self.mains[-2]["commit"] if len(self.mains)>1 else None
            self.since = self.mains[-2]["name"][-10:] if self.previous else "2024-12-31"
            self.commits = {}
            self.blobs = {}
            trees = {}
            for sha,kind,data in load_objects(z.read("history.bundle")):
                if kind=="commit":
                    self.commits[sha]=parse_commit(data)
                elif kind=="tree":
                    trees[sha]=list(parse_tree(data))
                else:
                    need(kind=="blob","non-file object")
                    self.blobs[sha]=data
        self.order = sorted(self.commits,key=lambda h:(self.commits[h]["time"],h),reverse=True)
        need(self.current==self.mains[-1]["commit"] and len(self.mains)==int(tag[1:]),"main")
        need(self.commits[self.order[0]]["time"] <= self.through,"future commit")
        need(all(e["created_at"]<=self.through for e in self.events),"future event")
        need(all(r["at"]<=self.through and (r["commit"] in self.commits)==r["available"] for r in self.refs),"ref")
        need(len({s[:10] for s in self.order})==len(self.order),"abbreviated id collision")
        tree_index = {}
        def flatten(key):
            if key not in tree_index:
                paths = {}
                for sub,file,sha in trees[key]:
                    if sub:
                        for path,o in flatten(sha).items():
                            paths[file+"/"+path]=o
                    else:
                        need(sha in self.blobs,"file")
                        paths[file]=sha
                tree_index[key]=dict(sorted(paths.items()))
            return tree_index[key]
        self.files = {s:flatten(self.commits[s]["tree"]) for s in self.order}
        self.text = {}
        self.descr = {}
        for oid,b in self.blobs.items():
            try:
                s = b.decode() if b"\0" not in b else None
            except UnicodeDecodeError:
                s = None
            self.text[oid] = s
            self.descr[oid] = ("binary" if s is None else str(s.count("\n")+int(not s.endswith("\n")))+" lines")+f" {len(b)} B blob {oid}"
        # Deterministic newest representative per file path + content, including all historical ancestors.
        self.all_files = {}
        for h in self.order:
            for n,oid in self.files[h].items():
                self.all_files.setdefault((n,oid),h)
        self.changes = {}
        for sha in self.order:
            parent = self.commits[sha]["parents"]
            self.changes[sha]=self.changed(parent[0] if parent else None,sha)

    def close(self):
        # Temporary bare repository was already closed after loading the immutable index.
        for data in (self.files,self.blobs,self.text,self.descr,self.all_files,self.changes):
            data.clear()

    def snapshot(self):
        return dict(tag=self.tag,through=self.through,master=self.current,previous=self.previous,
                    main_files=len(self.files[self.current]),events=len(self.events),
                    commits=len(self.commits),blobs=len(self.blobs),refs=len(self.refs),
                    file_bytes=sum(len(b) for b in self.blobs.values()),archive_sha256=self.manifest)

    def listing(self):
        prev = self.previous[:10] if self.previous else "无"
        return (f'{self.index["repository"]}，截至 {self.through} UTC。主线 @={self.current[:10]}，prev={prev}。'
                f'主线 {len(self.files[self.current])} 个文件，共 {len(self.commits)} 个可查提交。'
                f'新增事件范围为 UTC {self.since} 日末之后至本期。以公开事件为准，提交时间不等于公开时间。'
                '话题的审阅事件 proposal_text_at_review 是当时提案文本。CommentRevision 表示同一评论的修订。部分历史版本或附件缺档，标记缺档时不能推断未发生。')

    def rev(self,token):
        v=token.lower()
        if v in ("@","master","now","current","head"):
            return self.current
        if v in ("prev","previous","old"):
            if self.previous:
                return self.previous
            raise ValueError("没有上期主线")
        if re.fullmatch(r"(pr#?|#)\d+",v):
            n=int(re.search(r"\d+$",v)[0])
            refs=[r for r in self.refs if r.get("number")==n]
            if refs and refs[-1]["available"]:
                return refs[-1]["commit"]
            raise ValueError("当期无此提案的可用最新版本，可用 refs 或 thread 核查")
        if re.fullmatch(r"[a-f0-9]{7,40}",v):
            hits=[h for h in self.order if h.startswith(v)]
            if len(hits)==1:
                return hits[0]
        raise ValueError("本期不存在或版本号不唯一，请查 refs 或 log")

    def scope(self,token):
        token=re.sub(r"^(@|master|prev|HEAD|[a-f0-9]{7,40}|PR#?\d+):",r"\1/",token,flags=re.I)
        v,_,name=token.partition("/")
        if v.lower() in ("*","all"):
            return "*",name
        if v.lower() in ("@","master","current","head","prev","previous","old","now") or re.fullmatch(
            r"(?:pr#?|#)\d+|[0-9a-f]{7,40}",v,re.I):
            return self.rev(v),name
        return self.current,token

    def entries(self,token):
        h,path=self.scope(token)
        match=pattern(path)
        if h=="*":
            for (name,oid),s in self.all_files.items():
                if match(name):
                    yield s,name,oid
        else:
            for name,oid in self.files[h].items():
                if match(name):
                    yield h,name,oid

    def scan(self,op,scope,query):
        keywords=words(query)
        for sha,name,oid in self.entries(scope):
            key=sha[:10]+"/"+name
            if op=="files":
                if matches(name,keywords) or any(("*" in k or "?" in k) and fnmatch.fnmatchcase(name.casefold(),k) for k in keywords):
                    yield key,0,self.descr[oid]
                continue
            body=self.text[oid]
            if body is None or not matches(body,keywords):
                continue
            for line,row in enumerate(body.split("\n"),1):
                if not row.strip() or not matches(row,keywords):
                    continue
                if op=="outline" and not re.match(r"^\s*(?:(?:async )?def |class |#+ )",row):
                    continue
                yield key,line,row

    def read(self,targets):
        for target in targets:
            try:
                target=re.sub(r"^(@|master|prev|HEAD|[a-f0-9]{7,40}|PR#?\d+):",r"\1/",target,flags=re.I)
                token,sep,part=target.replace("#L",":L").partition(":")
                lo,hi=1,10**12
                if sep:
                    bounds=re.fullmatch(r"L?(\d+)(?:(-)(?:L?(\d+))?)?",part,re.I)
                    if not bounds:
                        raise ValueError("行段写作 :起行-止行")
                    lo=int(bounds[1])
                    hi=int(bounds[3]) if bounds[3] else (hi if bounds[2] else lo)
                    if not 0<lo<=hi:
                        raise ValueError("行段无效")
                found=False
                for sha,name,oid in self.entries(token):
                    found=True
                    key=sha[:10]+"/"+name
                    s=self.text[oid]
                    if s is None:
                        yield key,0,"二进制文件，可用 bytes 偏移读取。"
                        continue
                    lines=s.split("\n")
                    if lines[-1]=="":
                        lines.pop()
                    if lo>len(lines):
                        yield key,0,f"共 {len(lines)} 行，起始行越界。"
                    for n in range(lo,min(hi,len(lines))+1):
                        yield key,n,lines[n-1]
                if not found:
                    yield None,0,"当期未找到 "+token
            except ValueError as exc:
                yield None,0,str(exc)[:150]

    def changed(self,old,new):
        a,b=self.files.get(old,{}),self.files[new]
        return sorted(n for n in a.keys()|b.keys() if a.get(n)!=b.get(n))

    def compare(self,old,new,path=""):
        a,b=self.files.get(old,{}),self.files[new]
        prefix=(old[:10] if old else "empty")+".."+new[:10]
        match=pattern(path)
        for name in self.changed(old,new):
            if not match(name):
                continue
            k=prefix+"/"+name
            x,y=a.get(name),b.get(name)
            yield k,0,(x or "absent")+" -> "+(y or "absent")
            if path:
                l,r=self.text.get(x,""),self.text.get(y,"")
                if l is None or r is None:
                    yield k,0,"二进制差异"
                    continue
                for n,row in enumerate(difflib.unified_diff(l.splitlines(),r.splitlines(),fromfile=prefix.split("..")[0]+"/"+name,
                                     tofile=new[:10]+"/"+name,lineterm=""),1):
                    yield k,n,row

    def history(self,rev,path):
        if rev in ("*","all"):
            allowed=self.commits
        else:
            todo=[self.rev(rev)]
            allowed=set()
            while todo:
                s=todo.pop()
                if s not in allowed:
                    allowed.add(s)
                    todo.extend(self.commits[s]["parents"])
        match=pattern(path)
        for s in self.order:
            if s in allowed and (not path or any(match(n) for n in self.changes[s])):
                c=self.commits[s]
                msg=c["msg"].partition("\n")[0]
                yield "commit/"+s[:10],1,f'{c["time"]} {c["author"]} {msg}'

    def directory(self,scope="new",query=""):
        keys=words(query)
        for n,e in enumerate(self.events,1):
            if scope!="all" and not e.get("number"):
                continue
            if scope=="new" and e["created_at"][:10]<=self.since:
                continue
            line=" ".join(str(v) for v in (e["created_at"],e["event_type"],e.get("action"),
                 "#"+str(e["number"]) if e.get("number") else None, e.get("title"),e.get("ref")) if v)
            if matches(line,keys):
                yield "events.jsonl",n,line

    def details(self,nums=(),ids=(),query=""):
        keys=words(query)
        for n,e in enumerate(self.events,1):
            if nums and e.get("number") not in nums:
                continue
            if ids and n not in ids:
                continue
            if keys and not matches(json.dumps(e,ensure_ascii=False),keys):
                continue
            head={k:v for k,v in e.items() if k not in ("body","proposal_text_at_review","diff_hunk")}
            key="event/"+str(n)
            yield key,0,json.dumps(head,ensure_ascii=False,separators=(",",":"),sort_keys=True)
            for k in ("body","proposal_text_at_review","diff_hunk"):
                if k in e:
                    for i,row in enumerate(e[k].splitlines(),1):
                        if not keys or matches(row,keys):
                            yield key+"/"+k,i,row

    def operation(self,cmd):
        try:
            yield from self.command(cmd)
        except (ValueError,IndexError,OverflowError,re.error):
            yield None,0,"命令参数无效或当前档案内没有该版本。可用 refs、events new、log @ 核查。"

    def command(self,cmd):
        args=cmd.split()
        if not args:
            yield None,0,"命令为空。"
            return
        op=args.pop(0).lower()
        if op=="topic":
            yield from self.read(["@/README.md"]+(["prev/README.md"] if self.previous else []))
            yield from self.directory()
        elif op=="refs":
            query=words(" ".join(args))
            exact=re.fullmatch(r"(?:pr)?#?(\d{1,5})"," ".join(args),re.I)
            for n,r in enumerate(self.refs,1):
                txt=json.dumps(r,ensure_ascii=False,separators=(",",":"),sort_keys=True)
                if (exact and r.get("number")==int(exact[1])) or (not exact and matches(txt,query)):
                    yield "index.json/snapshots",n,txt
        elif op in ("events","news"):
            scope=args.pop(0).lower() if args else "new"
            if scope.lstrip("#").isdigit():
                yield from self.details(nums=[int(scope.lstrip("#"))])
            else:
                if scope not in ("new","*","all"):
                    args.insert(0,scope)
                    scope="*"
                yield from self.directory(scope," ".join(args))
        elif op in ("thread","pr","issue","event"):
            nums={int(k.lstrip("#")) for k in re.split("[, ]+"," ".join(args).strip()) if k}
            if not nums:
                raise ValueError("no event")
            if op=="event":
                yield from self.details(ids=nums)
            else:
                yield from self.details(nums=nums)
        elif op=="search" and args:
            yield from self.details(query=" ".join(args))
        elif op in ("files","ls","tree","find","grep","outline"):
            kind=op if op in ("grep","outline") else "files"
            if kind=="grep" and not args:
                raise ValueError("missing query")
            scope=args.pop(0) if args else "@"
            if kind=="grep" and not args:
                args,scope=[scope],"@"
            query=" ".join(args).strip("\"'")
            if kind=="grep" and scope in ("events","events.jsonl"):
                yield from self.details(query=query)
            else:
                yield from self.scan(kind,scope,query)
        elif op in ("read","open","cat"):
            if not args:
                raise ValueError("missing file")
            yield from self.read(args)
        elif op=="bytes" and args:
            pos=int(args[1]) if len(args)>1 else 0
            if pos<0:
                raise ValueError("invalid offset")
            for sha,name,oid in self.entries(args[0]):
                b=self.blobs[oid]
                yield sha[:10]+"/"+name+"/bytes",pos,f"{len(b)} bytes, offset {pos}  "+b[pos:pos+1024].hex()
        elif op in ("log","history"):
            scope=args.pop(0) if args else "@"
            yield from self.history(scope," ".join(args))
        elif op in ("commit","show") and args:
            for target in args:
                s=self.rev(target)
                c=self.commits[s]
                yield "commit/"+s[:10],0,json.dumps(dict(s=s,**c),ensure_ascii=False,sort_keys=True)
                yield from self.compare(c["parents"][0] if c["parents"] else None,s)
        elif op=="diff" and len(args)>=2:
            yield from self.compare(self.rev(args[0]),self.rev(args[1])," ".join(args[2:]))
        elif op=="help":
            yield None,0,HELP
        else:
            yield None,0,"未知命令或缺参数，请按说明查档。"
