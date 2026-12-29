"""离线核对指定提交。只做结构和内存中接口检查，无运行器、网络、模型或任务。"""
import ast
import hashlib
import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
TEXT = ROOT / ".本地只读核对"
COMMIT = "868e36bd3bdb378250f2f7457af5960193c9598c"
TREE = "5a269dc8f7090bc2697325a5a0707a95b54e1477"
AGENT = "agentcore/agents/MAGEAgent.py"
PARSER = "agentcore/agents/agent_utils.py"
NODES = "agentcore/memory/ExplorationTree.py"
ACTIONS = "agentcore/actions/MAGEActions.py"
# 只对这四份已审查文本的指定定义做内存中检查，新版不自动接受。
REVIEWED = {
    AGENT: "54bfbd55a2b60fd7b5016a723b28761dd5d50d53600d3faeb3854ffd13d3ef90",
    PARSER: "68f32a10279eb16f92ad3341b13d881b7c68e1249ac306049d9a730ec1972493",
    NODES: "950680ee977b2bec6d3d62eaf11bf0b56bd416925b1ef8449425efe5302c9b61",
    ACTIONS: "cdc790e68b0d8c1da5f04efecc77d6eb7c220312a418d88a7c9623aebd04031d",
}


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def included(name):
    if name in {"README.md", "setup.py", "requirements.txt", "benchmark/run.sh",
                "benchmark/webshop/WebShopEnv/LICENSE.md"}:
        return True
    return name.endswith(".py") and (
        name.startswith("agentcore/") or
        name.startswith("benchmark/") and name.count("/") < 3
    )


def check_tree(entries):
    # 逐层重建 Git 树对象，避免仅比较 API 中自报的提交标识。
    children = {}
    for item in entries:
        parent, _, name = item["path"].rpartition("/")
        children.setdefault(parent, []).append((name, item))

    def sort_key(pair):
        name, item = pair
        return (name + ("/" if item["type"] == "tree" else "")).encode()

    def tree_id(folder):
        data = bytearray()
        for name, item in sorted(children[folder], key=sort_key):
            if item["type"] == "tree":
                check(tree_id(item["path"]) == item["sha"], item["path"])
            data.extend(item["mode"].lstrip("0").encode() + b" " + name.encode() + b"\0")
            data.extend(bytes.fromhex(item["sha"]))
        return hashlib.sha1(b"tree " + str(len(data)).encode() + b"\0" + data).hexdigest()

    check(tree_id("") == TREE, "Git 根树不符")
    return len(children)


def inspect_sources():
    commit = json.loads((ROOT / "作者最新提交.json").read_bytes())
    tree = json.loads((ROOT / "作者发行树.json").read_bytes())
    check(commit["sha"] == tree["sha"] == COMMIT and commit["tree"] == TREE, "版本不符")
    check(not tree["truncated"] and len(tree["tree"]) == 134, "文件树不完整")
    tree_count = check_tree(tree["tree"])
    blobs = {v["path"]: v for v in tree["tree"] if v["type"] == "blob"}
    sources, hashes = {}, {}
    for name, item in sorted(blobs.items()):
        if not included(name):
            continue
        local = TEXT / (name + ".txt")
        check(local.resolve().is_relative_to(TEXT.resolve()) and not local.is_symlink(), name)
        data = local.read_bytes()
        oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        check(oid == item["sha"] and len(data) == item["size"], "Git 文件不符 " + name)
        hashes[name] = hashlib.sha256(data).hexdigest()
        if name.endswith(".py"):
            sources[name] = ast.parse(data, filename=name)
    check(len(hashes) == 50, "选取文件不全")
    for name, digest in REVIEWED.items():
        check(hashes[name] == digest, "审查过的源码已变化 " + name)
    local_imports = set()
    external = set()
    for name, module in sources.items():
        if not name.startswith("agentcore/"):
            continue
        for node in ast.walk(module):
            if isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                parts = name.split("/")[:-node.level] if node.level else []
                modules = [".".join(parts + [node.module or ""])]
            else:
                continue
            for module_name in modules:
                first = module_name.split(".")[0]
                if first == "agentcore":
                    path = module_name.replace(".", "/")
                    check(path + ".py" in sources or path + "/__init__.py" in sources, path)
                    local_imports.add(module_name)
                elif first not in sys.stdlib_module_names:
                    external.add(first)
    entry = sources["benchmark/evaluate.py"]
    configs = {}
    for node in ast.walk(entry):
        if not isinstance(node, ast.Call):
            continue
        flags = {kw.arg: ast.literal_eval(kw.value) for kw in node.keywords
                 if kw.arg in {"max_verify_retries", "max_check_retries", "max_backtrace"}}
        if flags:
            configs[str(node.lineno)] = {"class": ast.unparse(node.func), **flags}
    check(len(configs) == 4, "官方入口配置数目不符")
    summary = {
        "commit": COMMIT, "tree": TREE, "tree_entries": len(tree["tree"]),
        "file_count": len(blobs), "verified_texts": len(hashes), "verified_trees_including_root": tree_count,
        "parsed_python": len(sources), "core_import_targets": sorted(local_imports),
        "external_core_imports": sorted(external),
        "license_file_paths": sorted(n for n in blobs if re.search(r'(license|copying)', n, re.I)),
        "evaluate_py_calls_by_line": configs, "sha256": hashes,
    }
    return sources, summary


def reviewed_definitions(sources):
    # 不加载外部包初始化、配置、运行循环、数据集与任务适配器。
    serial = itertools.count(1)
    env = dict(
        __name__=__name__, dataclass=dataclass, field=field, Any=Any, Callable=Callable,
        Dict=Dict, List=List, Optional=Optional, AgentAct=SimpleNamespace,
        TaskPackage=SimpleNamespace, uuid=SimpleNamespace(uuid4=lambda: next(serial)),
        BacktraceAction=SimpleNamespace(action_name="Backtrace"), re=re, json=json,
    )
    selected = [n for n in sources[PARSER].body if isinstance(n, ast.FunctionDef)
                and n.name in {"_truncate_tokens", "parse_action"}]
    selected += [n for n in sources[NODES].body if isinstance(n, ast.ClassDef)
                 and n.name in {"TreeNode", "SummaryNode", "ExplorationTree"}]
    selected += [n for n in sources[ACTIONS].body if isinstance(n, ast.Assign)
                 and n.targets[0].id in {"STORE_SUMMARY_KEY", "BACKTRACE_STEP_KEY", "BACKTRACE_REASON_KEY"}]
    base = next(n for n in sources[AGENT].body if isinstance(n, ast.ClassDef) and n.name == "MAGEAgent")
    methods = {
        "_get_env_snapshot", "_env_compare", "_extract_curr_env", "_check_store", "_verify_task",
        "_compute_exploration_hint", "_extract_summary_key", "_do_store", "_do_backtrace",
        "_restore_context", "_on_backtrace_env_restore",
    }
    selected += [n for n in base.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    check(len(selected) == 8 + len(methods), "定义列表不符")
    subset = ast.Module(body=selected, type_ignores=[])
    check(not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(subset)), "意外导入")
    exec(compile(subset, "已审阅的内存状态操作", "exec", dont_inherit=True), env)
    probe_type = type("MemoryProbe", (), {key: env[key] for key in methods})
    return env["parse_action"], env["ExplorationTree"], probe_type


def branch_checks(sources):
    parse, tree_cls, probe_type = reviewed_definitions(sources)
    task = SimpleNamespace(completion="active")

    def action(text):
        name, params, ok = parse(text)
        check(ok, "动作无法解析")
        return SimpleNamespace(name=name, params=params)

    def probe():
        x = probe_type()
        x.exploration_tree = tree_cls()
        x._task_start_node_id, x._task_start_summary_id = 0, "root"
        x._stored_context, x._stored_node_ids, x._backtrace_context = [], [], []
        x._raw_context, x._raw_node_ids = [], []
        x._store_dirty, x.max_check_retries, x._check_retry_count = False, 0, 0
        return x

    def add(x, ident, obs):
        a = SimpleNamespace(name="Read", params={"label": obs})
        canonical = x.exploration_tree.add_node(a, obs, ident)
        x._raw_node_ids.append(canonical)
        x._raw_context.append((a, obs))

    store = action('Store[{"response":"first"}]')
    back = action('Backtrace[{"step_idx":0,"reason":"revise"}]')
    check((store.name, store.params) == ("Store", {"response": "first"}), "Store 格式")
    check((back.name, back.params) == ("Backtrace", {"step_idx": 0, "reason": "revise"}), "Backtrace 格式")
    check(not parse('Store[{"response":"x"}]Backtrace[{"step_idx":0}]')[2], "同一行须拒绝双动作")
    x = probe()
    check(x._check_store(task, "unchecked") == (True, "") and
          x._verify_task(task) == (True, ""), "默认核验行为")
    add(x, 1, "a")
    check(x._do_store(task, store)[0], "首次压缩")
    first = x.exploration_tree.current_summary_id
    check(x.exploration_tree.current_summary_node.covers_node_ids == [1], "覆盖关系")
    check(not x._do_backtrace(task, action('Backtrace[{"step_idx":999,"reason":"bad"}]'))[0],
          "非法边界未拒绝")
    check(x.exploration_tree.current_summary_id == first, "非法边界不应移动指针")
    check(x._do_backtrace(task, back)[0] and x._stored_context == [] and
          "first" in x._exploration_hint and x._backtrace_context[-1][-1] == "revise",
          "回退时可见路径与旧分支提示")
    add(x, 2, "b")
    check(x._do_store(task, action('Store[{"response":"second"}]'))[0], "新分支")
    check(len(x.exploration_tree.get_summary_children("root")) == 2 and
          first not in x._stored_node_ids, "新旧分支隔离")

    # 相同动作名和观察，不同参数。额外比较快照时应能区分版本。
    t = tree_cls()
    old, new = [SimpleNamespace(name="Read", params={"id": k}) for k in (1, 2)]
    t.add_node(old, "same", 1, "v1")
    t.set_current(0)
    alias = t.add_node(new, "same", 2, "v1")
    check(alias == 1 and t.nodes[1] is t.nodes[2], "底层参数碰撞行为")
    t.set_current(0)
    distinct = t.add_node(new, "same", 3, "v2", lambda a, b: a == b)
    check(distinct == 3, "快照区分")
    s = t.add_summary("same", [1], "equal")
    t.set_current_summary("root")
    check(t.add_summary("same", [3], "equal") == s and
          t.current_summary_node.covers_node_ids == [1, 3], "上层不同覆盖合并")
    # 只有本地布尔桩，无模型。核对一次失败后下一次写入是否再次检查。
    x = probe()
    x.max_check_retries = 1
    checks = []
    def reject(_task, message):
        checks.append(message)
        return False, "rejected"

    x._check_store = reject
    add(x, 1, "a")
    x._do_store(task, store)
    check(x.exploration_tree.current_node_id == 0 and x._stored_node_ids == [],
          "拒绝后没有退回边界")
    add(x, 2, "b")
    x._do_store(task, action('Store[{"response":"second"}]'))
    check(checks == ["first"] and len(x._stored_node_ids) == 1, "连续写入检查次数")
    return {
        "action_parsing": "Store / Backtrace 入参正确，同一行双动作被拒绝",
        "default_checks": "基类摘要核验和任务核验均直接返回通过",
        "revision": "非法边界未移动指针，合法回退保留诊断和旧分支提示，新旧摘要分开",
        "parameter_collision": "同名动作的参数不同、观察相同时可合并。比较不同快照可避免该次合并",
        "summary_collision": "同键子摘要按键合并，来自不同分支的覆盖列表合并为 [1,3]",
        "check_retry_limit_one": "模拟第一次核验失败后自动回退，下一次写入跳过检查并保留",
    }


if __name__ == "__main__":
    parsed, report = inspect_sources()
    report["reviewed_memory_checks"] = branch_checks(parsed)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
