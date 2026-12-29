"""对 ACL 2026 BREX 表 2 中的 P5−P1 作有限域检验。仅用已公布的舍入值。

网址 https://aclanthology.org/2026.acl-long.1625.pdf#page=7
每项为同一模型两种提示策略的 NER F1 之差，单位为千分之一。
下面是本次从论文逐行计算的差值，不含原始预测，也没有运行论文模型。
"""
from fractions import Fraction

DELTA = {
    "Gemini-2.5-flash": -13,
    "Gemini-2.5-pro": -17,
    "GPT-5-mini": 12,
    "GPT-5": -3,
    "Kimi-k2-Instruct": 7,
    "Kimi-k2-Thinking": 10,
    "DeepSeek-3.1": 13,
    "DeepSeek-3.2-exp": 3,
    "DeepSeek-R1": -10,
    "Qwen3-30B-Instruct": -5,
    "Qwen3-30B-Thinking": 63,
    "Qwen3-235B-Instruct": -6,
    "Qwen3-235B-Thinking": -4,
}


def analyze(deltas):
    n = len(deltas)
    if n == 0:
        raise ValueError("未提供观测记录")
    positive = [k for k, v in deltas.items() if v > 0]
    negative = [k for k, v in deltas.items() if v < 0]
    mean = Fraction(sum(deltas.values()), n * 1000)
    return dict(n=n, positive=positive, negative=negative,
                tie=n-len(positive)-len(negative), mean=mean, mean_higher=mean > 0,
                majority=2*len(positive) > n, universal=len(positive) == n)


if __name__ == "__main__":
    a = analyze(DELTA)
    assert (a["n"], len(a["positive"]), len(a["negative"]), a["tie"]) == (13,6,7,0)
    assert a["mean"] == Fraction(1,260)
    assert a["mean_higher"] and not a["majority"] and not a["universal"]
    print("BREX 表 2 · 规则要素抽取 · P5 与 P1 比较")
    print(f'均值更高？{a["mean_higher"]}，平均差值 {float(a["mean"]):+.6f}')
    print(f'多数模型更高？{a["majority"]}，更高 {len(a["positive"])}、更低 {len(a["negative"])}、相等 {a["tie"]}')
    print(f'每个模型都更高？{a["universal"]}，反例包括 {a["negative"][0]}')
    print("对一个未测模型是否更高？本表不足以判断。")
    flipped = [m for m in DELTA if not analyze({k:v for k,v in DELTA.items() if k != m})["mean_higher"]]
    print("逐一移除一个模型后，导致均值优势消失的模型", flipped)
    assert flipped == ["Qwen3-30B-Thinking"]
