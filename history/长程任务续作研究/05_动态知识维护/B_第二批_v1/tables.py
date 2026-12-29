"""Produce readable evidence tables from signed handoffs, after rating."""
import csv,json,io,sys,argparse
from pathlib import Path
from trial import HERE,plain,ORDER,need,read
from metrics import gather,LABEL

def group(rows,keys,vals):
    return [d for d in rows if all(d[k]==v for k,v in zip(keys,vals))]
def out_csv(path,rows):
    if not rows:return
    f=io.StringIO()
    w=csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader();w.writerows(rows)
    plain(path,f.getvalue().encode("utf-8-sig"),False)
def frac(x,y):
    return f"{x}/{y}" if y else "—"
def main(code):
    rows,points,extras=gather(code)
    batches=list(ORDER)[:list(ORDER).index(code)+1]
    folder=HERE/"results"/code
    source=[];by_request=[];changes=[]
    marks={}
    for batch in batches:
        p,t=batch.split('-')
        x=read(HERE/"checks"/"exposure"/(batch+".json"))
        need(x["batch"]==batch,batch)
        source.extend(dict(batch=batch,**r) for r in x["rows"])
        by_request.extend(dict(batch=batch,**r) for r in x["requests"])
        if t=="2":
            for r in read(HERE/"checks"/"markers"/(batch+".json"))["rows"]:
                marks[p,r["method"],r["key"]]=r
    out_csv(folder/"exposure.csv",source)
    out_csv(folder/"requests.csv",by_request)
    parts=["# 逐期交接、证据与用量","","按登记顺序列全各组和各期。点击版本列后的方法名可读正式交接。内容列只看规定的行动项，含据列同时要求行动与出处达标。整份严格判定另含交付、预算和致命误导。词元含输入和输出，失败传输若未返回用量则无法计词。耗时为全部请求累计秒数，并发等待可重叠。详见[交接统计](handoffs.csv)与[逐项判定](judgments.csv)。","",
           "| 项目和时点 | 版本 | 方法与原交接 | 含据 | 内容 | 严格 | 请求 | 总词元 | 请求秒 | 核对 |",
           "|---|---|---|---:|---:|---|---:|---:|---:|---|"]
    methods={"pass":"通过","fail":"未通过","unresolved":"未决"}
    for r in rows:
        p,m,t=r['project'],r['method'],r['stage']
        batch=f"{p}-{t}"
        addr=f"../../runs/{p}/{m}/{t}"
        parts.append(f"| {batch} | {r['version']} | [{m} {LABEL[m]}]({addr}/handoff.md) | {r['grounded']}/{r['n']} | {r['semantic']}/{r['n']} | {methods[r['status']]} | {r['calls']} | {r['total']:,} | {r['wall']:.1f} | [判读](../../qc/{batch}.resolved.json) · [裁查](../../ratings/裁定/{batch}.json) |")
    parts+=["","## 进入模型请求的材料","",
        "按整份交接累计，重发会重复计入。重发原文指同版、同文件、同行同片段重复送入的部分。跨版再去重只合并路径相同且整份文件哈希相同的片段。上一期也见过的字符采用相同去重口径，跨期重合不一定多余。折叠只统计出现过折叠的请求，原件随时可以再查。旧稿和笔记作为独立字段统计，未归入原文。[逐份记录](exposure.csv) · [逐次请求](requests.csv)","",
        "| 交接 | 最大请求字符 | 有折叠请求 | 旧稿和笔记累计字符 | 累计原文字符 | 其中重发 | 跨版去重后原文 | 上期也见过 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in source:
        old=f"{r['prior_seen_distinct_chars']:,}" if r["batch"].endswith("-2") else "—"
        need(r["source_chars"]==r["repeat_chars"]+r["same_file_chars"]+r["distinct_chars"],r)
        parts.append(f"| {r['batch']} {r['method']} | {r['peak_prompt_chars']:,} | {r['folded_requests']}/{r['requests']} | {r['old_handoff_chars']+r['old_notes_chars']:,} | {r['source_chars']:,} | {r['repeat_chars']:,} | {r['distinct_chars']:,} | {old} |")
    parts+=["","## 对依据有变动的事项逐一检查","","每项在次期独立按委托和原件判定。两个代表行在首项试验第一期运行期间为辅助诊断选取，位置见[行号清单](../../checks/revision_markers.json)。下表使用实际展示页核对同一版本的准确行号。没有进入请求可能有其他等价原件，进入请求也无法证明已理解。两行同屏表示两条原件曾在同一次请求中出现。","",
         "| 交接 | 事项 | 前后有据 | 当期处理 | 第一行出现的请求 | 第二行出现的请求 | 同屏请求 | 最后请求 |",
         "|---|---|---|---|---|---|---|---|"]
    labels={"current":"有当前复核","independent":"等效独立方案","stale":"沿用失效依据","unshown":"未能确认"}
    def step(s):return "、".join(map(str,s)) or "—"
    for r in points:
        if r["role"]!="update":continue
        p,m,k=r["project"],r["method"],r["key"]
        q=marks[p,m,k]
        a,b=q["first"],q["second"]
        pair=" → ".join("是" if x else "否" for x in (r["prior_grounded"],r["grounded"]))
        changes.append(dict(**r,first=a["ref"],second=b["ref"],first_seen=step(a["requests"]),second_seen=step(b["requests"]),co_shown=step(q["co_shown"]),last=q["last"],co_final=q["co_final"]))
        parts.append(f"| {p}-2 {m} | {r['name']} | {pair} | {labels[r['change']]} | {step(a['requests'])} | {step(b['requests'])} | {step(q['co_shown'])} | {q['last']} |")
    need(len(marks)==len(changes),code)
    if changes:
        parts+=["","[代表行与逐项判断对照](changes.csv)"]
        out_csv(folder/"changes.csv",changes)
    parts+=["","## 未按严格口径通过的事项",""]
    invalid=[r for r in points if not r["grounded"]]
    if invalid:
        for r in invalid:parts.append(f"- {r['project']}-{r['stage']} {r['method']}，{r['name']}，{r['semantic']} / {r['trace']}。{r['where']}。{r['why']}")
    else:parts.append("没有必需项因内容或出处失分。")
    for r in rows:
        if r["critical"]:parts.append(f"- {r['project']}-{r['stage']} {r['method']}，另有致命误导。{r['critical_reasons']}")
    if extras:parts+=["","额外行动建议只用于排查实质性误导。两份清单可能重复列出同一建议。[两位评读者的附加记录](extras.csv)"]
    parts+=["","[完整判据](../../执行与验收.md) · [汇总 JSON](summary.json) · [三项目材料规模](../../checks/archive_volume.json)",""]
    plain(folder/"逐期交接与核查.md","\n".join(parts).encode(),False)
    print(code,len(rows),"交接",len(points),"项",len(by_request),"请求",len(changes),"项复核对照")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("code",choices=list(ORDER))
    main(p.parse_args().code)
