"""只验分支与工作量算术。默认离线，不取文件。--source 仅接收已审固定版本的单个源码文本。"""
import ast
import hashlib
import json
import re
import sys


FSM = "a765c41cafc44533846e8bea01d3b8af32b10782eb0964320f2c3e4a4b83b057"
LME = "b26f5d3012566422c8c97e7e307ecc6464a0cc7d50d01f59fb632414217d37be"


def workload(n, old, groups):
    """等大实体组，新增 n 条，已有 old 条。每次核对只算一个逻辑请求。"""
    if n % groups or old % groups:
        raise ValueError("本算例需要等大实体组")
    a, b = n // groups, old // groups
    pairs = groups * (a * b + a * (a - 1) // 2)
    calls = {f"{p}%": n + 10 + (pairs * p + 99) // 100 for p in (1, 10, 50, 100)}
    return {"新增": n, "已有": old, "组数": groups, "可比较对": pairs, "维护调用": calls}


def arithmetic():
    return [workload(n, old, 10) for n in (40, 100, 300) for old in (0, n * 3)] + [
        workload(300, 900, 1)
    ]


class FixedOrder(list):
    def __neg__(self):
        return [-s for s in self]


class FixedRanking:
    """只给定顺序，无模型、嵌入、矩阵或相似度计算。"""
    @staticmethod
    def dot(_records, _query):
        return FixedOrder([4, 3, 2, 1])

    @staticmethod
    def argsort(values):
        return sorted(range(len(values)), key=values.__getitem__)


def checked_source(data):
    sha = hashlib.sha256(data).hexdigest()
    if sha not in (FSM, LME):
        raise ValueError("输入不是已审查修订的原始文件。未运行任何外来代码。")
    tree = ast.parse(data)
    names = {"is_expired", "cfg_a", "cfg_d", "cfg_ev2"} if sha == FSM else {"tnr_penalty"}
    funcs = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in names]
    if len(funcs) != len(names):
        raise ValueError("纯函数数量与审查范围不一致")
    scope = {"__builtins__": {"int": int, "str": str, "len": len, "range": range,
                               "max": max, "sorted": sorted, "Exception": Exception},
             "re": re, "TOP_K": 5, "np": FixedRanking, "TNR_ALPHA": 0.3}
    # 仅编译固定指纹下已逐句核对的纯函数，源文件顶层、导入及主程序均不进入。
    exec(compile(ast.Module(body=funcs, type_ignores=[]), "<reviewed_functions>", "exec"), scope)
    if sha == LME:
        penalty = [scope["tnr_penalty"](d, 14) for d in (7, 14, 28)]
        if penalty != [1.0, 1.0, 1.0 / 1.3]:
            raise ValueError("软衰减分支不符")
        return {"模块": "LongMemEval", "半衰期14天，7/14/28天的乘数": penalty}

    rows = [{"mem_id": state, "expires_at": "day_2" if state in "ER" else None}
            for state in "ASER"]
    base = (rows, None, None)
    active = (*base, {"S", "R"}, 3)
    def ids(items):
        return [m["mem_id"] for m in items]
    got = {"A无管理": ids(scope["cfg_a"](*base)),
           "D": ids(scope["cfg_d"](*active)),
           "E_v2当前": ids(scope["cfg_ev2"](*active, "CURRENT_STATE")),
           "E_v2历史": ids(scope["cfg_ev2"](*active, "HISTORICAL"))}
    if got != {"A无管理": list("ASER"), "D": ["A"], "E_v2当前": ["A"], "E_v2历史": ["A", "S"]}:
        raise ValueError("与固定版本的筛选分支不符")
    if scope["is_expired"](rows[2], 2) or not scope["is_expired"](rows[2], 3):
        raise ValueError("明确截止日的边界不符")
    calls = sum(isinstance(x, ast.Call) and isinstance(x.func, ast.Name)
                and x.func.id == "get_halflife" for x in ast.walk(tree))
    if calls:
        raise ValueError("发现半衰期函数调用，与已审查的版本不一致")
    return {"模块": "ValidMem v2", "固定顺序的四状态分支": got, "论文历史可见": list("ASR"),
            "历史缺失状态": ["R"], "get_halflife直接调用数": calls}


if __name__ == "__main__":
    if sys.argv[1:] == ["--source"]:
        out = checked_source(sys.stdin.buffer.read(100000))
    elif not sys.argv[1:]:
        out = arithmetic()
    else:
        raise SystemExit("无参数复算工作量。--source 从标准输入读取一个固定指纹源码。")
    print(json.dumps(out, ensure_ascii=False))
