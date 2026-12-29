"""One offline verification command for this development milestone (stdlib only)."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
A = HERE / "A_维护核验"
B = HERE / "B_样例准备"
QUESTION = "a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def file_json(p):
    return json.loads(p.read_bytes())


def link_targets(text):
    # Inline code such as d['op'](arg) is not a link. Keep links on the same line.
    prose = re.sub(r'(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)', 'CODE', text)
    return re.findall(r"\]\(([^)]+)\)", prose)


def run(path, *args):
    result = subprocess.run([sys.executable, "-B", *args], cwd=path, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    print("已核验", *args)
    return result.stdout + result.stderr


def verify():
    main = HERE.parent/"README.md"
    q, = [line[2:] for line in main.read_text().splitlines() if line.startswith("> ")]
    check(hashlib.sha256(q.encode()).hexdigest() == QUESTION ==
          file_json(A/"范围锁定.json")["question_sha256"], "核对研究问题原文")
    print("研究问题与确认原文逐字一致")
    run(A,"replay.py")
    run(A,"check_raw.py")
    run(A,"compare.py")
    tests = run(A,"-m","unittest","-q","test_ledger")
    check("Ran 20 tests" in tests and "OK" in tests, "异常核验有缺漏")
    print("20 个受控用例通过")
    audit = file_json(A/"原件核对/核对结果.json")
    result = file_json(A/"回放/对照结果.json")
    check((audit["requests"],audit["handoffs"],audit["states"],audit["evidence_occurrences"])
          == (205,84,54,1680), "原件、分母或引用项次不一致")
    check(audit["counts"] == {"新增":9,"修订方向":2,"保持方向":43}, "变化分类")
    check(audit["changed"] == ["S.wall@4","S.wall@6"], "变化时点")
    for method, scores in {"maintain":(54,54),"rebuild":(54,54),"sum":(54,54),
                           "last_valid":(52,9),"latest_batch":(45,9)}.items():
        r = result["results"][method]
        check((r["direction_ok"],r["both_totals_ok"]) == scores, method)
    check(sum(result["accounting"]["snapshot_bytes"]) == 241068, "完整审计记录大小")
    check((result["accounting"]["append_visits"],result["accounting"]["rebuilt_visits"]) == (84,294),
          "交接记录访问计数")
    sys.path.insert(0, str(A))
    from context import checked_frame, brief, source
    sizes = []
    for i in range(1,7):
        state = checked_frame(i)["state"]
        for scope in ("S","T","all"):
            text = brief(i,scope,state)
            ids = re.findall("〔([^〕]+)〕",text)
            check(set(ids) == {f"{scope}.{name}@{i}" for name in ("tokens","wall","fields")},
                  (scope,i,"简报引用"))
            sizes.append(len(text.encode()))
    check((min(sizes),max(sizes)) == (589,628), "简报正文大小")
    check("S01/B1/final.json" in source(6,"S","wall","S01/B1"), "有效来源未成功解析")
    for invalid in [(1,"S","wall","S06/B1"),(1,"S","wall","T01/B1"),
                    (1,"S","fields","S01/I0"),(1,"S","full_delivery","S01/B1")]:
        try:
            source(*invalid)
        except ValueError:
            continue
        raise ValueError(f"越界查询被接受 {invalid}")
    print("18 个范围及时点简报和正反例查询通过")
    run(B,"verify_sample.py")
    windows = run(B,"window.py")
    print(windows.strip())
    links = 0
    check(link_targets("`d['fn'](x)` [定位](a.md#L2) ``d['op'](`x`)`` [`键`](b.md)")
          == ['a.md#L2', 'b.md'], '行内代码和同一行的链接未正确分开')
    for page in (main,*HERE.rglob("*.md")):
        for ref in link_targets(page.read_text()):
            if ref.startswith(("https://","http://","#")):
                continue
            loc, _, fragment = ref.partition("#")
            target = page.parent/loc
            check(target.is_file(), (page,loc))
            if fragment.startswith("L"):
                check(0 < int(fragment[1:]) <= len(target.read_text().splitlines()), ref)
            links += 1
    print("本地链接通过",links,"条。未调用被试模型。")


if __name__ == "__main__":
    verify()
