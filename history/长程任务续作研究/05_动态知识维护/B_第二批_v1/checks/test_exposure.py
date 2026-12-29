"""Synthetic requests only. Run with python3 -B checks/test_exposure.py."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exposure import Desk, POLICY, ReleaseShelf, build_report, replay, save


class TinyShelf(ReleaseShelf):
    def __init__(self, project, stage):
        self.p, self.t = project, stage
        self.task = "测试工作说明 1.0.0/doc:2 unseen"
        self.versions = ["1.0.0"] + (["1.0.1", "1.1.0"] if stage == 2 else [])
        self.current = self.versions[-1]
        self.new = set(self.versions[1:] if stage == 2 else self.versions)
        self.files, self.names, self.hashes, self.sizes = {}, {}, {}, {}
        self.news_index, self.count = {}, []
        self.manifest = "synthetic"
        for v in self.versions:
            data = {"doc": "csv\nunseen\n" + ("modified" if v == "1.0.1" else "original"),
                    "copy": "csv\nunseen\noriginal",
                    "big": "x" * 100000 + "\n" + "y" * 24000}
            self.names[v] = sorted(v + "/" + name for name in data)
            self.news_index[v] = [(v + "/doc", 1, 3)]
            self.count.append(dict(v=v, utc="2024-02-01", files=3, text=3))
            for name, s in data.items():
                key = v + "/" + name
                self.files[key] = s
                self.hashes[key] = hashlib.sha256(s.encode()).hexdigest()
                self.sizes[key] = len(s)


def make_run(root, stage, method, ops, project="P1", notes="old note"):
    shelf = TinyShelf(project, stage)
    path = root / "runs" / project / method / str(stage)
    prior = None if stage == 1 else {"handoff": "1.0.0/doc:2 unseen", "notes": notes}
    desk = Desk(shelf, method, prior)
    log = []
    if method == "R":
        log.append(desk.fetch(["topic *"]))
        save(path / "opening.json", log[-1])
    for i, commands in enumerate(ops + [None]):
        step = path / f"step{i+1:03}"
        prompt, folded = desk.prompt(log, i * 102, i)
        request = {"messages": [{"content": prompt, "role": "user"}]}
        save(step / "request.json", request)
        wire = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
        save(step / "visibility.json", dict(characters=len(prompt), folded=folded))
        save(step / "usage.json", dict(input=100, output=2, cached=10, wall=1, retries=0,
                                      gross_characters=len(prompt), request_sha256=hashlib.sha256(wire).hexdigest()))
        if commands is not None:
            log.append(desk.fetch(commands))
            save(step / "observation.json", log[-1])
    return path, shelf


class ExposureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_all_methods_and_periods(self):
        for stage in (1, 2):
            save(self.root / "qc" / f"P1-{stage}.technical.json", dict(batch=f"P1-{stage}"))
            for method in POLICY:
                ops = [["read @/doc:1"], ["files @"]] if stage == 1 else [
                    ["read previous.handoff previous.notes 1.0.0/doc:1-2 @/doc:1 1.0.1/doc:1 @/copy:1"]]
                make_run(self.root, stage, method, ops)
        first = build_report("P1", 1, self.root, TinyShelf)
        row = first["rows"][0]
        self.assertEqual((row["line_hits"], row["version_lines"], row["distinct_lines"]), (2, 1, 1))
        self.assertEqual((row["source_chars"], row["repeat_chars"], row["old_lines"]), (6, 3, 0))
        self.assertGreater(first["rows"][-1]["auto_source_chars"], 0)
        second = build_report("P1", 2, self.root, TinyShelf)
        row = second["rows"][0]
        self.assertEqual((row["version_lines"], row["distinct_lines"], row["line_hits"]), (5, 4, 5))
        self.assertEqual((row["target_lines"], row["old_lines"], row["new_lines"]), (2, 2, 3))
        self.assertEqual((row["prior_seen_lines"], row["prior_unseen_old_lines"]), (1, 1))
        self.assertEqual((row["prior_seen_distinct_lines"], row["same_file_chars"]), (1, 3))
        self.assertEqual(row["old_handoff_chars"], 3 * len("1.0.0/doc:2 unseen"))
        self.assertEqual(row["old_notes_chars"], 3 * len("old note"))
        self.assertEqual(row["input_tokens"], 200)
        self.assertNotIn("unseen\n", json.dumps(second, ensure_ascii=False))
        self.assertEqual(second, build_report("P1", 2, self.root, TinyShelf))
        out = self.root / "checks" / "exposure" / "P1-2.json"
        save(out, second)
        save(out, second)
        out.write_bytes(out.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            save(out, second)

    def test_folded_and_queued_fragments(self):
        path, shelf = make_run(self.root, 1, "F", [["read @/big"]] * 5 + [["more 1 2"]])
        row, calls, _ = replay(path, shelf, "F", set(), hashlib.sha256())
        self.assertEqual(calls[1]["source_chars"], 64000)
        self.assertGreater(calls[1]["queued_pages"], 0)
        self.assertEqual(row["version_chars"], 64000)
        self.assertEqual(row["version_lines"], 1)
        self.assertGreater(row["folded"], 0)
        self.assertEqual(calls[-1]["source_chars"], 64000 * (6 - calls[-1]["folded"]))
        self.assertEqual(row["prompt_chars"], sum(q["prompt_chars"] for q in calls))

    def test_all_projects_and_distinct_rereads(self):
        for project in ("P1", "P2", "P3"):
            for stage in (1, 2):
                save(self.root / "qc" / f"{project}-{stage}.technical.json", dict(batch=f"{project}-{stage}"))
                for method in POLICY:
                    make_run(self.root, stage, method, [["read @/doc:1"]], project)
            report = build_report(project, 2, self.root, TinyShelf)
            self.assertEqual(len(report["requests"]), 8)
            row = report["rows"][0]
            # Same file in a newly arrived release, no direct retrieval of an old version.
            self.assertEqual((row["prior_seen_lines"], row["prior_seen_distinct_lines"]), (0, 1))
            self.assertEqual((row["old_lines"], row["new_lines"]), (0, 1))

    def test_retrieving_queued_material_and_long_notes(self):
        path, shelf = make_run(self.root, 1, "F", [["read @/big"], ["more 3"]])
        row, calls, _ = replay(path, shelf, "F", set(), hashlib.sha256())
        self.assertEqual(calls[1]["version_chars"], 64000)
        self.assertEqual(calls[2]["version_chars"], 96000)
        self.assertEqual(row["version_chars"], 96000)
        notes = "1.0.0/doc:1 csv\n" * 7000
        path, shelf = make_run(self.root, 2, "F", [["read previous.notes"]], notes=notes)
        row, calls, _ = replay(path, shelf, "F", set(), hashlib.sha256())
        self.assertEqual(row["source_chars"], 0)
        self.assertEqual(calls[1]["old_notes_chars"], len(notes) + 64000 - len("previous.notes\n"))
        self.assertGreater(calls[1]["queued_pages"], 0)

    def test_missing_gate_before_any_run_access(self):
        def fail(*args):
            self.fail("read material without a technical receipt")
        for project in ("P1", "P2", "P3"):
            with self.assertRaisesRegex(ValueError, "技术验收"):
                build_report(project, 1, self.root, fail)
            save(self.root / "qc" / f"{project}-1.technical.json", {"batch": project + "-1"})
            with self.assertRaisesRegex(ValueError, "技术验收"):
                build_report(project, 2, self.root, fail)

    def test_each_tampered_record_rejected(self):
        path, shelf = make_run(self.root, 1, "F", [["read @/doc:1"]])
        for filename, field, changed in [
            ("step001/observation.json", "seen", []),
            ("step001/observation.json", "shown", [2]),
            ("step001/observation.json", "queued", [1]),
            ("step001/usage.json", "input", 200),
            ("step002/visibility.json", "folded", 1),
            ("step002/usage.json", "gross_characters", 0),
            ("step002/request.json", "messages", None)
        ]:
            file = path / filename
            raw = file.read_bytes()
            record = json.loads(raw)
            if changed is None:
                changed = [{"content": record["messages"][0]["content"].replace("doc:1 csv", "doc:1 zzz"),
                            "role": "user"}]
            record[field] = changed
            file.write_text(json.dumps(record))
            with self.subTest(field=field), self.assertRaises(ValueError):
                replay(path, shelf, "F", set(), hashlib.sha256())
            file.write_bytes(raw)


if __name__ == "__main__":
    unittest.main()
