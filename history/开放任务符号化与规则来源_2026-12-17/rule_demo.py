"""受控中文和有限逻辑演示。仅用 Python 3.9+ 标准库，无网络和模型调用。

一个对象限定为同一次试验、同一配置和同一评测协议。三种命题依次为
A 准确率达标，B 延迟达标，Q 具备准入资格。观察与规范使用不同的输入通道。
"""
from decimal import Decimal
from itertools import product
import re

# 假想任务明确给出的两个单项标准。它们本身没有说明能否准入。
MIN_ACC, MAX_P95 = Decimal("92"), Decimal("100")
NEC = "只有准确率和延迟均达标，才具备准入资格。"
SUF = "只要准确率和延迟均达标，就具备准入资格。"
# 方向由编写者按受控句式预先定义。没有匹配的原文不生成规则。
CLAUSES = {
    NEC: lambda a, b, q: (not q) or (a and b),
    SUF: lambda a, b, q: (not (a and b)) or q,
}
FIELDS = {
    "准确率": ("%", lambda value: value >= MIN_ACC),
    "P95延迟": ("ms", lambda value: value <= MAX_P95),
}
FORMAT = re.compile(
    r"实验(?P<run>[A-Z0-9]+)，配置(?P<cfg>[A-Z0-9]+)，协议(?P<protocol>[A-Z0-9]+)，"
    r"(?P<metric>准确率|P95延迟)为(?P<value>[0-9]+(?:[.][0-9]+)?)(?P<unit>%|ms)。"
)
KEY = ("R1", "M1", "P1")
ACC = "实验R1，配置M1，协议P1，准确率为93%。"
LAT = "实验R1，配置M1，协议P1，P95延迟为95ms。"
SLOW = LAT.replace("95ms", "110ms")
OTHER = LAT.replace("M1", "M2")
OPEN = "这轮表现不错，建议推进。"


def read_measurement(text):
    """仅处理白名单句式，保留数值出处。自由文本须进入单独的候选提取与核对流程。"""
    match = FORMAT.fullmatch(text)
    if not match:
        return None
    metric, value, unit = match.group("metric", "value", "unit")
    expected_unit, test = FIELDS[metric]
    if unit != expected_unit or (unit == "%" and Decimal(value) > 100):
        return None
    return dict(key=match.group("run", "cfg", "protocol"), metric=metric,
                value=Decimal(value), unit=unit, span=match.span("value"),
                source=text, passed=test(Decimal(value)))


def infer(observations, policy, key=KEY):
    """对当前版本求所有相容赋值。返回状态、相容模型和不能用于本次判断的原文。"""
    by_metric = {k: {} for k in FIELDS}
    unused = []
    for text in observations:
        entry = read_measurement(text)
        if entry is None or entry["key"] != key:
            unused.append(text)
        else:
            by_metric[entry["metric"]][entry["value"]] = entry["passed"]
    if any(len(values) > 1 for values in by_metric.values()):
        return "记录冲突", [], unused
    unsupported = [text for text in policy if text not in CLAUSES]
    if unsupported:
        return "规则待核", [], unused + unsupported
    # 两个已知指标的定义顺序固定。未观测到的指标既可能达标也可能不达标。
    flags = [list(values.values()) or [False, True] for values in by_metric.values()]
    models = [m for m in product(*flags, [False, True])
              if all(CLAUSES[text](*m) for text in policy)]
    verdict = {frozenset([True]): "可推出具备资格",
               frozenset([False]): "可推出不具备资格",
               frozenset([False, True]): "证据不足",
               frozenset(): "规则冲突"}
    return verdict[frozenset(m[2] for m in models)], models, unused


def consistent_rules(history):
    """枚举 A、B 上所有 16 个确定性布尔函数。索引顺序为 00、01、10、11。"""
    return [h for h in product((0, 1), repeat=4)
            if all(h[2*a+b] == q for a, b, q in history)]


def disagreement(history):
    rules = consistent_rules(history)
    return [(a, b) for a, b in product((0, 1), repeat=2)
            if len({h[2*a+b] for h in rules}) > 1]


def main():
    print("一、同一次试验中，原文许可的推导方向决定了能得出什么")
    cases = [
        ("均达标，必要条件", [ACC, LAT], [NEC]),
        ("均达标，充分条件", [ACC, LAT], [SUF]),
        ("延迟超限，必要条件", [ACC, SLOW], [NEC]),
        ("延迟超限，充分条件", [ACC, SLOW], [SUF]),
        ("两个配置，不能拼接", [ACC, OTHER], [NEC, SUF]),
        ("存在相互冲突的测量值", [ACC, SLOW, LAT], [NEC, SUF]),
        ("开放描述，暂不转成规范", [ACC, LAT], [OPEN]),
    ]
    for title, data, policy in cases:
        status, models, unused = infer(data, policy)
        print(f"· {title} → {status}")
        if status == "证据不足":
            print("  相容赋值 (A, B, Q)", [tuple(map(int, m)) for m in models])
        if unused:
            print("  本次不采用", unused)
    print()
    print("二、历史样本能否唯一决定规则")
    histories = [[(0,0,0), (1,1,1)], [(0,0,0), (1,1,1), (1,0,0)],
                 [(0,0,0), (1,1,1), (1,0,0), (0,1,0)]]
    labels = {(0,0,0,1): "A且B", (0,0,1,1): "A", (0,1,0,1): "B", (0,1,1,1): "A或B"}
    for history in histories:
        rules = consistent_rules(history)
        print("· 已知样本 (A,B,Q)", history)
        print("  相容规则", [labels[r] for r in rules], "仍有分歧的输入", disagreement(history))
    print("条件仅限两个确定的布尔输入，样本标签须独立可靠。其他变量或规则变更均可能打破这一结论。")


if __name__ == "__main__":
    main()
