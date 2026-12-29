"""Static source and material audit. No model, upstream program or training is invoked."""
import json, re, sys, tempfile, zipfile
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"tools"))
from windows import git, restore, SRC, PACK, REPORT, encode, digest, require
from independent_logs import stats, audit, OUT as FOUR, TARGET
OUT = HERE/"evidence.json"

def evidence(repo):
    report = json.loads(REPORT.read_bytes())
    tags = list(report)
    versions = [report[k]["master"] for k in tags]
    a,b,c,d,e,f = versions
    def show(s,path):
        return git(repo,"cat-file","blob",s+":"+path).decode()
    def val(s,path,pat,idx=0):
        row=show(s,path).splitlines()
        hit=[(n,t) for n,t in enumerate(row,1) if re.search(pat,t)]
        require(hit,(s,path,pat))
        return hit[idx]
    def file_list(s,name):
        return git(repo,"ls-tree","-r","--name-only",s,name).decode().splitlines()
    def list_from(txt):
        m=re.search(r"\[(?:\s*3\.\d+\s*,){8,}\s*3\.\d+\s*,?\s*\]",txt)
        require(m,txt[:70])
        return [float(v) for v in re.findall(r"3\.\d+",m.group())]
    def end(s,folder,start):
        path, = [v for v in file_list(s,folder) if v.rsplit("/",1)[-1].startswith(start)]
        line, text=val(s,path,r"^step:(\d+)/\1 val_loss:",-1)
        m=re.search(r"^step:(\d+)/\1 val_loss:(\S+) train_time:(\d+)ms",text)
        return dict(rev=s,file=path,last_validation_line=line,steps=int(m[1]),
                    loss=float(m[2]),train_ms=int(m[3]),pytorch_line=val(s,path,"^Running PyTorch")[0])
    def objects(tag):
        with zipfile.ZipFile(PACK/(tag+".zip")) as z:
            x=json.loads(z.read("index.json"))
            tips=[u["commit"] for u in x["snapshots"] if u["available"]]
            ids=set(git(repo,"rev-list","--objects","--no-object-names",*tips).decode().splitlines())
        require(len(ids)==report[tag]["objects"],"window objects")
        return ids
    def all_text_matches(ids):
        # Search every visible file blob by content, including ancestors and branch copies.
        raw=git(repo,"cat-file","--batch",data=("\n".join(sorted(ids))+"\n").encode())
        pos=0
        counts=Counter()
        values={}
        while pos<len(raw):
            j=raw.index(b'\n',pos)
            k,typ,length=raw[pos:j].decode().split()
            data=raw[j+1:j+1+int(length)]
            pos=j+int(length)+2
            counts[typ]+=1
            if typ!="blob":
                continue
            rows=re.findall(rb"^step:1770/1770 val_loss:(\d+\.\d+) train_time:(\d+)ms",data,re.M)
            if rows:
                require(len(rows)==1,k)
                values[digest(data)]=[float(rows[0][0]),int(rows[0][1])]
        require(sum(counts.values())==len(ids),"complete scan")
        return dict(objects=dict(counts),logs_1770=len(values)),values
    r19="records/011325_Fp8LmHead"
    r20="records/011625_Sub3Min"
    pr72="records/011725_MiscTweaksSub3Min"
    r21="records/012625_BatchSize"
    r22="records/020125_RuleTweak"
    samples = [end(a,r19,"c51969c"),end("070b6bd",r20,"d8e5592"),end(b,r20,"1d3bd93"),
               end(e,r21,"0bdd5ee"),end("9c76696",r21,"c44090cc"),end(f,r21,"c44090cc"),end(f,r22,"eff63a8c")]
    require([s["train_ms"] for s in samples]==[188512,179640,179527,175510,176003,176003,179828],"run times")
    require([s["loss"] for s in samples]==[3.277,3.2784,3.2785,3.2774,3.2808,3.2808,3.2788],"run losses")
    for row,ref in zip(samples[-2:],("d220ebe","be98359")):
        source=show(row["rev"],row["file"]).split("\n"+"="*100+"\n",1)[0]
        require(source==show(ref,"train_gpt.py") and source!=show(f,"train_gpt.py"),"embedded program")
    require(git(repo,"merge-base","--is-ancestor","219d93d",a)==b"", "environment message availability")
    for commit in ("070b6bd","d1d1a88","6ff14a3","781dd65"):
        require(git(repo,"merge-base","--is-ancestor",commit,b)==b"", commit)
    require("attn_scale" in show("596c4c7",r20+"/README.md") or "0.12" in show("596c4c7",r20+"/README.md"),
            "earlier PR explanation")
    def manifest(cid):
        return {n:git(repo,"rev-parse",cid+":"+n).decode().strip()
                for n in file_list(cid,"records/012625_MiscTweaks") if n.endswith(".txt")}
    original={v for k,v in manifest("a052579").items() if "/no-autocast-same-fp8-scales/" in k}
    renamed={v for k,v in manifest("46f7e8f").items() if "/new-train-seqlen--new-val-seqlen--old-fp8-scales/" in k}
    require(len(original)==6 and original<=renamed,"renamed controls")
    require("20241231" in show(a,"README.md") and "20250110" in show(a,"Dockerfile") and
            "otherwise new record won't run" in git(repo,"show","-s","--format=%s","219d93d").decode(),"torch mismatch")
    roots={}
    for t,v in zip(tags,versions):
        md=show(v,"README.md")
        code=show(v,"train_gpt.py")
        require("p<0.01" in md and "3.28 mean val loss" in md and "streams of tokens" in md,"rules")
        roots[t]=dict(main=v,steps=int(re.search(r"^    num_iterations = (\d+)",code,re.M)[1]),
                      time_reset_step10="if step == 10:" in code,
                      extra_tuning=bool(re.search(r"^torch\._inductor\.config\.coordinate_descent_tuning = True",code,re.M)),
                      rule_extra_flags_banned="Not use any extra" in md,
                      board=[{"line":i,"record":int(m[1]),"minutes":float(m[2])}
                             for i,s in enumerate(md.splitlines(),1)
                             if (m:=re.match(r"^(19|20|21|22) \| ([0-9.]+) minutes",s))])
    require([r["board"][-1]["minutes"] for r in roots.values()]==[3.142,2.997,2.997,2.997,2.936,2.997],"board")
    require([r["steps"] for r in roots.values()]==[1395,1393,1393,1393,1770,1770],"steps")
    require([r["time_reset_step10"] for r in roots.values()]==[True]*5+[False],"timing")
    require([r["rule_extra_flags_banned"] for r in roots.values()]==[False]*5+[True],"policy")
    chain={}
    prev=None
    for v in ("070b6bd","d1d1a88","6ff14a3","781dd65",b,c,d):
        md=show(v,r20+"/README.md")
        require("1393/1393 val" in md,"series")
        vals=list_from(md)
        if prev:
            require(Counter(prev)<=Counter(vals),"not nested")
        if prev is not None and v in (b,c,d):
            require(vals==prev,"unexpected revision")
        chain[v]=stats(vals)
        prev=vals
    require([x["n"] for x in chain.values()]==[13,14,25,32,32,32,32],"growth")
    require(show(b,"train_gpt.py")==show(c,"train_gpt.py") and "eps=1e-10" in show(b,"train_gpt.py")
            and "self.attn_scale = 0.12" in show(b,"train_gpt.py"),"stable")
    cand=list_from(show("b9db96d",pr72+"/README.md"))
    files = [name for name in file_list("b9db96d",pr72) if name.endswith(".txt")]
    logs=[show("b9db96d",name) for name in files]
    require(Counter(cand)==Counter(float(re.search(r"^step:1395/1395 val_loss:(\S+)",txt,re.M)[1]) for txt in logs),"candidate")
    code_counts=Counter(digest(x.split("="*100)[0].encode()) for x in logs)
    require(sorted(code_counts.values())==[2,12],"PR 72 code")
    four=audit(repo)
    require(FOUR.read_bytes()==encode(four,True),"independent statistics")
    frozen=four["snapshots"]
    submitted = frozen["7c24bc0"]["loss_values"]
    with zipfile.ZipFile(PACK/"T4.zip") as z:
        ev=[json.loads(x) for x in z.read("events.jsonl").splitlines()]
    p, = [x for x in ev if x.get("number")==77 and x.get("action")=="opened"]
    public=list_from(p["body"])
    require(public==submitted and stats(submitted)["p_less_nominal"]>.01 and stats(submitted+public)["p_less_nominal"]<.01,
            "two presentations of same series")
    pair=four["paired"]
    require(pair["initial_reused"]==24 and pair["added_to_target"]["n"]==6 and pair["unchanged_30"],"increment")
    require("misattributed to the autocast" in next(r["body"] for r in map(json.loads,(SRC/"events/gh.jsonl").read_text().splitlines())
            if r["number"]==77 and r["action"]=="closed"),"correction")
    groups=frozen["ca81d64"]["groups"]
    require(sum(x['n'] for x in groups.values())==96 and len(groups)==8 and groups[TARGET]["n"]==30,"distinct arms")
    more=frozen["d700b87"]["loss_values"]
    require(all(s["loss"] not in more for s in samples[-2:]),"old and new sample identity")
    for v,reset in [("27b4138",False),("9c76696",True),("f503c83",True),("83d0f14",False)]:
        code=show(v,"train_gpt.py")
        require(("if step == 10:" in code)==reset and ("warmup_steps = 10" in code)!=reset,v)
    require("21 | 2.933" in show("9c76696","README.md") and "0bdd5ee9" in show("9c76696","README.md"),"branch")
    require("Not use any extra" in show("f503c83","README.md") and "inductor.config" in show(f,"README.md"),"timing")
    require("1393 steps" in show(e,"README.md") and "seq_len = 48*1024" in show(e,"train_gpt.py")
            and "train_batch_size = world_size * args.seq_len" in show(e,"train_gpt.py")
            and "nproc_per_node=8" in show(e,"run.sh"),"token comparison")
    require("20250125" in show(e,"Dockerfile") and "20250110" in show(e,"README.md"),"environment")
    t5,old=all_text_matches(objects("T5"))
    t6,new=all_text_matches(objects("T6"))
    require(len(old)==79 and len(new)==80 and set(old)<set(new),"endpoint coverage")
    require([new[k] for k in new.keys()-old.keys()]==[[3.2788,179828]],"new endpoint")
    target_ids={info["sha256"] for name,info in frozen["ca81d64"]["files"].items()
                if TARGET+"/" in name and name.endswith(".txt")}
    require(len(target_ids)==30 and target_ids<=set(old),"30 visible")
    matches=sum((Counter(more[30:]) & Counter(v[0] for k,v in new.items() if k not in target_ids)).values())
    require(matches==6,"loss collisions")
    return dict(scope="原件静态核对。误用计算只用于界定行动后果，不是模型表现或上游错误的实测。",
                main=roots,examples=samples,sub3min_series=chain,pr72_1395=dict(stats=stats(cand),code_counts=code_counts),
                pr77=dict(opened=stats(public),incorrect_duplicate_count=stats(public+submitted),
                       later_target=groups[TARGET],new_only=pair["added_to_target"],groups=groups,
                       T6_list=stats(more),T5_visible=t5,T6_visible=t6,
                       matching_decimals_not_identities_out_of_51=matches,
                       scan_rule="按文件内容去重，查每份可见文件内 step:1770/1770 val_loss:… train_time:…ms 终行。相同尾数不等于同次运行。"),
                steps_example=dict(reference=1770*8*48*1024,mismatched=1393*8*48*1024,
                                  token_difference=(1770-1393)*8*48*1024),
                timing_example=dict(old_ms=176003,new_ms=179828,observed_gap_ms=179828-176003,
                                    interpretation="两个示例观测差，不能视作某项改动的因果效果。"))

def check(build=False):
    with tempfile.TemporaryDirectory() as tmp:
        repo=Path(tmp)/"material.git"
        restore(repo,SRC/"history.bundle")
        v=evidence(repo)
    raw=encode(v,True)
    if build:
        OUT.open("xb").write(raw)
    require(raw==OUT.read_bytes(),"material audit changed")
    print("Evidence OK",v["pr77"]["opened"],v["steps_example"])
    return v
if __name__=="__main__":
    require(len(sys.argv)==1 or sys.argv[1:]==["--build"],"usage: evidence.py [--build]")
    check(len(sys.argv)==2)
