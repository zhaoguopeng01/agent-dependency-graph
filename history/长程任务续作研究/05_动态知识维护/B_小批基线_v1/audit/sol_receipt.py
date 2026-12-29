"""Read-only client receipt verification. Imports neither experiment runner nor client."""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
PROJECT = HERE.parents[2]
API = PROJECT / "02_模型接口"
MODEL = "gpt-6.2-sol"
EFFORT = "medium"
EXE = "f3b518c061782d785e42b413eaa3da9ad9410c8df3e0821d30b7522dede22ad5"
CLI = "codex-cli 0.180.0-alpha.2"


def check(flag, name):
    if not flag:
        raise ValueError(f"核查不通过 · {name}")


def fmt(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def hash_file(f):
    h = sha256()
    with f.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _pairs(pairs):
    obj = {}
    for key, value in pairs:
        check(key not in obj, f"重复键 {key[:100]}")
        obj[key] = value
    return obj


def read(path):
    check(path.is_file() and not path.is_symlink(), path)
    return json.loads(path.read_bytes(), object_pairs_hook=_pairs)


def as_utc(s):
    t = datetime.fromisoformat(s)
    check(t.tzinfo is not None and t.utcoffset().total_seconds() == 0, "时间须为 UTC")
    return t.astimezone(timezone.utc)


def natural(n):
    return type(n) is int and n >= 0


def ticks(seconds):
    check(type(seconds) in (int, float) and seconds >= 0, "非负秒数")
    value = Decimal(str(seconds)) * 10000
    check(value == value.to_integral_value(), "万分之一秒精度")
    return int(value)


def verify_client():
    pins = {
        API/"gpt_api.py": "1ccfb6bd718f40e06847236872b27a502ece4e667aa1e094dd776765512784fa",
        API/"isolated_client.py": "a4fdc1b79b544637a6299542c4e86cf0e61fc8cdc3f05838d1866bb1c35b47fb",
        PROJECT/"04_第三阶段/开发实验_v3/bridge.py": "55dc8792e419f604679758d851aefd8aa117cc116d29edd6d9179c5fd1d94aa8",
        API/".runtime/codex": EXE,
    }
    for name, expected in pins.items():
        check(hash_file(name) == expected, f"客户端变动 {name.name}")
    rt = read(API/".audit/runtime.json")
    tested = read(API/".audit/transport.json")
    check(rt["sha256"] == tested["cli_sha256"] == EXE and rt["version"] == CLI, "CLI 身份")
    check(tested["passed"] is True and tested["client_sha256"] == pins[API/"isolated_client.py"]
          and tested["test_sha256"] == hash_file(API/"transport_audit.py"), "本地协议核对")
    return {str(k.relative_to(PROJECT)): v for k, v in pins.items()}


def inspect_step(folder, expected_prompt=None, expected_schema=None):
    """Check transmission, charge, provenance. Deliberately does not parse the model's text."""
    q = read(folder/"request.json")
    bill = read(folder/"usage.json")
    msg = q["messages"]
    check(type(msg) is list and len(msg) == 1 and set(msg[0]) == {"role", "content"}
          and msg[0]["role"] == "user", f"{folder} 附加角色")
    text = msg[0]["content"]
    check(type(text) is str and text.strip() and len(text) == bill["gross_characters"], "请求长度")
    if expected_prompt is not None:
        check(text == expected_prompt, f"{folder} 原始请求与独立重建不同")
    schema = q["response_format"]["json_schema"]["schema"]
    check(type(schema) is dict, "应答格式限定")
    if expected_schema is not None:
        check(schema == expected_schema, f"{folder} 输出结构")
    expected = dict(model=MODEL, messages=msg, reasoning_effort=EFFORT,
                    response_format=dict(type="json_schema", json_schema=dict(
                        name="deliverable", strict=True, schema=schema)))
    check(q == expected and q["response_format"]["json_schema"]["strict"] is True,
          f"{folder} 非限定单轮请求")
    q_hash = sha256(fmt(q).encode()).hexdigest()
    check(bill["request_sha256"] == q_hash, "账单指向错误请求")
    tries = sorted(folder.glob("try*"))
    check([p.name for p in tries] in (["try1"], ["try1", "try2"]), f"{folder} 尝试次序")
    start = stop = None
    wall = 0
    for i, attempt in enumerate(tries):
        check(attempt.is_dir() and not attempt.is_symlink(), "请求路径")
        result_file = "answer.json" if i == len(tries)-1 else "transport.json"
        check({p.name for p in attempt.iterdir()} == {"start.json", result_file}, attempt)
        incoming, returned = read(attempt/"start.json"), read(attempt/result_file)
        check(incoming["identity"] == {"name": MODEL, "effort": EFFORT, "client": EXE}
              and incoming["sha256"] == q_hash, "请求身份或摘要")
        start_i, stop_i = as_utc(incoming["utc"]), as_utc(returned["utc"])
        check(start_i <= stop_i and (stop is None or stop <= start_i), "请求时钟顺序")
        start, stop = start or start_i, stop_i
        wall += ticks(returned["wall"])
    raw = returned["raw"]
    check(raw["object"] == "chat.completion" and raw["model"] == MODEL and
          re.fullmatch(r"local-[0-9a-f]{16}", raw["id"]), "应答类型或模型")
    audit = raw["audit"]
    check(audit["authentication"] == "chatgpt" and audit["client"] == CLI
          and audit["binary_sha256"] == EXE and audit["effort"] == EFFORT, "订阅与程序身份")
    check(audit["per_call_ephemeral"] is audit["isolated_dynamic_tools"] is
          audit["local_transport_verified"] is True and
          audit["backend_internal_instructions_verified"] is False and
          audit["base_instructions"] == audit["developer_instructions"] == "" and
          audit["inherited_sources"] == audit["tools_requested"] == 0, "隔离与指令")
    items = audit["agent_items"]
    check(items.count("userMessage") == 1 and items.count("agentMessage") >= 1 and
          set(items) <= {"userMessage", "agentMessage", "reasoning"}, "出现额外动作")
    check(len(raw["choices"]) == 1, "返回份数")
    choice = raw["choices"][0]
    check(choice["message"]["role"] == "assistant" and choice["index"] == 0
          and choice["finish_reason"] == "stop" and type(choice["message"]["content"]) is str,
          "返回角色或截断")
    usage = raw["usage"]
    ti, to = usage["prompt_tokens"], usage["completion_tokens"]
    tc, tr = usage["prompt_tokens_details"]["cached_tokens"], usage["completion_tokens_details"]["reasoning_tokens"]
    check(all(natural(n) for n in (ti, to, tc, tr, usage["total_tokens"])) and
          0 <= tc <= ti and 0 <= tr <= to and ti + to == usage["total_tokens"], "原始用量")
    expected_bill = dict(input=ti, output=to, cached=tc, reason=tr, wall=wall/10000,
                         request_sha256=q_hash, gross_characters=len(text),
                         stop="stop", retries=len(tries)-1)
    check(bill == expected_bill and ticks(bill["wall"]) == wall, f"{folder} 用量账单")
    return dict(start=start, stop=stop, answer=choice["message"]["content"], prompt=text,
                prompt_hash=q_hash, schema=schema, id=raw["id"], input=ti, output=to,
                cached=tc, reason=tr, total=ti + to, wall_ticks=wall, retries=len(tries)-1)


def qualification():
    root = BASE/"qualification"
    schema = {"type":"object","properties":{"value":{"type":"integer"}},
              "required":["value"],"additionalProperties":False}
    call = inspect_step(root, "只输出 73 减 26 的十进制整数结果，填入 value 字段。", schema)
    confirmed = read(root/"confirmed.json")
    check(json.loads(call["answer"]) == confirmed["result"] == {"value": 47}, "技术资格计算")
    check(confirmed["identity"] == {"name": MODEL, "effort": EFFORT, "client": EXE}, "技术资格身份")
    check(confirmed["cost"] == read(root/"usage.json"), "技术资格账单")
    check(confirmed["config"] == dict(model=MODEL, effort=EFFORT, provider="openai", isolated=True,
                                      ephemeral=True, instruction_source_count=0), "技术资格配置")
    return call
