"""All altered files live in disposable subdirectories of audit/; no network or runner."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import unittest
from unittest.mock import patch

from archive_check import Archive, MONTHS
from sol_receipt import HERE, BASE, read, inspect_step, qualification, verify_client, ticks
from reconstruct import Reference, WARNING
import check as control


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trial"
        shutil.copytree(BASE/"qualification", self.path)

    def edit(self, name, *path_and_value):
        target = self.path/name
        data = read(target)
        d = data
        for key in path_and_value[:-2]:
            d = d[key]
        d[path_and_value[-2]] = path_and_value[-1]
        target.write_text(json.dumps(data))

    def test_qualification(self):
        verify_client()
        c = qualification()
        self.assertEqual(c["input"] + c["output"], c["total"])
        self.assertEqual(json.loads(c["answer"])["value"], 47)

    def test_cost_and_elapsed_reconciliation(self):
        for name, keypath in [
            ("usage.json", ("input", 10000)),
            ("usage.json", ("wall", 1)),
            ("usage.json", ("cached", 123)),
            ("try1/answer.json", ("raw", "usage", "total_tokens", 789)),
            ("try1/answer.json", ("raw", "usage", "completion_tokens_details",
                                  "reasoning_tokens", 9000)),
        ]:
            with self.subTest(name=name, keypath=keypath):
                self.edit(name, *keypath)
                with self.assertRaises(ValueError):
                    inspect_step(self.path)
                shutil.copyfile(BASE/"qualification"/name, self.path/name)
        with self.assertRaises(ValueError):
            ticks(1.30005)

    def test_isolation(self):
        for attr, value in (("authentication", "api"), ("agent_items", ["userMessage", "network"]),
                            ("tools_requested", 1), ("inherited_sources", 1),
                            ("developer_instructions", "extra"), ("base_instructions", "extra"),
                            ("per_call_ephemeral", False), ("isolated_dynamic_tools", False)):
            with self.subTest(attr=attr):
                file = "try1/answer.json"
                self.edit(file, "raw", "audit", attr, value)
                with self.assertRaises(ValueError):
                    inspect_step(self.path)
                shutil.copyfile(BASE/"qualification"/file, self.path/file)

    def test_prompt_and_request_shape(self):
        with self.assertRaises(ValueError):
            inspect_step(self.path, "another group")
        with self.assertRaises(ValueError):
            inspect_step(self.path, expected_schema={"type":"array"})
        self.edit("request.json", "messages", 0, "role", "system")
        with self.assertRaises(ValueError):
            inspect_step(self.path)

    def test_one_prior_transport_failure_is_counted(self):
        t1, t2 = self.path/"try1", self.path/"try2"
        t1.rename(t2)
        t1.mkdir()
        previous = read(t2/"start.json")
        previous["utc"] = "2026-12-18T14:35:40+00:00"
        (t1/"start.json").write_text(json.dumps(previous))
        (t1/"transport.json").write_text(json.dumps(dict(utc="2026-12-18T14:35:45+00:00",
                                                         error="synthetic", message="fixture", wall=5)))
        with self.assertRaises(ValueError):
            inspect_step(self.path)
        self.edit("usage.json", "retries", 1)
        self.edit("usage.json", "wall", read(t2/"answer.json")["wall"]+5)
        self.assertEqual(inspect_step(self.path)["retries"], 1)
        shutil.copyfile(t2/"answer.json", t1/"answer.json")
        with self.assertRaises(ValueError):
            inspect_step(self.path)

    def test_prior_request_must_match_response_identity(self):
        self.edit("try1/start.json", "identity", "effort", "high")
        with self.assertRaises(ValueError):
            inspect_step(self.path)

    def test_duplicated_key_cannot_hide_bill(self):
        p = self.path/"usage.json"
        p.write_text('{"cached":99,' + p.read_text()[1:])
        with self.assertRaises(ValueError):
            inspect_step(self.path)


class ArchiveTests(unittest.TestCase):
    def test_topic_authorized_across_all_cutoffs(self):
        for i, expected in enumerate((182, 234, 262, 281, 317)):
            frame = Archive(MONTHS[i])
            prior = [dict(method="R", month=s, stage=j+1, handoff="old", notes="own")
                     for j, s in enumerate(MONTHS[:i])]
            ref = Reference(frame, "R", prior)
            obj = ref.retrieve(["topic *"])
            self.assertEqual(len(obj["seen"]), expected)
            self.assertEqual(frame.locate(obj["text"]), list(map(tuple, obj["seen"])))
            self.assertEqual(obj["shown"], [1])
            self.assertFalse(obj["queued"])

    def test_scope_parentage_and_warning(self):
        frame = Archive(MONTHS[1])
        prev = dict(method="S", stage=1, month=MONTHS[0], handoff="synthetic", notes="earlier")
        ref = Reference(frame, "S", [prev])
        self.assertIn("synthetic", ref.header)
        self.assertIn("earlier", ref.header)
        with self.assertRaises(ValueError):
            Reference(frame, "F", [prev])
        with self.assertRaises(ValueError):
            Reference(frame, "S", [])
        self.assertIn("无此文件", ref.retrieve(["read 2023-05.notes"])["text"])
        self.assertIn("earlier", ref.retrieve(["read 2022-01.notes"])["text"])
        self.assertNotIn(WARNING, ref.prompt(0, 0)[0])
        self.assertIn(WARNING, ref.prompt(319200, 0)[0])
        self.assertIn(WARNING, ref.prompt(0, 1368)[0])

    def test_search_and_paging(self):
        arc = Archive("2022-01")
        ref = Reference(arc, "F", [])
        obj = ref.retrieve(["read N202201_jan-24"])
        self.assertTrue(obj["queued"])
        page = obj["queued"][0]
        nxt = ref.retrieve([f"more {page}"])
        self.assertEqual(nxt["shown"], [page])
        self.assertNotEqual(obj["seen"], nxt["seen"])
        search = ref.retrieve(["grep 2022-01 aRRay.FROMAsynC"])
        self.assertIn(["N202201_jan-25", 42], search["seen"])
        self.assertNotIn(["N202110_oct-26", 536], search["seen"])
        for _ in range(7):
            ref.retrieve(["more 1"])
        msg, folded = ref.prompt(0, 0)
        self.assertGreater(folded, 0)
        self.assertIn("已折叠", msg)

    def test_authorized_original_lines(self):
        arc = Archive("2022-01")
        row = f"N202201_jan-25:42 {arc.lines['N202201_jan-25'][41]}"
        self.assertEqual(arc.locate(row), [("N202201_jan-25", 42)])
        for bad in (row + "改写", "N202201_jan-25:0", "N202505_may-28:1105 future",
                    "G202511:1 future", "N202201_jan-25:99999 missing"):
            with self.assertRaises(ValueError):
                arc.locate(bad)

    def test_time_boundaries(self):
        end = Archive(MONTHS[-1])
        prior = {}
        for month, expected in zip(MONTHS, (110, 17, 18, 48, 4)):
            frame = Archive(month)
            self.assertEqual(set(frame.docs) - set(prior), set(frame.added()))
            self.assertEqual(len(frame.added()), expected)
            for k, old in prior.items():
                self.assertEqual(old, frame.docs[k])
            for k in list(set(end.docs)-set(frame.docs)) + ["../README.md", "样例01_Array.fromAsync.md",
                                                             "N202511_november-17", "版本核对.json"]:
                with self.assertRaises(ValueError):
                    frame.document(k)
            prior = frame.docs


class ControlTests(unittest.TestCase):
    def test_counterfactual_action_and_duplicate_keys(self):
        genuine = dict(ops=[], handoff="fixture", notes="own")
        control.check_action(genuine, json.dumps(genuine))
        with self.assertRaises(ValueError):
            control.check_action(genuine, json.dumps(dict(genuine, notes="changed")))
        with self.assertRaises(ValueError):
            control.check_action(genuine, '{"notes":"hidden",' + json.dumps(genuine)[1:])

    def test_calendar_and_prompt_boundaries(self):
        self.assertEqual(control.concurrency([(0,2), (0,3), (2,4), (3,4)]), 2)
        self.assertEqual(control.concurrency([(0,2), (0,3), (1,4)]), 3)
        expected = {"input": 45, "output": 10, "cached": 12, "reason": 4, "total": 55,
                    "wall": 2.3456, "retries": 0}
        control.confirm_cost(expected, expected)
        with self.assertRaises(ValueError):
            control.confirm_cost(dict(expected, total=71), expected)

    def test_snapshot_cannot_be_rewritten(self):
        with TemporaryDirectory(dir=HERE) as root, patch.object(control, "RESULTS", Path(root)):
            a = control.record(1, dict(status="done"), False)
            self.assertFalse(list(Path(root).glob("*")))
            self.assertEqual(a, control.record(1, dict(status="done"), True))
            with self.assertRaises(ValueError):
                control.record(1, dict(status="modified"), True)
            self.assertEqual(a, control.record(1, dict(status="done"), False))


if __name__ == "__main__":
    unittest.main()
