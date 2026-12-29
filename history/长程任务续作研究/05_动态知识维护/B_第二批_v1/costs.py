"""Cost and exposure analysis for fully signed projects. No model or counterfactual estimates."""
from collections import Counter
from pathlib import Path
from statistics import median
import argparse,json
from metrics import gather,LABEL
from trial import HERE,plain,need,read,save
from tables import out_csv
terms="prompt_source carried_log same_return earlier_return same_file_other_version also_in_prior first_here".split()
def summarize(records):
    keys="delivered passed calls input output cached total max_prompt folded wall handoff notes".split()
    x={k:sum(r[k] for r in records) for k in keys+terms+["old_initial","old_resent","old_reopened"]}
    x["max_prompt"]=max(r["max_prompt"] for r in records)
    x["wall"]=round(x["wall"],4)
    x["n"]=len(records)
    x["median_tokens"]=median(r["total"] for r in records)
    x["repeated"]=sum(x[k] for k in terms[1:4])
    x["samepath_dedup"]=x["also_in_prior"]+x["first_here"]
    x["from_delivery_percent"]=round(100*x["carried_log"]/x["repeated"],3) if x["repeated"] else None
    need(x["total"]==x["input"]+x["output"],records[0]["method"])
    need(x["prompt_source"]==sum(x[k] for k in terms[1:]),"source conservation")
    return x
def analyze(last):
    docs,_,_=gather(last)
    folder=HERE/"results"/last
    projects=sorted({r["project"] for r in docs})
    extra={}
    for p in projects:
        d=read(HERE/"checks"/"repetition"/(p+".json"))["rows"]
        need(len(d)==8,p)
        for row in d:extra[(p,row["stage"],row["method"])]=row["totals"]
    records=[dict(**z,**extra[z['project'],z['stage'],z['method']]) for z in docs]
    def select(p=None,t=None,m=None):
        data=[r for r in records if (not p or r['project']==p) and (not t or r['stage']==t) and (not m or r['method']==m)]
        return summarize(data)
    rows=[]
    for p in [None,*projects]:
        for stage in (None,1,2):
            for m in [None,*LABEL]:
                rows.append(dict(project=p or "all",stage=stage or "all",method=m or "all",**select(p,stage,m)))
    out_csv(folder/"costs.csv",rows)
    total=select()
    need(total["total"]==read(folder/"summary.json")["total"]["total"],last)
    s=["# 成本来自哪些环节","",
       "同一项目首期建档、次期更新，不把项目内四次重复观察视为独立样本。每列均含交接写作。总词元为输入与输出之和，输入包括回执里标为已缓存的部分。客户端无法核实后台内部的请求或计费策略。两路并发时请求秒数有重叠，不能直接当成用户等待时间。","",
       "| 方式 | 交接通过 | 建档词元 | 更新词元 | 合计 | 输入 | 其中缓存 | 输出 | 单份词元中位数 |",
       "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in [*LABEL,None]:
        a=select(t=1,m=m);b=select(t=2,m=m);r=select(m=m)
        lab=(m+" "+LABEL[m]) if m else "合计"
        s.append(f"| {lab} | {r['passed']}/{r['n']} | {a['total']:,} | {b['total']:,} | {r['total']:,} | {r['input']:,} | {r['cached']:,} | {r['output']:,} | {r['median_tokens']:,.1f} |")
    s+=["","## 逐项目总词元","","| 项目 | F | S | L | R |","|---|---:|---:|---:|---:|"]
    for p in projects:s.append(f"| {p} | "+" | ".join(format(select(p=p,m=m)["total"],",") for m in LABEL)+" |")
    s+=["","## 重复的原文从哪里来","",
        "下表只计送入模型的公开档案原文字符，单位不同于词元。不含旧交接、笔记、路径行号、工具说明和排队未读页。按以下优先顺序分配，每个字符只记一次。横向后六列之和等于原文合计。","",
        "1. **再附旧页**　程序在后续请求中继续附带较早批次的查档结果。这是本实验交互方式的开销。",
        "2. **同批重叠**　一次返回中出现相同版本、路径、行和片段多次。",
        "3. **跨批重叠**　新结果中出现之前批次已显示过的同一版本片段。这里也可能是不同查询返回了相同内容。",
        "4. **跨版复本**　同一次交接里从其他版本看到过相同路径、整文件哈希和位置的片段。",
        "5. **上期见过**　扣除以上各项后，同组上期已经看到过相同路径和整文件内容下的这个片段。",
        "6. **其余**　未按上述条件判重。文件变动一行也会改变整文件哈希，余下的原文不能全部解释为新知识。","",
        "| 方式 | 原文合计 | 再附旧页 | 同批重叠 | 跨批重叠 | 跨版复本 | 上期见过 | 其余 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for m in [*LABEL,None]:
        r=select(m=m)
        s.append("| "+(m or "全部")+" | "+" | ".join(format(r[k],",") for k in terms)+" |")
    x=select(t=2)
    s+=["",f"同一份交接内同版本重复的 {total['repeated']:,} 个原文字符中，{total['carried_log']:,} 个来自程序继续附带查档结果，约占 {total['from_delivery_percent']:.1f}%。"
        "保留原文可能有助于跨次整合证据，没有通过删减重跑测定可节约量。",
        "",f"第二期每组第一次请求随附自己的旧交接和笔记，共 {x['old_initial']:,} 个字符。后续请求继续随附 {x['old_resent']:,} 个字符，主动重新打开 {x['old_reopened']:,} 个字符。"
        "这些内容另计，没有混入原文重复量。可能存在技术上的缓存命中，仍按回执中的完整输入计算。","",
        "[所有分组明细](costs.csv) · [逐请求](requests.csv) · [交接和计量](逐期交接与核查.md) · [分解代码](../../checks/repetition.py)",""]
    plain(folder/"成本分解.md","\n".join(s).encode(),False)
    print(last,total["total"],total["repeated"],total["carried_log"],total["from_delivery_percent"])
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("code",choices=["P1-2","P2-2","P3-2"])
    analyze(ap.parse_args().code)
