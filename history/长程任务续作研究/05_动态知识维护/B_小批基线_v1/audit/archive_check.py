"""Rebuild the approved archive independently from pre-existing snapshots."""
from dataclasses import dataclass
from hashlib import sha1, sha256
import re

from sol_receipt import PROJECT, check, read, hash_file

SRC = PROJECT/"03_第二阶段"
MONTHS = ("2022-01", "2022-09", "2023-05", "2025-04", "2025-05")
SIZES = ((110, 7978469), (127, 9976663), (145, 12395576), (193, 18964423), (197, 19495116))
GOAL = ("你接手团队的 JavaScript 标准跟踪工作。每次会后请更新 Array.fromAsync 的实现与测试交接单，"
        "让下一位工程师了解工作范围、可以据此修改的测试预期、能对外说明的提案状态和还需确认的事项。"
        "沿用仍然成立的内容，给出能回查的会议原文位置。")
LOCATOR = re.compile(r"^([GN]\d{6}(?:_[a-zA-Z0-9_-]+)?):([0-9]+)(?: (.*))?$")


@dataclass(frozen=True)
class Document:
    code: str
    path: str
    month: str
    text: str
    nbytes: int
    sha256: str


class Archive:
    def __init__(self, end):
        check(end in MONTHS, "未登记的截止月")
        self.end = end
        p1, p2 = SRC/"meta/catalog.json", SRC/"tc39_files.json"
        check(hash_file(p1) == "7fbb4f7c28449bfb38ea9b62ee0685bf45dbcfe561ee0afef497779b09db7133"
              and hash_file(p2) == "f92ce1a3fffe3330b7c726d72de45d27f4104be1c61bc5fb4ef9188220320e76",
              "已固定的上游记录")
        registered = {a.split("/")[-1] + "/" + b: (g, n) for a, b, g, n in read(p2)}
        self.docs = {}
        base = (SRC/"sources").resolve()
        for key, info in sorted(read(p1).items()):
            if info["month"] > end:
                continue
            name = info["path"]
            f = (base/name).resolve()
            check(f.suffix == ".md" and f.relative_to(base).as_posix() == name and
                  (name.startswith("notes/meetings/") or name.startswith("agendas/")), key)
            month = info["month"]
            if name.startswith("notes/"):
                check(f.parent.name == month and key == "N"+month.replace("-", "")+"_"+f.stem, key)
            else:
                check(name == "agendas/" + month.replace("-", "/") + ".md" and
                      key == "G"+month.replace("-", ""), key)
            raw = f.read_bytes()
            git = sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
            check((git, len(raw)) == (info["git"], info["bytes"]) == registered[name], key)
            self.docs[key] = Document(key, name, month, raw.decode(), len(raw), sha256(raw).hexdigest())
        check(self.size() == SIZES[MONTHS.index(end)], f"{end} 日期、范围和大小")
        self.lines = {k: d.text.splitlines() for k,d in self.docs.items()}

    def size(self):
        return len(self.docs), sum(d.nbytes for d in self.docs.values())

    def added(self):
        i = MONTHS.index(self.end)
        return [d.code for d in self.docs.values() if not i or d.month > MONTHS[i-1]]

    def catalogue(self):
        return [dict(id=d.code, month=d.month, name=d.path, bytes=d.nbytes)
                for d in self.docs.values()]

    def document(self, k):
        check(k in self.docs, "非授权档案")
        return self.docs[k].text

    def locate(self, source):
        """For returned tool text only. Model-generated citations are assessed separately."""
        out = []
        for row in source.split("\n"):
            m = LOCATOR.fullmatch(row)
            if m is None:
                continue
            key, n, body = m.group(1), int(m.group(2)), m.group(3) or ""
            check(key in self.lines and 1 <= n <= len(self.lines[key]), f"档案窗口 {key}:{n}")
            check(body == self.lines[key][n-1], f"原文不一致 {key}:{n}")
            out.append((key, n))
        return out


if __name__ == "__main__":
    for month in MONTHS:
        arc = Archive(month)
        print(month, arc.size(), "新增", len(arc.added()))
