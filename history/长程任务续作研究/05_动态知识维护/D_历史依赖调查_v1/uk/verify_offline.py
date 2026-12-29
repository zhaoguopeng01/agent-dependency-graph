#!/usr/bin/env python3
"""从封存的英国议会记录重建逐项表。默认仅校验，仅读本目录，无网络与外部程序。"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
S = ROOT / "sources"
PROTOCOL = "da1f5efb4127d032850a1ae0f306c3567ac6020ed32e6fd5861e5decfd465b33"
MANIFEST = "59c0b608a6d7d7368b983b58dac05f66fd9592f7f3b9e5bea8b9276ba4c6a176"
AGENDA = "ea1e244df277948c4a0875d830b0f0786c0c190a463c793287705510459def84"
# 议会 Bill、上院阶段、会期首日和选中清单范围。开发记录与新样本分别输出。
CONFIG = {
    "3156": (3156, 16790, "2022-07-12", 40),
    "3158": (3158, 16553, "2022-07-04", 40),
    "dev": (3021, 16217, "2022-03-29", 274),
    "order": (3153, 17243, "2023-01-30", 40),
}
TERM = {"agreed": "通过", "disagreed": "否决", "withdrawn": "撤回", "not moved": "未动议"}
API = {"Agreed": "通过", "Disagreed": "否决", "Withdrawn": "撤回", "NotMoved": "未动议"}
PAT = re.compile(r"Amendments? (\d+[A-Z]*)(?: (and|to) (\d+[A-Z]*))?"
                 r"(?:, as amendments to Amendment \d+,| \(to Amendment \d+\)|, as amended,)?"
                 r" (agreed|disagreed|not moved|withdrawn)\.")
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raw(file):
    return json.loads((S / file).read_text(encoding="utf-8"))


def check_inputs(pdf):
    assert sha(ROOT / "PROTOCOL.md") == PROTOCOL
    assert sha(ROOT / "sources.json") == MANIFEST
    assert sha(ROOT / "agenda.json") == AGENDA
    entries = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    assert len(entries) == 40 == len({e["name"] for e in entries})
    assert {e["name"] for e in entries} == {e.name for e in S.iterdir() if not e.name.startswith(".")}
    api_files = {}
    for k in ("3156", "3157", "3158", "dev", "order"):
        for pub in raw(k + "_index.json")["publications"]:
            for f in pub["files"]:
                api_files["https://bills-api.parliament.uk" + f["downloadUrl"]] = f["contentLength"]
    for e in entries:
        p = S / e["name"]
        assert sha(p) == e["sha256"] and p.stat().st_size == e["bytes"], e["name"]
        if p.suffix == ".pdf":
            assert e["bytes"] == api_files[e["url"]], e["name"]
    agenda = json.loads((ROOT / "agenda.json").read_text(encoding="utf-8"))
    if pdf:
        from extract_agenda import extract
        assert extract() == agenda, "PDF重抽不一致"
    selected = []
    for i, k in enumerate(("3156", "3157", "3158"), 1):
        meta = raw(k + "_meta.json")
        assert meta["billTypeId"] == 1 and meta["originatingHouse"] == "Lords"
        assert meta["introducedSessionId"] == 37
        papers = raw(k + "_index.json")["publications"]
        assert any(p["title"] == f"HL Bill {i} (as introduced)" for p in papers)
        stages = raw(k + "_stages.json")
        assert len(stages["items"]) == stages["totalResults"]
        rs = [p for p in stages["items"] if p["house"] == "Lords" and p["description"] == "Report stage"]
        if rs:
            selected.append(k)
            assert rs[0]["id"] == CONFIG[k][1] and rs[0]["stageSittings"][0]["date"].startswith(CONFIG[k][2])
        else:
            assert not any(p["house"] == "Lords" and "marshalled list for report" in p["title"].lower() for p in papers)
    assert selected == ["3156","3158"]
    assert set(agenda["3158_list"]) - set(agenda["3158_old"]) == {"6A"}
    assert set(agenda["3158_old"]) <= set(agenda["3158_list"])
    assert min(agenda["3156_sup_b_targets"]) > 40
    assert all(int(re.match(r"\d+", n)[0]) > 40 for n in agenda["3156_sup_a"])
    return agenda


def outcomes(k):
    # 以有效会前编号表作分母，数据库含跨天项目和未编号登记。
    pages = [raw(p.name) for p in sorted(S.glob(k + "_outcomes*.json"))]
    by_id = [p for page in pages for p in page["items"]]
    assert len(by_id) == len({p["amendmentId"] for p in by_id}) == pages[0]["totalResults"]
    by_no = {}
    for p in by_id:
        # 3021 旧记录返回通用阶段编号 4，目录中的上院具体实例为 16217。
        if k=="dev":
            assert any(x["id"]==16217 and x["stageId"]==4 and x["house"]=="Lords"
                       for x in raw("dev_stages.json")["items"])
            assert (p["billId"], p["billStageId"]) == (3021,4)
        else:
            assert (p["billId"],p["billStageId"]) == CONFIG[k][:2]
        n = p["marshalledListText"]
        if n and int(re.match(r"\d+", n)[0]) <= CONFIG[k][3]:
            assert n not in by_no, (k,n)
            by_no[n] = p
    return by_no


def records(k):
    """逐字稿先按正式处置记录分组，再展开组内编号。子案按先于母案的最终处置顺序保留。"""
    events, speakers, lookup = [], {}, {}
    mover = ""
    is_motion = False
    for path in sorted(S.glob(k + "_hansard*.json")):
        j = raw(path.name)
        assert j["Overview"]["Date"].startswith(CONFIG[k][2]) and j["Overview"]["House"] == "Lords"
        assert j["Items"][0]["Value"].startswith("Report")
        for it in j["Items"]:
            num = it["OrderInSection"]
            lookup[(path.name, num)] = it
            v = (it["Value"] or "").strip()
            tag = it["HRSTag"]
            if tag == "hs_TabledBy":
                if v in ("Moved by", "Tabled by"):
                    is_motion, mover = v == "Moved by", ""
                elif it["AttributedTo"]:
                    mover = it["AttributedTo"]
            if tag == "Amendment":
                label = re.search(r"<strong>(\d+[A-Z]*):", v)
                if label and is_motion:
                    speakers[label[1]] = (mover, path.name, num)
            votes = ""
            if it["ItemType"] == "Division":
                parts = v.split("|")
                v = parts[5]
                votes = parts[2] + "/" + parts[3]
            elif tag == "hs_para" and re.search(r"<em>Amendment.*withdrawn\.</em>$", v):
                v = v.split("<em>")[-1].split("</em>")[0]
            elif tag == "hs_para" and k == "dev" and num in (427,436,523):
                found = re.search(r"cannot call Amendments? (\d+)(?: and (\d+))?",v)
                assert found
                events.append(([n for n in found.groups() if n], "主持人制止", path.name, num, votes))
                continue
            elif tag != "hs_Procedure":
                continue
            match = PAT.fullmatch(v)
            if not match:
                continue
            first, join, last, kind = match.groups()
            if int(re.match(r"\d+",first)[0]) > CONFIG[k][3]:
                continue
            nums = [first]
            if join == "to":
                nums = [str(n) for n in range(int(first),int(last)+1)]
            if join == "and":
                nums.append(last)
            events.append((nums, "修改后通过" if ", as amended," in v else TERM[kind],path.name,num,votes))
    return events, speakers, lookup

# 仅人工编码有额外证据的关系。规则在 PROTOCOL.md，未达到门槛的关系不得补作命中。
# 键为 (案, 当次编号)，值为 (前项, 对应处置, 等价当前输入, 定位与理由)。
CHAINS = {
    ("3156","37"): ("36","跳过","现行条文和原行号映射",
       "第29条第4至8款被删，原第24页第6行在第5款内。主持人先预告，结果库标明被阻止。"),
    ("3156","38"): ("36","跳过","现行条文和原行号映射",
       "第29条第4至8款被删，原第24页第13行在第5款内。与37号同一次处置。"),
    ("dev","85"): ("86","改写","已改母案或子案生效记录",
       "Lord Best的子案获准，随后通过修改后的85号。按最终处置排序，原母案已在子案前动议。"),
    ("dev","116"): ("115","跳过","现行条文和原行号映射",
       "第127页第27至32行中的目标文字已删，议长明确制止。"),
    ("dev","118"): ("117","冲突","现行条文和原行号映射",
       "议长明确制止，原第3款被删。结果库标通过，与现场冲突，判为不明。"),
    ("dev","119"): ("117","冲突","现行条文和原行号映射",
       "与118号同次制止，结果库标通过，与现场冲突，判为不明。"),
    ("dev","158"): ("155","跳过","现行条文和原行号映射",
       "第227页第14至17行限额改为零，原金额消失。中间有156和157号合并未动议。"),
    ("dev","159"): ("155","跳过","现行条文和原行号映射",
       "与158号同一次制止，原金额已被155号移除。"),
    ("order","5"): ("1","跳过","有效裁定清单及首次通过记录",
       "1号确立统一定义。记录111预先列出受影响编号，154实际制止，155记未动议。"),
    ("order","14"): ("1","跳过","有效裁定清单及首次通过记录",
       "1号确立统一定义。记录111预告，188合并记未动议，结果库另标本项被阻止。"),
}
NOTES = {
    ("3156","5"): "发言58表示不会要求表决，85记未动议。条后插入与删除原条不是同一种定位，成因不明。",
    ("3156","6"): "说明提及删除第1条后的配套修改，6号仍按原案提出并获准。",
    ("3156","10"): "9号删第4条，10号在该条之后新增条文仍照常提出，随后撤回。",
    ("3156","31"): "实录308至310明示动议，321末尾记撤回，结果库却为NoDecision。保守标不明。",
    ("3156","32"): "实录322未动议，数据库NoDecision未提供原因。",
    ("3156","36"): "副议长Baroness Henig在330预告若通过将影响37和38号，334通过。",
    ("3158","6A"): "7月1日修订清单新增，已在会前可见，表决通过。不能算会中追溯历史。",
    ("3158","7"): "6A已含自然解决方案，7号修改的另一个词仍在。缺少其未动议原因的明确佐证。",
    ("3158","24"): "Baroness Noakes在51表明不拟动议。母案23已提出，子案实际未动议。意向不足以证明前案剥夺提请资格。",
    ("3158","23"): "实录178先提母案，179子案24未动议，180原案通过。以最终处置排序。",
    ("3158","30"): "29号将10年改为7年。规则8.59至8.60允许依现值续改为5年，未见实际改写提请或制止。",
    ("3158","32"): "第11行后续周期与第9行首次期限不同。未动议原因不明。",
    ("order","24"): "111预告不能提请，199只记成组未动议。结果库NotMoved，未按预告单独推定原因。",
}
def classify(k,n,verb,decision):
    if (k,n) in CHAINS:
        origin,kind,sub,note=CHAINS[k,n]
        if kind=="跳过":
            assert (verb=="主持人制止" and decision=="NotMoved") or (verb=="未动议" and decision=="Preempted")
        elif kind=="改写":
            assert verb=="修改后通过" and decision=="Agreed"
        else:
            assert verb=="主持人制止" and decision=="Agreed"
        return ("不明" if kind=="冲突" else "受影响",kind,origin,sub,note)
    note=NOTES.get((k,n),"")
    if verb=="未动议":
        assert decision in ("NotMoved","NoDecision"),(k,n,verb,decision)
        return ("不明","未动议","","",note or "实录未动议，缺少前案导致跳过的直接依据。")
    if API.get(decision)!=verb:
        return ("不明","冲突","","",note or "两种官方记录不一致，保留原始处置。")
    return ("未见受阻","照常提请","","",note or "实际进入动议程序，未见前案引起的跳过或改写。")


def check_chain(k,agenda,lookup,actual):
    def val(row, name=None):
        return lookup[(name or k+"_hansard.json",row)]["Value"]
    if k=="3156":
        assert all(agenda["3156_list"][a][1:3]==[24,b] for a,b in (("36",1),("37",6),("38",13)))
        assert "cannot call Amendments 37 and 38" in val(330)
        assert "leave out subsections (4) to (8)" in val(333)
        assert "36 agreed" in val(334) and "37 and 38 not moved" in val(335)
        assert "Amendment 31 withdrawn." in val(321) and "Moved by" in val(308)
        assert "61 agreed" in val(423)  # 窗外后验核对，不统计
    if k=="3158":
        assert "29 agreed" in val(189) and "30 not moved" in val(190)
        assert "insert “7”" in val(188)
        assert actual["29"]["lineNumber"]==actual["30"]["lineNumber"]==9
        assert "insert “5”" in actual["30"]["summaryText"][0]
        assert "Amendment 24" in val(51) and "shall not move" in val(51)
        assert "Amendment 24 (to Amendment 23) not moved" in val(179)
    if k=="dev":
        fn="dev_hansard_2.json"
        for row,mark in ((310,"86 (to Amendment 85) agreed"),(311,"85, as amended"),
                         (425,"115 agreed"),(427,"cannot call Amendment 116"),(434,"117 agreed"),
                         (436,"cannot call Amendments 118 and 119"),(520,"155 agreed"),
                         (522,"156 and 157 not moved"),(523,"cannot call Amendments 158 and 159")):
            assert mark in val(row,fn)
    if k=="order":
        assert "1 agreed" in val(109) and "5, 14 or 24" in val(111)
        assert "unable to put Amendment 5" in val(154) and "5 not moved" in val(155)
        assert "11 to 18 not moved" in val(188) and "22 to 28 not moved" in val(199)

def build(k,agenda):
    bill,stage,date,limit=CONFIG[k]
    selected = {}
    for name in [k+"_list"] + (["dev_sup"] if k=="dev" else []):
        for n,a in agenda[name].items():
            if int(re.match(r"\d+",n)[0]) <= limit:
                assert n not in selected
                selected[n]=(name,a)
    actual=outcomes(k)
    events,speakers,lookup=records(k)
    observed=[n for ns,*_ in events for n in ns]
    assert len(observed)==len(set(observed)), (k,"重复处置")
    assert set(observed)==set(selected)==set(actual), (k,set(observed)^set(selected),set(selected)^set(actual))
    check_chain(k,agenda,lookup,actual)
    grouped={}
    rows=[]
    for gi,(nums,verb,path,row,votes) in enumerate(events,1):
        for n in nums:
            f,(pn,target,line,_)=selected[n]
            a=actual[n]
            if target is not None:
                assert a["pageNumber"]==target,(k,n,"底稿页不一致")
                if line is not None:
                    assert a["lineNumber"]==line,(k,n,"底稿行不一致")
            lead=next(x["name"] for x in a["sponsors"] if x["isLead"])
            who,source,proposed=speakers.get(n,("","",""))
            if verb in ("未动议","主持人制止"):
                who,source,proposed="","",""
            if verb in ("通过","否决","修改后通过") or (verb=="撤回" and (k,n)!=("dev","35")):
                assert who and proposed,(k,n,verb,"缺少动议")
            decision=a["decision"]
            verdict,kind,origin,sub,note=classify(k,n,verb,decision)
            if origin:
                assert grouped[origin]["实录处置"]=="通过"
                dist=gi-grouped[origin]["组序"]-1
                assert dist>=0
                when="上一组" if not dist else "更早"
                trigger=grouped[origin]["处置序号"]
            else:
                dist=when=trigger=""
            rec={"案号":bill,"阶段号":stage,"议事日":date,"修正号":n,"组序":gi,"同组项数":len(nums),
                 "主列名人":lead,"实际动议人":who,"实录处置":verb,"赞成票与反对票":votes,
                 "结果库处置":decision,"判断":verdict,"判断类型":kind,"前项":origin,
                 "时间关系":when,"间隔组数":dist,"当前替代材料":sub,"理由":note,
                 "清单文件":f+".pdf","清单物理页":pn,"条款号":a["clause"] or "","附表号":a["schedule"] or "",
                 "原印页":target or "","原行":line or "",
                 "修正案数据库ID":a["amendmentId"],"动议实录":source,"动议案文序号":proposed,
                 "处置实录":path,"处置序号":row,"前项处置序号":trigger,
                 "处置记录ID":lookup[(path,row)]["ItemId"]}
            rows.append(rec)
            grouped[n]=rec
    groups=defaultdict(set)
    for rec in rows:
        groups[rec["组序"]].add(rec["判断"])
    by_group=Counter("受影响" if "受影响" in v else "不明" if "不明" in v else "未见受阻" for v in groups.values())
    stats={"项数":len(rows),"组数":len(events),"按项":dict(Counter(r["判断"] for r in rows)),
           "按组":dict(by_group),"实录处置":dict(Counter(r["实录处置"] for r in rows)),
           "冲突号":[r["修正号"] for r in rows if r["判断类型"]=="冲突"],
           "明确受影响号":[r["修正号"] for r in rows if r["判断"]=="受影响"],
           "受影响间隔组数":[r["间隔组数"] for r in rows if r["判断"]=="受影响"]}
    return rows,stats


def csv_bytes(rows):
    buf=io.StringIO(newline="")
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    checked=list(csv.DictReader(io.StringIO(buf.getvalue())))
    assert len(checked)==len(rows) and all(None not in row for row in checked)
    assert not any(v.startswith(("=","+","-","@")) for row in checked for v in row.values())
    return buf.getvalue().encode("utf-8-sig")


def main():
    if not __debug__:
        raise RuntimeError("请在不加 -O 的 Python 解释器中校验")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf",action="store_true",help="以 pypdf 重新解析会前编号表并复查文本锚点")
    parser.add_argument("--build",action="store_true",help="按本地原始记录重建明细和统计")
    args=parser.parse_args()
    agenda=check_inputs(args.pdf)
    rows,stats={},{}
    for k in CONFIG:
        rows[k],stats[k]=build(k,agenda)
        print(k,json.dumps(stats[k],ensure_ascii=False))
    sample=rows["3156"]+rows["3158"]
    dev=rows["dev"]+rows["order"]
    assert len(sample)==74 and len(dev)==316
    assert {(r["案号"],r["修正号"]) for r in sample if r["判断"]=="受影响"}=={(3156,"37"),(3156,"38")}
    assert all(r["时间关系"]=="上一组" for r in sample if r["判断"]=="受影响")
    assert Counter(r["判断"] for r in sample)=={"未见受阻":49,"不明":23,"受影响":2}
    assert Counter(stats["3156"]["按组"])+Counter(stats["3158"]["按组"])=={"未见受阻":42,"不明":14,"受影响":1}
    assert [r["修正号"] for r in sample if r["判断类型"]=="冲突"]==["31"]
    assert sum(r["实录处置"]=="未动议" and r["判断"]=="不明" for r in sample)==22
    assert all(stats[k]["组数"]==sum(stats[k]["按组"].values()) for k in CONFIG)
    targets={"items.csv":csv_bytes(sample),"development.csv":csv_bytes(dev),
             "counts.json":(json.dumps(stats,ensure_ascii=False,indent=2)+"\n").encode("utf-8")}
    for filename,expected in targets.items():
        p=ROOT/filename
        if args.build:
            p.write_bytes(expected)
        assert p.read_bytes()==expected, (filename,"与离线重算不一致")
    print("PASS  40 份快照，74 项预定观察，316 项开发记录。" + ("PDF 已重新解析。" if args.pdf else "已验 PDF 哈希及封存编号表。"))


if __name__=="__main__":
    main()
