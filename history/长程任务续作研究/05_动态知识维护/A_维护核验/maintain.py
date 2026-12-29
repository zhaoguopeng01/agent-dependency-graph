"""In-memory maintenance for one development task. No project files or model access."""
from collections import defaultdict
from dataclasses import dataclass, field
from copy import deepcopy
import re

METRICS = ("tokens", "wall", "fields")
SCOPES = ("S", "T", "all")
RUNS = ("I0", "B1", "B2", "B3", "M1", "M2", "M3")
DIRECTION = {-1: "少", 0: "相同", 1: "多"}


def valid_reference(ref, run):
    if not isinstance(ref, str) or not ref.strip() or ref != ref.strip():
        return False
    # A run address is reserved. Supplementary evidence may use a separate name.
    if re.match(r"^[ST][0-9]{2}/", ref):
        return ref == run
    return True


@dataclass(frozen=True)
class Observation:
    run: str
    metric: str
    value: int | None
    ref: str
    version: int = 1


@dataclass
class Cell:
    version: int = 0
    supports: dict = field(default_factory=dict)
    withdrawn: set = field(default_factory=set)

    def read(self):
        values = set(self.supports.values())
        if len(values) > 1:
            return None, "同版冲突"
        if not values:
            return None, "缺少记录"
        value = next(iter(values))
        return (None, "依据撤回或未判") if value is None else (value, "")


@dataclass
class Totals:
    b: int = 0
    m: int = 0
    members: set = field(default_factory=set)
    issues: dict = field(default_factory=dict)

    def change(self, run, old_value, new_value, reason):
        self.members.add(run)
        if reason:
            self.issues[run] = reason
        else:
            self.issues.pop(run, None)
        delta = (new_value or 0) - (old_value or 0)
        arm = run.split("/")[1][0]
        if arm in ("B", "I"):
            self.b += delta
        if arm in ("M", "I"):
            self.m += delta


class Ledger:
    """Each cell contributes once regardless of the number of corroborating sources."""
    def __init__(self):
        self.batch = 0
        self.cells = {}
        self.totals = defaultdict(Totals)
        self.events = []
        self.history = {}

    def _put(self, run, metric, cell, old):
        value, reason = cell.read()
        for scope in (run[0], "all"):
            self.totals[scope, metric].change(run, old, value, reason)

    def advance(self, batch):
        if type(batch) is not int or batch != self.batch + 1 or batch > 99:
            raise ValueError("批次必须连续，不能跳过未处理的批次")
        if self.batch and self.batch not in self.history:
            raise ValueError("上期尚未签收")
        self.batch = batch
        for s in ("S", "T"):
            for arm in RUNS:
                run = f"{s}{batch:02d}/{arm}"
                for metric in METRICS:
                    if arm == "I0" and metric == "fields":
                        continue
                    self.cells[run, metric] = cell = Cell()
                    self._put(run, metric, cell, None)

    def ingest(self, item):
        if self.batch in self.history:
            raise ValueError("已签收的时点禁止回写")
        key = (item.run, item.metric)
        if (key not in self.cells or not valid_reference(item.ref, item.run)
                or type(item.version) is not int or item.version < 1):
            raise ValueError("时点之外、范围不符或来源缺失")
        v = item.value
        if v is not None and (type(v) is not int or v < 0 or
                              (item.metric == "fields" and v not in (0, 1))):
            raise ValueError("数据类型或单位不符")
        cell = self.cells[key]
        if item.version < cell.version or (item.version, item.ref) in cell.withdrawn:
            self.events.append((self.batch, "忽略旧版", item))
            return
        before, _ = cell.read()
        if item.version > cell.version:
            cell.version = item.version
            cell.supports.clear()
        if item.ref in cell.supports:
            if cell.supports[item.ref] != item.value:
                raise ValueError("同一来源的原件被改写，应使用独立勘误记录")
            return
        cell.supports[item.ref] = item.value
        self.events.append((self.batch, "收件", item))
        self._put(*key, cell, before)

    def withdraw(self, run, metric, ref, notice):
        if self.batch in self.history:
            raise ValueError("已签收的时点禁止回写")
        cell = self.cells[run, metric]
        if (not valid_reference(ref, run) or ref not in cell.supports
                or not valid_reference(notice, run)):
            raise ValueError("缺少待撤回的来源或撤回记录")
        before, _ = cell.read()
        cell.withdrawn.add((cell.version, ref))
        del cell.supports[ref]
        self.events.append((self.batch, "撤回", (run, metric, ref, notice)))
        self._put(run, metric, cell, before)

    def view(self, scope, metric):
        if self.batch < 1 or scope not in SCOPES or metric not in METRICS:
            return {"status": "无适用依据"}
        bucket = self.totals[scope, metric]
        known = not bucket.issues
        direction = DIRECTION[(bucket.m > bucket.b) - (bucket.m < bucket.b)] if known else None
        pairs = self.batch * (6 if scope == "all" else 3)
        return dict(batch=self.batch, scope=scope, metric=metric, pairs=pairs,
                    status="可用" if known else "待核", issues=dict(bucket.issues),
                    B=bucket.b if known else None, M=bucket.m if known else None,
                    direction=direction, source_count=len(bucket.members) - len(bucket.issues),
                    evidence=f"{scope}.{metric}@{self.batch}")

    def trace(self, scope, metric):
        if (scope, metric) not in self.totals:
            raise KeyError("不可追溯的查询")
        members = sorted(self.totals[scope, metric].members)
        return {run: dict(version=self.cells[run, metric].version,
                          sources=dict(sorted(self.cells[run, metric].supports.items())))
                for run in members}

    def archive(self):
        if not self.batch or self.batch in self.history:
            raise ValueError("每批只签收一次")
        snapshot = {}
        for scope in SCOPES:
            for metric in METRICS:
                item = self.view(scope, metric)
                if item["status"] != "可用":
                    change = "暂缓"
                elif self.batch == 1:
                    change = "新增"
                else:
                    prior = self.history[self.batch-1][f"{scope}.{metric}"]["direction"]
                    change = ("恢复" if prior is None else
                              "保持方向" if prior == item["direction"] else "修订方向")
                item["change"] = change
                item["trace"] = self.trace(scope, metric)
                snapshot[f"{scope}.{metric}"] = item
        self.history[self.batch] = snapshot
        return deepcopy(snapshot)
