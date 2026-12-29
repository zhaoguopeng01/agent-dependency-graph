"""Read a verified report for one scope and cutoff. The output is not an agent score."""
import argparse
from decimal import Decimal
from replay import HERE, DATA, OUT, read, require, digest, check_scope

DOMAINS = {"all":"全部项目", "S":"软件", "T":"会务"}
NAMES = {"tokens":"累计词元", "wall":"累计请求秒数", "fields":"续作关键字段初核通过数"}


def checked_frame(t):
    require(type(t) is int and 1 <= t <= 6, "没有这个截止批次的签收记录")
    path = OUT/f"批次{t}.json"
    # Integrity guard for offline inspection of a completed replay only.
    seal = read(HERE/"原件核对/核对结果.json")["replay_sha256"][str(t)]
    require(digest(path) == seal, "回放文件与已核验原件不符")
    frame = read(path)
    require(frame["through"] == t, "截止批次错误")
    return frame


def value(item, arm):
    x = item[arm]
    if item["metric"] == "wall":
        return f"{Decimal(x)/10000:.4f}"
    if item["metric"] == "fields":
        return f"{x}/{item['pairs']}"
    return f"{x:,}"


def brief(t, scope, state):
    require(scope in DOMAINS, "没有适用于该范围的已核验知识")
    result = [f"Sol 开发记录 · 截至第 {t} 批 · {DOMAINS[scope]}",
              "普通复核为 B，按交付复核为 M。各自总开销含一次建档。"]
    for metric, label in NAMES.items():
        row = state[f"{scope}.{metric}"]
        require((row["batch"],row["scope"],row["metric"]) == (t,scope,metric), "范围或时点错配")
        if row["status"] != "可用":
            note = "待核，" + "、".join(f"{x} {v}" for x,v in row["issues"].items())
        else:
            direction = "两者相同" if row["direction"] == "相同" else "M 更" + row["direction"]
            note = f"B {value(row,'B')}，M {value(row,'M')}，{direction}。{row['change']}"
        result.append(f"{label}　{note}〔{row['evidence']}〕")
    result.append("仅限该批次前已签收的样本（含本批）。不能推断稳定提速、完整交付效果或其他模型表现。")
    result.append(f"依据在 回放/批次{t}.json 的 state 下，各项 trace 可回查对应批次的 new 与原交接。")
    return "\n".join(result)


def source(t, scope, metric, run):
    require(scope in DOMAINS and metric in NAMES, "当前任务没有相应依据")
    row = checked_frame(t)["state"][f"{scope}.{metric}"]
    require(run in row["trace"], "该记录不属于此时点的这项判断")
    batch = int(run[1:3])
    require(batch <= t, "不能查阅未来证据")
    location = checked_frame(batch)["new"][run]
    path = DATA/location["raw"]
    require(digest(path) == location["sha256"], "原交接已变化")
    manifest = check_scope()
    for part in ("source","check"):
        rel = location[part].split("#")[0]
        require(digest(DATA/rel) == manifest[rel], "引用已变化")
    return "\n".join([f"{row['evidence']}  {run}", str(path),
                     str(DATA/location["source"]), str(DATA/location["check"])])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--through", type=int, choices=range(1,7), required=True)
    p.add_argument("--scope", choices=DOMAINS.keys(), required=True)
    p.add_argument("--trace", nargs=2, metavar=("指标", "交接"))
    a = p.parse_args()
    if a.trace:
        print(source(a.through, a.scope, *a.trace))
    else:
        print(brief(a.through, a.scope, checked_frame(a.through)["state"]))
