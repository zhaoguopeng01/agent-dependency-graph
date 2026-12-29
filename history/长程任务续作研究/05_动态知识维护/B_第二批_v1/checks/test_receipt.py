"""离线回归。所有模拟记录都在自动清理的临时目录，不读写真实 runs。"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import receipt_check as audit

sol = audit.sol


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sol.fmt(data) + "\n", encoding="utf8")


def fake_step(folder, number, begin, prompt, action, tokens, seconds, retry):
    request = dict(model=sol.MODEL, messages=[dict(role="user", content=prompt)],
                   reasoning_effort="medium", response_format=dict(type="json_schema",
                   json_schema=dict(name="deliverable", strict=True, schema=audit.SCHEMA)))
    put(folder / "request.json", request)
    request_hash = sha256(sol.fmt(request).encode()).hexdigest()
    start = dict(sha256=request_hash, identity=dict(name=sol.MODEL, effort="medium", client=sol.EXE))
    put(folder / "try1/start.json", dict(start, utc=begin.isoformat()))
    if retry:
        put(folder / "try1/transport.json", dict(utc=(begin + timedelta(seconds=1)).isoformat(),
                                                error="TimeoutError", message="sim", wall=1.0))
        begin += timedelta(seconds=7)
        put(folder / "try2/start.json", dict(start, utc=begin.isoformat()))
    end = begin + timedelta(seconds=seconds)
    record = dict(authentication="chatgpt", client=sol.CLI, binary_sha256=sol.EXE, effort="medium",
                  per_call_ephemeral=True, isolated_dynamic_tools=True, local_transport_verified=True,
                  backend_internal_instructions_verified=False, base_instructions="",
                  developer_instructions="", inherited_sources=0, tools_requested=0,
                  agent_items=["userMessage", "reasoning", "agentMessage"], elapsed_seconds=1.0)
    usage = dict(prompt_tokens=tokens - 10, completion_tokens=10, total_tokens=tokens,
                 prompt_tokens_details=dict(cached_tokens=2),
                 completion_tokens_details=dict(reasoning_tokens=3))
    choice = dict(index=0, finish_reason="stop", message=dict(role="assistant", content=sol.fmt(action)))
    raw = dict(id=f"local-{number:016x}", model=sol.MODEL, object="chat.completion", audit=record,
               created=int(end.timestamp()), choices=[choice], usage=usage)
    put(folder / ("try2" if retry else "try1") / "answer.json",
        dict(raw=raw, wall=seconds, utc=end.isoformat()))
    put(folder / "action.json", action)
    put(folder / "visibility.json", dict(characters=len(prompt), folded=0))
    put(folder / "usage.json", dict(input=tokens - 10, output=10, cached=2, reason=3,
        retries=int(retry), stop="stop", wall=seconds + int(retry), gross_characters=len(prompt),
        request_sha256=request_hash))
    return end


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = sol.verify_client()
        cls.windows = {(p, t): audit.window(p, t) for p in audit.PROJECTS for t in (1, 2)}

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "checks").mkdir()
        self.project = self.root / "runs/P1"
        for mock in (patch.object(sol, "verify_client", return_value=self.pins),
                     patch.object(audit, "window", lambda p, t: self.windows[p, t])):
            mock.start()
            self.addCleanup(mock.stop)
        for stage in (1, 2):
            for method in "RLSF":
                self.mock_run(method, stage)

    def mock_run(self, method, stage, *, tokens=200, seconds=5.0, empty=False, size=0, append=""):
        folder = self.project / method / str(stage)
        info = self.windows["P1", stage]
        previous = []
        prompt = f"本轮是 {info['version']} 正式功能版发布后的评估。\n"
        for v in info["versions"]:
            prompt += f"{v} {info['dates'][v]}  10 个文件，其中 8 份 UTF-8 文本"
            prompt += ("　本轮新增" if v in info["new"] else "") + "\n"
        prompt += "每次可发多条查档指令，...\n"
        if stage == 2:
            path = folder.parent / "1/final.json"
            previous = [sol.hash_file(path)]
            prev = sol.read(path)
            prompt += f"上一期交接原文\n{prev['handoff']}\n上一期自用笔记\n{prev['notes']}\n"
        slot = "RLSF".index(method)
        start = datetime(2026, 1, stage, 0, 0, slot, tzinfo=timezone.utc)
        identity = dict(project="P1", stage=stage, version=self.windows["P1", stage]["version"],
                        method=method, previous=previous, started=start.isoformat())
        put(folder / "start.json", identity)
        obs = dict(ops=["topic *"], text="2.2.0/a.py:1 正文提及未来计划 2.3.0/x:2",
                   shown=[1], queued=[2], seen=[["2.2.0/a.py", 1]])
        if method == "R":
            put(folder / "opening.json", obs)
            prompt += obs["text"] + "\n"
        ident = 100 * stage + 10 * slot
        retry = method == "F"
        end = fake_step(folder / "step001", ident, start,
                        (prompt + append).ljust(size, "字"), dict(ops=obs["ops"], notes="", handoff=""),
                        100, 2.0, retry)
        put(folder / "step001/observation.json", obs)
        submission = dict(ops=[], handoff="" if empty else f"交付稿-{method}-{stage}",
                          notes=f"笔记-{method}-{stage}")
        end = fake_step(folder / "step002", ident + 1, end, prompt + obs["text"], submission,
                        tokens - 100, round(seconds - 2 - int(retry), 4), False)
        budget = tokens > 420000 or seconds > 1800
        status = "budget" if budget else ("empty" if empty else "done")
        cost = dict(input=tokens - 20, output=20, total=tokens, cached=4, reason=6,
                    retries=int(retry), wall=seconds)
        values = {k: "" if budget else submission[k] for k in ("handoff", "notes")}
        put(folder / "final.json", dict(identity, status=status, steps=2, cost=cost, **values,
            finished=end.isoformat(), elapsed=(end - start).total_seconds()))
        for key, value in values.items():
            (folder / (key + ".md")).write_text(value + "\n", encoding="utf8")

    def result(self, stage=1):
        return audit.audit("P1", stage, self.root)

    def test_sources_and_parallel_receipts(self):
        self.assertEqual([len(w["versions"]) for w in self.windows.values()], [6, 10, 2, 3, 6, 12])
        self.assertIn("1.10.14", self.windows["P3", 1]["versions"])
        self.assertNotIn("1.10.15", self.windows["P3", 1]["versions"])
        self.assertIn("1.10.15", self.windows["P3", 2]["versions"])
        report = self.result(2)
        self.assertTrue(report["all_done"])
        self.assertEqual(report["totals"], dict(input=720, output=80, total=800,
                                              retries=1, wall=20, cached=16, reason=24))
        self.assertEqual(report["methods"]["F"]["attempts"], 3)
        self.assertEqual(report["methods"]["R"]["lines"], 1)
        output = audit.save(self.root, report)
        self.assertEqual(audit.save(self.root, self.result(2)), output)
        output.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "既有"):
            audit.save(self.root, report)
        self.assertEqual(output.read_bytes(), b"old")

    def test_budget_empty_and_characters(self):
        self.mock_run("F", 2, tokens=420000, seconds=1800, size=245000)
        self.mock_run("S", 2, tokens=420001)
        self.mock_run("L", 2, seconds=1800.0001)
        self.mock_run("R", 2, empty=True)
        data = self.result(2)
        self.assertFalse(data["all_done"])
        self.assertEqual([v["status"] for v in data["methods"].values()],
                         ["done", "budget", "budget", "empty"])
        self.assertEqual(data["totals"]["total"], 840401)
        self.mock_run("F", 2, size=245001)
        with self.assertRaisesRegex(ValueError, "字符上限"):
            self.result(2)

    def test_isolation(self):
        with self.assertRaisesRegex(ValueError, "日期"):
            audit.catalogue("本轮是 2.2.0 正式功能版发布后的评估。\n"
                            "2.3.0 2025-06-05  12 个文件，其中 3 份 UTF-8 文本",
                            self.windows["P1", 1])
        self.mock_run("F", 2, append="交付稿-S-1\n")
        with self.assertRaisesRegex(ValueError, "其他组"):
            self.result(2)
        self.mock_run("S", 1, append="笔记-L-1\n")
        with self.assertRaisesRegex(ValueError, "其他组"):
            self.result()
        with self.assertRaisesRegex(ValueError, "不完整"):
            audit.inherited("上一期交接原文\nA\n上一期自用笔记\nB\n",
                            dict(handoff="A", notes="C"), [])

    def test_tampering(self):
        for name, keys, replacement in [
            ("start.json", ["previous"], []),
            ("final.json", ["cost", "wall"], 4),
            ("final.json", ["status"], "empty"),
            ("step001/try2/answer.json", ["raw", "audit", "effort"], "low"),
            ("step001/try2/answer.json", ["raw", "audit", "tools_requested"], 1),
            ("step001/try2/answer.json", ["raw", "created"], 1),
            ("step001/try1/transport.json", ["wall"], 0.5),
            ("step002/try1/answer.json", ["raw", "id"], "local-00000000000000e6"),
            ("step002/action.json", ["notes"], "冒用"),
            ("step002/visibility.json", ["characters"], 1),
            ("step001/observation.json", ["seen"], [["2.4.0/test", 1]]),
            ("step001/observation.json", ["text"], "2.4.0/test 从 0 字节起的十六进制"),
        ]:
            with self.subTest(name=name, keys=keys):
                path = self.project / "F/2" / name
                old = path.read_bytes()
                row = node = sol.read(path)
                for k in keys[:-1]:
                    node = node[k]
                node[keys[-1]] = replacement
                put(path, row)
                with self.assertRaises(ValueError):
                    self.result(2)
                path.write_bytes(old)
        (self.project / "S/2/handoff.md").write_text("altered")
        with self.assertRaisesRegex(ValueError, "交付文件"):
            self.result(2)


if __name__ == "__main__":
    unittest.main()
