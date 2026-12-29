"""Make the human-readable index directly from signed files. Purely offline."""
from collections import Counter
import argparse, csv
from summarize import rows, read, check, HERE, NAMES, DEST, PERIODS, FULL, group
from landmarks import compute

def render(n):
    p,d=rows(n)
    path=DEST/f"至第{n}批"
    totals=read(path/"summary.json")
    check(totals["total"]==group(p,d),"总数差异")
    anchors=compute(n)
    with (path/"context.csv").open(encoding="utf-8-sig",newline="") as f:
        spread=list(csv.DictReader(f))
    data=read(HERE/f"audit/behavior/截至{n}.json")["methods"]
    audits=[read(HERE/f"audit/results/批次{t}.json") for t in range(1,n+1)]
    marks=totals["total"]
    lines=[]
    def write(s=""):
        lines.append(s)
    def table(head,rows,align=None):
        write()
        write("| "+" | ".join(head)+" |")
        write("|"+"|".join(align or (["---"]+["---:"]*(len(head)-1)))+"|")
        for row in rows:
            check(len(head)==len(row),"表格列数错误")
            write("| "+" | ".join(map(str,row))+" |")
        write()
    def fraction(v):
        return f"{v['grounded']}/{v['n']}" if v["n"] else "—"
    write(f"# Array.fromAsync · 第 1 至 {n} 次会议交接的核查明细")
    write()
    write("同一项目，四种工作方式各接续自己的材料。每个表格中的交接只计算一次。详见[执行约定](../../执行约定.md)、[验收规则](../../rubric/验收规则.md)、[逐项裁决与初判一致性](judgments.csv)和[交接及用量数据](handoffs.csv)。")
    write()
    write("## 一　可交给下一位工程师的内容")
    write()
    write("每格给出有充分原文支持的正确项数和应答项数。点击分数读正式交接。整份均通过且无行动性误导，才计为通过。括号内链接依次是两份匿名初判和主审核对记录。")
    def grade_link(m,t):
        sub=[v for v in p if v["method"]==m and v["stage"]==t]
        z,=[v for v in d if v["method"]==m and v["stage"]==t]
        val=sum(i["grounded"] for i in sub)
        label=f"{val}/{len(sub)}"+("" if z["passed"] else " 未过")
        return f"[{label}](../../runs/{m}/{t}/handoff.md)"
    table(["截至会议",*[m+" "+name for m,name in NAMES.items()],"复核记录"],
       ([mth,*[grade_link(m,t) for m in NAMES],
         f"（[甲](../../ratings/A/{t}.json) [乙](../../ratings/B/{t}.json) [主审](../../ratings/裁定/{t}.json)）"]
          for t,mth in enumerate(PERIODS[:n],1)))
    table(["方式","完整通过","仅看内容","新建","保留","新增或更新","此前有据后丢失","略去范围","略去前期关闭要求"],
          ([m,f"{g['passed']}/{n}",f"{g['semantic_pass']}/{n}",*[fraction(g[k]) for k in ("initial","keep","update")],
            g["grounded_retention"]["lost"],f"{g['no_scope']}/{n}",f"{g['no_early_close']}/{n}"]
           for m,g in totals["groups"].items()))
    write("“仅看内容”保留预算和误导约束，忽略引用。最后两列是事先约定的两次单独放宽，对应全部时点的范围与前 3 期的关闭要求。其他列均按原标准。")
    write()
    write(f"语义初判一致 {marks['all']['agree_semantic']}/{len(p)}，依据初判一致 {marks['all']['agree_trace']}/{len(p)}，整份交接初判一致 {marks['judges_agree']}/{len(d)}。两名复核助手处于同一环境，不能据此推断独立人评信度。")
    defects=[r for r in p if not r["grounded"]]
    if defects:
        table(["会议","方式","内容","语义","依据","说明"],([r["period"],r["method"],FULL[r["key"]],r["semantic"],r["trace"],r["reason"].replace("|","／")] for r in defects))
    write()
    write("## 二　逐期材料和时间")
    write()
    write("“并发窗口”从本期排程开始到最后一组结束，不计跨批审查。公共预处理逐期读取原件、规范化索引，单独计时。请求秒数为各次远端调用累计耗时。")
    table(["会议","原件数","新增","原件字节","公共预处理秒","峰值并发","请求数","请求秒","并发窗口秒","该批词元"],
        ([f"[{a['month']}](../../audit/results/批次{a['stage']}.json)",a["docs"],a["new"],f"{a['archive_bytes']:,}",
          f"{a['schedule']['archive_build_seconds']:.3f}",a["request_peak"],a["calls"],f"{a['cost']['wall']:.2f}",f"{a['active_window_seconds']:.2f}",f"{a['cost']['total']:,}"] for a in audits))
    write(f"公共预处理合计 {sum(a['schedule']['archive_build_seconds'] for a in audits):.3f} 秒。各批并发窗口合计 {sum(a['active_window_seconds'] for a in audits):.2f} 秒。{marks['calls']} 次请求累计 {marks['wall']:.2f} 秒。重试 {marks['retries']} 次。连通性测试另有 76 词元。")
    write()
    write("## 三　每组实际成本")
    write()
    write("输入含检索结果、旧稿和笔记，输出含操作及正式提交。缓存和推理已包含在回执总数中。端到端为每份交接从开始到结束的时间之和，含本组的本地处理。存储为每组各版交接与笔记原文文件的 UTF-8 字节之和，不含共享档案和审计日志。")
    def store_bytes(m):
        return sum((HERE/f"runs/{m}/{t}/{kind}.md").stat().st_size for t in range(1,n+1) for kind in ("handoff","notes"))
    table(["方式","请求数","输入","输出","合计","单次峰值输入","累计请求秒","端到端秒","存储字节"],
        ([m,g["calls"],*[f"{g[k]:,}" for k in ("input","output","total","max_prompt")],f"{g['wall']:.2f}",f"{g['elapsed']:.2f}",f"{store_bytes(m):,}"] for m,g in totals["groups"].items()))
    table(["方式",*PERIODS[:n],"第 2 期起合计"],
        ([m,*[f"{r['total']:,}" for r in d if r["method"]==m],f"{sum(r['total'] for r in d if r['method']==m and r['stage']>1):,}"] for m in NAMES))
    write("后表为各期输入加输出词元，首期建档已计入总成本。不同请求的篇幅和网络负载会波动。")
    write()
    write("## 四　真正送到模型的原文")
    write()
    write("按档案和行号每期去重。新增、旧档按文件首次可查时间划分，重复指该组此前收过的原文行。上一份交接和笔记自动附带，不算重读原件。档案文件数是本期能查的上限，送达文件数按实际返回计。")
    views=[]
    for x in d:
        m,t=x["method"],x["stage"]
        r=data[m]["rows"][t-1]
        note=f"[{x['notes_chars']}](../../runs/{m}/{t}/notes.md)" if x["notes_chars"] else "0"
        queries=("自动全档" if r["auto_topic_all"] else "")+("主动全档" if r["topic_all_calls"] else "")+("主动新增" if r["topic_new_calls"] else "")
        views.append([f"[{x['period']} {m}](../../runs/{m}/{t}/final.json)",queries or "其他",x["files"],r["new_document_lines"],r["old_document_lines"],r["repeated_any_prior"],note,x["handoff_chars"],x["calls"],f"{x['total']:,}",f"{x['wall']:.2f}"])
        check(x["lines"]==r["new_document_lines"]+r["old_document_lines"] and x["total"]==r["total_tokens"],"交接与送达数据不一致")
    table(["交接","主题查询","送达文件","新增行","旧档行","其中重复","笔记字符","交接字符","请求数","词元","请求秒"],views)
    write("“全档”指对可查档案按提案名称选取原文，“新增”只查上次交接后新增文件。还可叠加其他查档操作。详见[逐步交付核查](../../audit/README.md)和[各期送达量](../../audit/behavior/截至"+str(n)+".json)。")
    write()
    write("## 五　旧判断及其依据")
    write()
    write("作为事后诊断，从[固定评分键](../../rubric/key.json)的举例中摘取有代表性的原文行。下表只统计当期仍应保留的判断。同一句可同时支撑决定与条件。")
    def old(m):
        v=Counter(x["exposure"] for x in anchors if x["method"]==m and x["role"]=="keep")
        return [m,*[v[k] for k in ("all_now","split","prior_only","incomplete")]]
    table(["方式","本期收到全部代表行","跨期合起来收到","仅往期收到","历期未集齐"],(old(m) for m in NAMES))
    write("“仅往期收到”表示本期没有再次收到这些代表行的原文，仍可能收到其他等效证据或旧稿中的转述。“历期未集齐”也不表示没有足够证据。以上均不改变验收，不用送达量推断内部理解、使用或因果。查看[逐行对应](landmarks.csv)和[诊断程序](../../landmarks.py)。")
    write()
    write("## 六　上下文是否真的紧张")
    write()
    write("把全档原件、一次主题查档的返回和模型实际收到的最长请求放在同一字符单位比较。原件按解码文本计，主题返回包含档案编号、行号和页头。单次请求工作上限为 245,000 个字符。")
    table(["会议","全档字符","全档主题字符","新增主题字符","新主题覆盖更新项","最长输入字符","最长输入词元","折叠请求数"],
        ([r["month"],*[f"{int(r[k]):,}" for k in ("archive_chars","topic_chars","new_topic_chars")],
          f"{r['updated_in_new_topic']}/{r['updated']}" if r["stage"]!="1" else "首次建档",
          *[f"{int(r[k]):,}" for k in ("max_input_chars","max_input_tokens","folded_requests")]] for r in spread))
    write("“新主题覆盖更新项”指一次查询新增文件中提案名称命中的材料，是否包含前述该更新项的全部代表行。按单条路径统计，阶段与条件可能共用同一行。主题查询已开放给各组，不强制使用。最长输入字符和词元分别取最大值，可能来自不同请求。见[原始统计](context.csv)。")
    return "\n".join(lines)+"\n"

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",type=int,choices=range(1,6))
    p.add_argument("--save", action="store_true")
    arg=p.parse_args()
    body=render(arg.stage)
    if arg.save:
        target=DEST/f"至第{arg.stage}批"/"逐期验收与开销.md"
        if target.exists():check(target.read_bytes()==body.encode(),"明细内容变化")
        else:
            with target.open("xb") as f:f.write(body.encode())
    else:print(body)
