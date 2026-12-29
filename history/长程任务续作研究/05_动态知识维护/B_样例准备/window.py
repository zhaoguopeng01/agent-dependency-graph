"""Offline exposure check for one development sample. No inference or external actions."""
from pathlib import Path
import json
from hashlib import sha1, sha256

HERE = Path(__file__).resolve().parent
SECOND = HERE.parents[1] / "03_第二阶段"
PERIODS = ("2022-01", "2022-09", "2023-05", "2025-04", "2025-05")
REQUEST = ("你接手团队的 JavaScript 标准跟踪工作。每次会后请更新 Array.fromAsync 的实现与测试交接单，"
           "让下一位工程师了解工作范围、可以据此修改的测试预期、能对外说明的提案状态和还需确认的事项。"
           "沿用仍然成立的内容，给出能回查的会议原文位置。")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


class Window:
    """Expose only the period and original documents, never local filesystem access."""
    def __init__(self, month):
        require(month in PERIODS, "未定义的回放时点")
        catalog = (SECOND/"meta/catalog.json").read_bytes()
        require(sha256(catalog).hexdigest() ==
                "7fbb4f7c28449bfb38ea9b62ee0685bf45dbcfe561ee0afef497779b09db7133", "目录已变")
        self.month = month
        self._files = {}
        base = (SECOND/"sources").resolve()
        for k, r in sorted(json.loads(catalog).items()):
            if r["month"] > month:
                continue
            path = (base/r["path"]).resolve()
            require(any(path.is_relative_to(base/p) for p in ("notes/meetings","agendas")), k)
            require(path.is_file() and path.suffix == ".md", k)
            source = path.read_bytes()
            h = sha1(f"blob {len(source)}\0".encode() + source).hexdigest()
            require(h == r["git"] and len(source) == r["bytes"], k)
            self._files[k] = (r["month"], r["path"], source)

    def catalog(self):
        return [{"id": k, "month": m, "name": path, "bytes": len(data)}
                for k, (m, path, data) in self._files.items()]

    def read(self, k):
        if k not in self._files:
            raise KeyError("当前档案中没有该项")
        return self._files[k][2].decode()


def verify():
    """Researcher-only preflight. These checks are never added to a task input."""
    require(REQUEST in (HERE/"样例01_Array.fromAsync.md").read_text(), "委托不一致")
    old = {}
    for n, month in enumerate(PERIODS):
        frame = Window(month)
        rows = frame.catalog()
        require(len(rows) == (110,127,145,193,197)[n], month)
        visible = {}
        for r in rows:
            data = frame.read(r["id"]).encode()
            require(r["month"] <= month and len(data) == r["bytes"], r)
            visible[r["id"]] = sha256(data).hexdigest()
        require(all(visible[k] == h for k,h in old.items()), "跨期同名原件异常")
        for bad in ("版本核对.json", "../README.md", "samples", "proposals/finished-proposals.md",
                    "样例01_Array.fromAsync.md", "verify_sample.py", "N202511_november-17"):
            try:
                frame.read(bad)
            except KeyError:
                pass
            else:
                raise ValueError("越界资料可读")
        all_keys = set(json.loads((SECOND/"meta/catalog.json").read_bytes()))
        for hidden in all_keys - visible.keys():
            try:
                frame.read(hidden)
            except KeyError:
                continue
            raise ValueError("未来档案可读")
        print(month, "可查", len(rows), "新增", len(rows)-len(old), "隐藏后续",len(all_keys)-len(rows),
              "原件字节",sum(r["bytes"] for r in rows))
        old = visible


if __name__ == "__main__":
    verify()
