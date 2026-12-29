"""只枚举证明中的有限对象。不加载历史材料，不调用模型或运行器。Python 3.9+。"""
from fractions import Fraction
from itertools import combinations, product

if not __debug__:
    raise RuntimeError("核验时不可关闭断言")


def choices(xs):
    xs = tuple(xs)
    for k in range(len(xs) + 1):
        yield from combinations(xs, k)


def partitions(items):
    """首次出现的元素只可加入唯一的已有类或单独成类，逐个生成全部无标号划分。"""
    if not items:
        yield ()
        return
    first, rest = items[0], items[1:]
    for p in partitions(rest):
        yield ((first,),) + p
        for j, cell in enumerate(p):
            yield p[:j] + ((first,) + cell,) + p[j+1:]


def supports(a, b, c, d):
    return (a or b) and (c or d), (a or c) and (b or d)


def grouping_and_refinement():
    histories = tuple(product((0, 1), repeat=4))
    for h in histories:
        f, g = supports(*h)
        if sum(h) >= 3:
            assert f == g == 1
        if h == (0, 0, 1, 1):
            assert (f, g) == (0, 1)
    # 三种可能历史，两种具体处置。直接枚举每类选一个处置或付费回查。
    count = 0
    ps = tuple(partitions((0, 1, 2)))
    for allowed in product(({0}, {1}, {0, 1}), repeat=3):
        risk = {}
        for p in ps:
            risk[p] = sum(len(c) for c in p if not set.intersection(*(allowed[i] for i in c)))
            brute = min(
                sum(len(c) for action, c in zip(plan, p) if action == 2)
                for plan in product(range(3), repeat=len(p))
                if all(action == 2 or all(action in allowed[i] for i in c)
                       for action, c in zip(plan, p)))
            assert brute == risk[p]
        for old, new in product(ps, repeat=2):
            if all(any(set(c) <= set(d) for d in old) for c in new):
                assert risk[new] <= risk[old]
                count += 1
    print("组合真值表", len(histories), "行，观察细分核验", count, "组")


def coding():
    # n=3 的 8 种历史，枚举任意编码诱导的所有划分，含非线性压缩。
    histories = tuple(product((0, 1), repeat=3))
    parts = list(partitions(histories))
    assert len(parts) == 4140
    for weights in ((3, 2, 1), (1, 1, 1), (5, 0, 0)):
        best = [0] * 4
        for p in parts:
            hits = sum(len(c) * sum(w for j, w in enumerate(weights)
                                    if len({x[j] for x in c}) == 1) for c in p)
            for b in range(4):
                if len(p) <= 2**b:
                    best[b] = max(best[b], hits)
        miss = [1 - Fraction(x, 8 * sum(weights)) for x in best]
        assert miss == [Fraction(sum(weights[b:]), sum(weights)) for b in range(4)]
        print("全部", len(parts), "种划分，权重", weights, "最低回查率", *map(str, miss))


def watchers():
    # 完整旧包要求原证、权限、无禁令。加入一个只会造成额外复核的无关变化。
    states = tuple(product((0, 1), repeat=4))
    invalid = [x for x in states if any(x[:3])]
    # 最后一个订阅表示整个目录的版本发生变化。
    delta = lambda x: {i for i, bit in enumerate(x) if bit} | ({4} if any(x) else set())
    safe = []
    for w in choices(range(5)):
        reuse = [x for x in states if not any(i in w and x[i] for i in range(4))
                 and not (4 in w and any(x))]
        no_mistake = all(x not in invalid for x in reuse)
        covers = all(set(w) & delta(x) for x in invalid)
        assert no_mistake == covers
        if no_mistake:
            safe.append(w)
    assert (0,) not in safe and (0, 1, 2) in safe and (4,) in safe
    print("监测方案 32 种 × 16 种变化，安全方案", len(safe), "种")


def lazy_dag():
    # 数值可能不变而指针改变。两轮更新之间可以不请求任何下游项。
    inputs = tuple(product((0, 1), repeat=4))  # 原证有效，备证有效，禁令，允许公开
    deps = ((0, 1), (4, 2), (4, 5, 3))
    def evaluate(i, values):
        if i == 4:
            return 48 if any(values) else None, "A" if values[0] else "B" if values[1] else None
        if i == 5:
            return values[0][0] is not None and not values[1]
        return values[0] if values[1] and values[2] else None
    def reference(x):
        a, b, ban, public = x
        proof = (48, "A") if a else (48, "B") if b else (None, None)
        allowed = bool((a or b) and not ban)
        return (proof, allowed, proof if allowed and public else None)
    initial = (1, 1, 0, 1)
    actions = tuple(product(inputs, choices((4, 5, 6))))
    n = 0
    for seq in product(actions, repeat=2):
        cache = list(initial + reference(initial))
        dirty = set()
        def read(i):
            if i in dirty:
                cache[i] = evaluate(i, tuple(read(parent) for parent in deps[i-4]))
                dirty.remove(i)
            return cache[i]
        for x, req in seq:
            changed = {i for i in range(4) if cache[i] != x[i]}
            cache[:4] = x
            for i, parents in enumerate(deps, start=4):
                if changed.intersection(parents):
                    changed.add(i)
                    dirty.add(i)
            for i in req:
                assert read(i) == reference(x)[i-4]
        for i in (4, 5, 6):
            assert read(i) == reference(x)[i-4]
        n += 1
    print("两轮变化与查询组合", n, "条，所需输出与独立重算一致")


def cache_selection():
    # 四份完整证据、三个等权情形，覆盖收益取 0 或 1。遍历并列贪心。
    candidates = range(4)
    count = 0
    for matrix in product(range(8), repeat=4):
        def score(s):
            return bin(s).count("1")
        optimum = max(score(matrix[i] | matrix[j]) for i, j in combinations(candidates, 2))
        first = max(map(score, matrix))
        for i in candidates:
            if score(matrix[i]) == first:
                second = max(score(matrix[i] | matrix[j]) for j in candidates if i != j)
                assert 4 * second >= 3 * optimum
        count += 1
    print("完整包覆盖矩阵", count, "个，K=2 逐一满足 3/4 界")


if __name__ == "__main__":
    grouping_and_refinement()
    coding()
    watchers()
    lazy_dag()
    cache_selection()
