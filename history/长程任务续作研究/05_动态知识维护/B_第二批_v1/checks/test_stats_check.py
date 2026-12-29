"""仅用内存数据，验证准入、裁定、配对、用量和异常检测。"""
import copy
from decimal import Decimal
from unittest import TestCase, main
from unittest.mock import patch

if __package__:
    from . import stats_check as audit
else:
    import stats_check as audit


def decision(s="ok", t="supported", c="current"):
    return dict(semantic=s, trace=t, change=c, why="核对过原件", where="第1段")


class OfflineChecks(TestCase):
    def test_gate_requires_whole_prefix_before_results_or_runs(self):
        files = {"verdict.py", "protocol.lock.json", "blind/P1-1.json",
                 "blind/private/P1-1.json", "checks/receipts/P1-1.json"}
        files.update(f"ratings/{who}/P1-1.json" for who in ("A", "B", "裁定"))
        files.update(f"qc/P1-1.{k}.json" for k in ("start", "done", "technical", "resolved"))
        files.update(f"runs/P1/{m}/1/final.json" for m in "FSLR")
        first = dict(batch="P1-1", qc="cleared", utc="2026-01-01T08:00:00Z",
                     files=dict.fromkeys(files, audit.PIN))
        allowed = {"qc/P1-1.accepted.json": first, "qc/P1-2.accepted.json": dict(batch="P1-2", qc="pending")}
        with patch.object(audit, "read", side_effect=allowed.__getitem__), \
             patch.object(audit, "file_at") as file_at, patch.object(audit, "digest") as digest:
            with self.assertRaisesRegex(ValueError, "未签收"):
                audit.verify("P1-2")
            file_at.assert_not_called()
            file_at.side_effect = ValueError("导出缺失")
            with self.assertRaisesRegex(ValueError, "导出缺失"):
                audit.verify("P1-1")
            first["files"]["runs/P1/F/2/final.json"] = "outside"
            with self.assertRaisesRegex(ValueError, "清单"):
                audit.verify("P1-1")
            digest.assert_not_called()

    def test_paired_transitions(self):
        # 旧有据到仅失证、失义、保留；旧仅正确到恢复；旧错误到恢复、持续。
        rows = []
        for old, now in ((2, 1), (2, 0), (2, 2), (1, 2), (0, 1), (0, 0)):
            item = decision("ok" if now else "wrong", "supported" if now == 2 else "partial")
            rows.append(dict(**item, prior_ok=int(old >= 1), prior_grounded=int(old == 2),
                             ok=int(now >= 1), grounded=int(now == 2), agree_semantic=1, agree_trace=1,
                             agree_change=1, initial_difference=0, resolved_by_chair=0))
        result = audit.section(rows, True)
        self.assertEqual(result["prior_grounded_lost_trace_only"], 1)
        self.assertEqual(result["prior_grounded_lost_semantic"], 1)
        self.assertEqual(result["only_evidence"], 2)
        self.assertEqual(result["ok_followup"],
                         dict(eligible=4, lost=1, missed_before=2, recovered=1, persistent=1))
        self.assertEqual(result["grounded_followup"],
                         dict(eligible=3, lost=2, missed_before=3, recovered=1, persistent=2))
        rows[0]["prior_ok"] = None
        with self.assertRaisesRegex(ValueError, "配对缺失"):
            audit.section(rows, True)

    def test_ruling_coverage_and_extra_review(self):
        keys = {k: (k, "update") for k in "xyz"}
        agreed = decision("unclear")
        x, y = decision(), decision(t="partial")
        warning = dict(where="第2段", claim="建议操作", why="资料反证", basis="contradicted")
        left = dict(items=dict(x=x, y=agreed, z=x), critical=[], extra=[])
        right = dict(items=dict(x=y, y=agreed, z=x), critical=[], extra=[warning])
        rulings = {"a.x": y, "a.y": x, "a.z": decision(c="independent"),
                   "a.critical": dict(why="核对后未升格", critical=[])}
        chair = dict(batch="P1-2", qc="cleared", check="已核查", extras="已查", decisions=rulings)
        report = dict(batch="P1-2", summary=dict(F=dict(id="a", passed=False, content=True, status="fail",
                      semantic=3, grounded=2, critical=[], readers=["unresolved", "fail"])),
                      decisions=dict(a=dict(items=dict(x=y, y=x, z=rulings["a.z"]), critical=[],
                                            extraA=[], extraB=[warning])),
                      disagreements={"a.x": [x, y], "a.y": [agreed, agreed],
                                     "a.critical": [dict(critical=[], extra=[]), dict(critical=[], extra=[warning])]})
        def evaluate():
            with patch.object(audit, "read", side_effect=[{"a": left}, {"a": right}, chair, report]):
                return audit.review("P1-2", keys, {"F": "a"}, {"F": True})
        result = evaluate()
        prior = {k: dict(ok=1, grounded=1, trace="supported") for k in keys}
        points, extras = audit.points_for(dict(identifier="a"), keys, result, prior)
        self.assertEqual(len(extras), 1)
        self.assertEqual([p["initial_difference"] for p in points], [1, 1, 0])
        self.assertEqual([p["resolved_by_chair"] for p in points], [1, 1, 1])
        for k in ("a.x", "a.y", "a.critical"):
            chair["decisions"] = {n: v for n, v in rulings.items() if n != k}
            with self.assertRaisesRegex(ValueError, "裁定缺失"):
                evaluate()
        chair["decisions"] = rulings
        report["summary"]["F"]["passed"] = True
        with self.assertRaisesRegex(ValueError, "passed"):
            evaluate()

    def test_status(self):
        for row, critical, done, expected, content in [
            (decision(), [], True, "pass", True),
            (decision(t="unclear"), [], True, "unresolved", True),
            (decision("unclear"), [], True, "unresolved", False),
            (decision("unclear", "na"), [], True, "fail", False),
            (decision("missing"), [], True, "fail", False),
            (decision(), ["误导"], True, "fail", False),
            (decision(), [], False, "fail", False),
        ]:
            self.assertEqual(audit.outcome({"x": row}, critical, done),
                             dict(content=content, passed=expected == "pass", status=expected))

    def test_charge_and_sequence(self):
        clock = [f"2026-01-01T00:00:0{i}Z" for i in range(7)]
        usage = dict(prompt_tokens=110, completion_tokens=10, total_tokens=120,
                     prompt_tokens_details=dict(cached_tokens=50), completion_tokens_details=dict(reasoning_tokens=5))
        cost = dict(input=110, output=10, total=120, cached=50, reason=5, retries=1, wall=Decimal("3.01"))
        step = dict(id="1", started=clock[0], finished=clock[6], cost=cost, characters=6, folded=0)
        records = {"s/usage.json": copy.copy(cost), "s/try1/start.json": dict(utc=clock[0]),
                   "s/try1/transport.json": dict(utc=clock[2], wall=Decimal("1.08")),
                   "s/try2/start.json": dict(utc=clock[4]),
                   "s/try2/answer.json": dict(utc=clock[6], wall=Decimal("1.93"), raw=dict(id="1", usage=usage)),
                   "s/visibility.json": dict(characters=6, folded=0)}
        with patch.object(audit, "read", side_effect=records.__getitem__):
            seen = set()
            self.assertEqual(audit.cost_of_step("s", step, seen)[0], cost)
            with self.assertRaisesRegex(ValueError, "回执编号"):
                audit.cost_of_step("s", step, seen)
            records["s/usage.json"]["wall"] = Decimal("1.93")
            with self.assertRaisesRegex(ValueError, "本地账单"):
                audit.cost_of_step("s", step, set())
            records["s/try2/start.json"]["utc"] = clock[1]
            with self.assertRaisesRegex(ValueError, "重试顺序"):
                audit.cost_of_step("s", step, set())
        self.assertEqual(audit.peak([(0, 3), (1, 4), (3, 5)]), 2)
        with self.assertRaisesRegex(ValueError, "并发"):
            audit.peak([(0, 3), (1, 4), (2, 5)])

    def test_csv_repeated_rows_and_json_duplicate_keys(self):
        expected = [dict(method="S", wall=Decimal("3.1000"), prior_ok=None)]
        with patch.object(audit, "raw", return_value=b"method,wall,prior_ok\nS,3.1,\n"):
            audit.compare_csv("example", expected)
            with self.assertRaisesRegex(ValueError, "重复次数"):
                audit.compare_csv("example", expected * 2)
        with self.assertRaisesRegex(ValueError, "重复键"):
            audit.decode('{"x": 1, "x": 2}')


if __name__ == "__main__":
    main()
