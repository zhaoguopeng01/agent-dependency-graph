"""Human-readable longitudinal index. Keeps evaluator references and observed citations separate."""
import argparse
from trial import HERE,need,read,plain
from metrics import gather,LABEL
NAMES={"P1":"pandas 月度对账","P2":"Pillow 商品卡","P3":"Pydantic 签收回执"}
CHANGES={"current":"已复核","independent":"等效路径","stale":"错误沿用","unshown":"未能确认","keep":"保持类"}
SEM={"ok":"可用","wrong":"有误","missing":"缺失","unclear":"未决"}
TRACE={"supported":"有据","partial":"部分有据","unsupported":"出处不支持","missing":"缺出处","unclear":"依据未决","na":"未交付"}
def clean(x):
    return str(x).replace("\n"," ").replace("|","&#124;").replace("[","［").replace("]","］")
def write(code):
    docs,points,_=gather(code)
    folder=HERE/"results"/code
    projects=list(NAMES)[:list(NAMES).index(code[:2])+1]
    evidence={(z["project"],z["stage"],z["method"],z["key"]):z for z in points}
    need(len(evidence)==len(points),code)
    out=["# 交接前后，哪些判断仍能使用","",
        "从预先约定的业务需求进入。各项先展示评估者事前写明的当前条件、变化原因和等效路径，再给出四组两次正式交接的位置。**参考原件与被试实际引用分开。** 原件清单供核查，不给被试计为已读。是否正确、是否有据分别取最终裁判的逐项记录。标为保持类只说明业务要求没变。表内的旧稿沿用检查只读首期答卷和两期原件，属于事后辅助判断，未参与评分。","",
        "[整份交接和开销](逐期交接与核查.md) · [全部判读和理由](judgments.csv) · [旧稿判断规则](../../checks/old_advice/说明.md) · [行为核查](../../checks/行为核查.md)","",
        "下列位置引自评读记录，均指向相应版本的交接全文。需要核对参考原件时，在本批目录执行例如 " +
        "\x60python3 -B cite.py P1 2 excel\x60。也可用完整的 \x60版本/文件:起行-止行\x60 替代事项编号。",""]
    quick=[]
    sections=[]
    for p in projects:
        versions={z['stage']:z['version'] for z in docs if z['project']==p}
        rules=read(HERE/"cases"/p/"key.json")
        old=read(HERE/"checks"/"old_advice"/(p+".json"))
        sections+=[f"## {p}　{NAMES[p]}　{versions[1]} → {versions[2]}","",
                   f"[委托](../../cases/{p}/委托.md) · [版本与原件](../../cases/{p}/evidence.md) · [完整判据](../../cases/{p}/key.json) · [旧稿引文](../../checks/old_advice/{p}.json)",""]
        for item in sorted(rules,key=lambda k:k['change']=="keep"):
            k=item["id"];changed=item["change"]=="update"
            t1,t2=item["t1"],item["t2"]
            ref=lambda t:"、".join("\x60"+a+"\x60" for a in t["refs"])
            tag="需重估" if changed else "仍适用"
            quick.append((p,k,item['name'],tag,len(sections)))
            sections+=[f"### {item['name']}　·　{tag}　·　\x60{k}\x60",""]
            if changed:
                sections+=["**首期**　"+t1["need"],"","**次期**　"+t2["need"],""]
            else:
                need(t1["need"]==t2["need"],k)
                sections+=["**两期要求**　"+t2["need"],""]
            sections+=["**依据与边界**　"+item["why"],"","**可接受做法**　"+t2["allow"],"",
                       "| 工作方式 | 首期交接位置 | 次期交接位置 | 次期判定 | 旧稿处置在次期 |","|---|---|---|---|---|"]
            for m in LABEL:
                a,b=[evidence[p,t,m,k] for t in (1,2)]
                def link(t,x):
                    return f"[{clean(x['where'])}](../../runs/{p}/{m}/{t}/handoff.md)　{SEM[x['semantic']]}，{TRACE[x['trace']]}"
                prior=old[a["identifier"]][k]["分类"] if changed else "未另审"
                sections.append(f"| {m} {LABEL[m]} | {link(1,a)} | {link(2,b)} | {CHANGES[b['change']]} | {prior} |")
            sections+=["","首期参考原件　"+ref(t1),"","次期参考原件　"+ref(t2),"",
             f"[首期判读](../../qc/{p}-1.resolved.json) · [次期判读](../../qc/{p}-2.resolved.json)",""]
    out+=["| 项目 | 项目内可查事项 | 状态 |","|---|---|---|"]
    offset=len(out)+len(quick)+2
    for p,k,title,tag,pos in quick:
        need(sections[pos].startswith("### "+title),k)
        out.append(f"| {p} | [{title}](逐项依据.md#L{offset+pos}) | {tag} |")
    out+=[""]+sections
    for p,k,title,tag,pos in quick:need(out[offset+pos-1].startswith("### "+title),k)
    plain(folder/"逐项依据.md","\n".join(out).encode(),False)
    print(code,len(quick),"个事项",len(evidence),"个判读位置")
if __name__=="__main__":
    q=argparse.ArgumentParser()
    q.add_argument("code",choices=[p+"-2" for p in NAMES])
    write(q.parse_args().code)
