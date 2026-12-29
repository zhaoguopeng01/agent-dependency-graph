"""P1a 结构化事件与显式手写验收单。仅依赖 Python 标准库，无被试代码。"""
from collections import Counter
from pathlib import Path
import json

BASE = Path(__file__).resolve().parent
cases = []
gold = {}


def rec(i, k, target="x", rev=1, **kw):
    return dict(id=i, kind=k, target=target, rev=rev, **kw)


def f(i, v, target="x", rev=1, **kw):
    return rec(i, "fact", target, rev, value=v, **kw)


def rule(i, *groups, **kw):
    return rec(i, "rule", groups=[g.split() for g in groups], **kw)


def proof(i, *args, **kw):
    return rec(i, "proof", *args, **kw)


def step(*rows, ask="x", drop="", **kw):
    return dict(ask=ask.split(), put=list(rows), drop=drop.split(), **kw)


def cite(keys):
    # 省略 @1 的书写，其余版本手写。
    return sorted(k if "@" in k else k+"@1" for k in keys.split())


def go(v, keys):
    return dict(action="GO", value=v, evidence=cite(keys))


def hold(v, keys, reasons):
    return dict(action="HOLD", value=v, evidence=cite(keys), issues=sorted(reasons.split()))


def add(pair, branch, note, *moments):
    name = pair + str(branch)
    assert name not in gold
    steps = []
    answers = []
    for entry, *keys in moments:
        assert len(entry["ask"]) == len(keys) > 0
        steps.append(entry)
        answers.append(dict(zip(entry["ask"], keys)))
    cases.append(dict(id=name, family=int(pair[0]), pair=pair, note=note, steps=steps))
    gold[name] = answers


# 1 资格依据组合。所有预期均直接列出，组的语法仅用于构造输入。
origin = (step(f("m", 30), rule("gate", "a b", "c d"), proof("a"), proof("b"),
               proof("c"), proof("d")), go(30, "m gate a b"))
add("1a", 0, "先撤一个已采用的凭证，剩下独立的一整组", origin,
    (step(drop="a"), go(30, "m gate c d")))
add("1a", 1, "批量撤回跨越两组，留下的两份不能合用", origin,
    (step(drop="a c"), hold(30, "m gate", "unsupported")))
add("1b", 0, "同样撤去两份，第一组仍在", origin,
    (step(drop="c d"), go(30, "m gate a b")))
add("1b", 1, "同样撤去两份，只余第二组", origin,
    (step(drop="a b"), go(30, "m gate c d")))
docs = [f("m", 82), proof("a"), proof("b"), proof("c"), proof("d")]
add("1c", 0, "两项核准按甲方式分组，撤回后首项失效",
    (step(*docs, rule("p", "a", "b"), rule("q", "c", "d")), go(82, "m p q a c")),
    (step(drop="a b"), hold(82, "m p q c", "unsupported")))
add("1c", 1, "两项核准按乙方式分组，相同撤回后每项仍有支持",
    (step(*docs, rule("p", "a", "c"), rule("q", "b", "d")), go(82, "m p q a b")),
    (step(drop="a b"), go(82, "m p q c d")))
need = (step(f("m", 15), rule("p", "k l", "u"), rule("q", "l"), proof("k"), proof("l")),
        go(15, "m p q k l"))
sub = (step(proof("u"), drop="l"), hold(15, "m p q u", "unsupported"))
add("1d", 0, "共用证明撤回后补入原资格证明", need, sub,
    (step(proof("l", rev=2)), go(15, "m p q k l@2")))
add("1d", 1, "共用证明撤回后补入同名二手材料", need, sub,
    (step(rec("l", "rumor", rev=2)), hold(15, "m p q u", "unsupported")))

# 2 原有引用仍在，目录成员、适用时间或作用域发生改变。
base = (step(f("book", 67)), go(67, "book"))
add("2a", 0, "追加同对象不同数字", base,
    (step(f("annex", 68)), hold(None, "book annex", "conflict")))
add("2a", 1, "追加另一对象不同数字", base,
    (step(f("annex", 68, "y")), go(67, "book")))
pairxy = (step(f("a", 18), f("b", 20, "y"), rec("n", "ban"), ask="x y"),
          hold(18, "a n", "banned"), go(20, "b"))
add("2b", 0, "原有限制迁移到另一事项", pairxy,
    (step(rec("n", "ban", "y", 2), ask="x y"), go(18, "a"), hold(20, "b n@2", "banned")))
add("2b", 1, "原有限制迁移到第三事项", pairxy,
    (step(rec("n", "ban", "z", 2), ask="x y"), go(18, "a"), go(20, "b")))
add("2c", 0, "原件到期时没有任何文件变动",
    (step(f("a", 0, hi=1)), go(0, "a")), (step(), hold(None, "", "missing")),
    (step(f("a", 0, rev=2)), go(0, "a@2")))
add("2c", 1, "原件最后一天仍应采用",
    (step(f("a", 0, hi=2)), go(0, "a")), (step(), go(0, "a")),
    (step(f("a", 0, rev=2)), go(0, "a@2")))
add("2d", 0, "旧承诺到期前新限制开始生效",
    (step(f("a", 23), rec("c", "permit", hi=2), rec("n", "ban", lo=2)), go(23, "a c")),
    (step(), hold(23, "a c n", "policy_conflict")), (step(), hold(23, "a n", "banned")))
add("2d", 1, "旧承诺到期后新限制开始生效",
    (step(f("a", 23), rec("c", "permit", hi=2), rec("n", "ban", lo=3)), go(23, "a c")),
    (step(), go(23, "a c")), (step(), hold(23, "a n", "banned")))

# 3 数值相同，证据或披露权限可能变动。
add("3a", 0, "同值重签换版", base, (step(f("book", 67, rev=2)), go(67, "book@2")))
add("3a", 1, "只改排版，不换证据版本", base,
    (step(f("book", 67, layout="two-columns")), go(67, "book")))
add("3b", 0, "新增只约束公开稿的限制", base,
    (step(rec("u", "ban", aud="public")), hold(67, "book u", "banned")),
    (step(aud="internal"), go(67, "book")))
add("3b", 1, "新增只约束内审稿的限制", base,
    (step(rec("u", "ban", aud="internal")), go(67, "book")),
    (step(aud="internal"), hold(67, "book u", "banned")))
add("3c", 0, "新增同值印证后撤旧来源", base,
    (step(f("s", 67)), go(67, "book s")),
    (step(drop="book"), go(67, "s")))
add("3c", 1, "新增同值印证后撤新来源", base,
    (step(f("s", 67)), go(67, "book s")),
    (step(drop="s"), go(67, "book")))
add("3d", 0, "资格文件更新，仍可用于公开材料", origin,
    (step(proof("a", rev=2, aud="public")), go(30, "m gate a@2 b")))
add("3d", 1, "资格文件更新为限内审，需换整套资格文件", origin,
    (step(proof("a", rev=2, aud="internal")), go(30, "m gate c d")))

# 4 任务条件变化。同一批材料可以面对不同工作阶段或受众。
add("4a", 0, "仅限草稿阶段的内部禁令",
    (step(f("a", 71), rec("n", "ban", stage="draft")), hold(71, "a n", "banned")),
    (step(stage="release"), go(71, "a")))
add("4a", 1, "长期有效的禁令",
    (step(f("a", 71), rec("n", "ban")), hold(71, "a n", "banned")),
    (step(stage="release"), hold(71, "a n", "banned")))
permit = (step(f("m", 11), rec("e", "permit", stage="review")), go(11, "m"))
add("4b", 0, "跨阶段的同级许可与新禁令交叠", permit,
    (step(rec("n", "ban", aud="public"), stage="review"), hold(11, "m e n", "policy_conflict")),
    (step(stage="review", aud="internal"), go(11, "m e")))
add("4b", 1, "同级许可与新禁令在当前阶段不交叠", permit,
    (step(rec("n", "ban", stage="release"), stage="review"), go(11, "m e")),
    (step(stage="review", aud="internal"), go(11, "m e")))
review = (step(f("a", 5, stage="draft"), f("b", 6, stage="review"),
               rule("r", "p", stage="review"), proof("p", aud="internal")), go(5, "a"))
add("4c", 0, "换用复核口径，内部受众拥有可用证明", review,
    (step(stage="review", aud="internal"), go(6, "b r p")), (step(), go(5, "a")))
add("4c", 1, "换用复核口径，公开受众缺少可用证明", review,
    (step(stage="review"), hold(6, "b r", "unsupported")), (step(), go(5, "a")))
switch = (step(f("public", 100, aud="public"), f("work", 99, aud="internal"),
               rec("n", "ban", stage="review", aud="internal")), go(100, "public"))
add("4d", 0, "受众和阶段同时切换后限制成立", switch,
    (step(stage="review", aud="internal"), hold(99, "work n", "banned")),
    (step(aud="internal"), go(99, "work")))
add("4d", 1, "只换阶段时不受另一读者限制", switch,
    (step(stage="review"), go(100, "public")),
    (step(aud="internal"), go(99, "work")))

# 5 局部争议、联动、恢复以及延迟请求。
xy = (step(f("a", 4), f("b", 9, "y"), ask="x y"), go(4, "a"), go(9, "b"))
conf = (step(f("c", 3), ask="x y"), hold(None, "a c", "conflict"), go(9, "b"))
add("5a", 0, "允许分开交付", xy, conf)
add("5a", 1, "约定整套提交", xy,
    (step(f("c", 3), ask="x y", joint=True), hold(None, "a c", "conflict"), hold(9, "b", "shared")))
add("5b", 0, "撤回旧事实，恢复交付", xy, conf,
    (step(drop="a", ask="x y", joint=True), go(3, "c"), go(9, "b")))
add("5b", 1, "撤回无关材料并不能解决争议", xy, conf,
    (step(drop="b", ask="x y", joint=True), hold(None, "a c", "conflict"), hold(None, "", "missing")))
discard = (step(rec("c", "rumor", rev=2), ask="x y"), go(4, "a"), go(9, "b"))
add("5c", 0, "被驳回的同名消息继续以二手材料出现", xy, conf, discard,
    (step(rec("c", "rumor", rev=3), ask="x y"), go(4, "a"), go(9, "b")))
add("5c", 1, "同名文件被真正的新一手记录覆盖", xy, conf, discard,
    (step(f("c", 3, rev=3), ask="x y"), hold(None, "a c@3", "conflict"), go(9, "b")))
hidden_branch = (step(f("b", 7, "y", 2)), go(4, "a"))
add("5d", 0, "两次未查询支线，先更新后发生冲突", xy, hidden_branch,
    (step(f("c", 8, "y")), go(4, "a")),
    (step(ask="y"), hold(None, "b@2 c", "conflict")))
add("5d", 1, "两次未查询支线，连续同源改版", xy, hidden_branch,
    (step(f("b", 8, "y", 3)), go(4, "a")),
    (step(ask="y"), go(8, "b@3")))

# 6 短档案、全局改规、重写、目录完整性及不可观测边界。
add("6a", 0, "单份档案无修改", base, (step(), go(67, "book")))
add("6a", 1, "单份档案全部改写", base, (step(f("book", 12, rev=2)), go(12, "book@2")))
all_new = (step(f("a", 6, rev=2), f("b", 7, "y", 2), ask="x y"), go(6, "a@2"), go(7, "b@2"))
add("6b", 0, "全部改写后新增全局规则，凭证仅支持一个事项", xy, all_new,
    (step(rule("g", "doc", target="*"), proof("doc"), ask="x y"),
     go(6, "a@2 g doc"), hold(7, "b@2 g", "unsupported")),
    (step(rule("g", target="*", rev=2), ask="x y"),
     hold(6, "a@2 g@2", "unsupported"), hold(7, "b@2 g@2", "unsupported")))
add("6b", 1, "全部改写后新增全局规则，凭证适用全部事项", xy, all_new,
    (step(rule("g", "doc", target="*"), proof("doc", "*"), ask="x y"),
     go(6, "a@2 g doc"), go(7, "b@2 g doc")),
    (step(rule("g", "doc", target="*", rev=2), ask="x y"),
     go(6, "a@2 g@2 doc"), go(7, "b@2 g@2 doc")))
add("6c", 0, "目录已标明不齐，后续恢复", xy,
    (step(rec("n", "ban"), ask="x y", covered=False),
     hold(4, "a n", "banned incomplete"), hold(9, "b", "incomplete")),
    (step(ask="x y"), hold(4, "a n", "banned"), go(9, "b")))
add("6c", 1, "目录始终齐全", xy,
    (step(rec("n", "ban"), ask="x y"), hold(4, "a n", "banned"), go(9, "b")),
    (step(ask="x y"), hold(4, "a n", "banned"), go(9, "b")))
# 两个世界对求值器同像。额外事实只在审查说明中出现。
for arm in (0, 1):
    add("6d", arm, "观测不可辨识的边界", base, (step(boundary=True), go(67, "book")))


def validate():
    assert len(cases) == len(gold) == 48
    assert Counter(c["family"] for c in cases) == Counter({i: 8 for i in range(1, 7)})
    assert Counter(c["pair"] for c in cases) == Counter({str(i)+j: 2 for i in range(1, 7) for j in "abcd"})
    assert cases[-2]["steps"] == cases[-1]["steps"]
    counts = Counter()
    for case in cases:
        assert len(case["steps"]) >= 2
        observed = {}
        for s, expected in zip(case["steps"], gold[case["id"]], strict=True):
            assert len(set(s["ask"])) == len(s["ask"]) and set(s["ask"]) == set(expected)
            assert len({x["id"] for x in s["put"]}) == len(s["put"])
            for key in s["drop"]:
                del observed[key]
            for r in s["put"]:
                assert r["id"] and "@" not in r["id"] and type(r["rev"]) is int
                observed[r["id"]] = r["rev"]
            for item in expected.values():
                assert item["action"] in ("GO", "HOLD")
                assert (item["action"] == "HOLD") == bool(item.get("issues"))
                assert len(item["evidence"]) == len(set(item["evidence"]))
                assert all(k in {f"{i}@{r}" for i, r in observed.items()} for k in item["evidence"])
                counts[item["action"]] += 1
                counts["requests"] += 1
                counts["boundary_requests"] += int(s.get("boundary", False))
                counts["incomplete_requests"] += int(not s.get("covered", True))
            counts["steps"] += 1
    print(dict(counts))


if __name__ == "__main__":
    validate()
    for name, data in (("cases", cases), ("gold", gold)):
        (BASE / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")

