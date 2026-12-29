"""用本地 PDF 重建会前编号表与文本锚点。仅重抽时需要 pypdf。"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "sources"


def extract():
    from pypdf import PdfReader

    record = {}
    for file in ["3156_list", "3156_sup_a", "3156_sup_b", "3158_list", "3158_old",
                 "dev_list", "dev_sup", "order_list"]:
        agenda = {}
        dev = file.startswith("dev")
        pat = (r"^(\d+[A-Z]?)\*? (?=Page|Leave|After|Insert|In |Before|At |As )"
               if dev else r"^(\d+[A-Z]*?)★?_\s+")
        for n, page in enumerate(PdfReader(SRC / (file + ".pdf")).pages, 1):
            for row in page.extract_text().splitlines():
                row = row.strip()
                m = re.match(pat, row)
                if not m:
                    continue
                num = m[1]
                assert num not in agenda, (file, n, num)
                line = row[m.end():]
                needle = re.search(r"[Pp]age (\d+)(?:, line (\d+))?", line)
                agenda[num] = [n, int(needle[1]) if needle else None,
                               int(needle[2]) if needle and needle[2] else None,
                               hashlib.sha256(line.encode("utf-8")).hexdigest()]
        record[file] = agenda

    # 逐页验证人工判读所依赖的文本位置。注释中的页号均按 PDF 物理页，起始为 1。
    anchors = {
        "3156_base": {28: ["(4) In section 4", "(5) In section 5", "following an application",
                           "the conversion should take place", "(8) In section 7"]},
        "3156_list": {11: ["leave out subsections (4) to (8)", "37_ Clause 29, page 24, line 6"],
                      12: ["38_ Clause 29, page 24, line 13"]},
        "3156_after": {15: ["11 Local authorities: power to apply for an Academy order"],
                       16: ["12 Schools with a religious character", "13 Sections 11 and 12"],
                       78: ["consultation about conversion", "application under section 3, 3A or 3B"]},
        "3158_base": {8: ["period of 10 years", "not more than 7 years"]},
        "3158_list": {3: ["6A★_ Clause 2", "7_ Clause 2"],
                      9: ["29_ Clause 9, page 4, line 9", "30_ Clause 9, page 4, line 9",
                          "further reduces", "32_ Clause 9, page 4, line 11"]},
        "3158_after": {6: ["period of 7 years", "more than 7 years"]},
        "dev_base": {135: ["120 Meaning of", "dwellings"], 235: ["£15,000", "£10,000"]},
        "dev_after": {135: ["116 Meaning of", "at least two dwellings.", "structurally detached"],
                      240: ["permitted maximum is zero"]},
        "order_list": {1: ["significant harm"], 2: ["more than a minor"], 4: ["more than a minor"],
                       7: ["more than a minor"]},
        "order_after": {5: ["disruption causing significant harm"]},
    }
    for name, check in anchors.items():
        doc = PdfReader(SRC / (name + ".pdf"))
        for pn, tokens in check.items():
            content = " ".join(doc.pages[pn - 1].extract_text().split())
            for token in tokens:
                assert token in content, (name, pn, token)
    unnumbered = []
    for p in PdfReader(SRC / "3156_sup_b.pdf").pages:
        for line in p.extract_text().splitlines():
            if line.startswith("_ "):
                unnumbered.append(int(re.search(r"Clause (\d+)", line)[1]))
    assert unnumbered and min(unnumbered) > 40
    record["3156_sup_b_targets"] = unnumbered
    return record


if __name__ == "__main__":
    data = extract()
    print(json.dumps(data, ensure_ascii=False, indent=1))
