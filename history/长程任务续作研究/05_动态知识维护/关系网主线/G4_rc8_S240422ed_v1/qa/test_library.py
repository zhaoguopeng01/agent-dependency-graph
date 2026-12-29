"""Run from the study directory with python3 -B qa/test_library.py."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from library_s import GUIDE, Shelf


def doc(sid, title="", body=""):
    return dict(id=sid, utc="2000-01-01T00:00:00Z", title=title, body=body)


class TestLibrary(unittest.TestCase):
    def setUp(self):
        self.docs = [
            doc("9", "Orange", "  mixed Case  \n\nAT 2024abc  7\n  keep\t \n"),
            doc("10", "Blue", "候选AT2024abc  8\n[.*] (x)\nREAD *"),
            doc("12", "AT   2024abc", "unrelated"),
        ]
        self.history = {
            "T1": {"record.md": "alpha\nold\nomega\n", "memo": "prior only"},
            "T2": {"record.md": "alpha\nnew\nextra\nomega\n"},
        }
        self.shelf = Shelf(self.docs, ["10", "12"], self.history)

    def test_render_line_numbers(self):
        head = "[9] 2000-01-01T00:00:00Z Orange"
        self.assertEqual(self.shelf.render("9", []), head)
        self.assertEqual(self.shelf.render("9"), head +
                         "\n1|  mixed Case  \n2|\n3|AT 2024abc  7\n4|  keep\t ")
        self.assertEqual(self.shelf.render("9", [4, 2]), head + "\n4|  keep\t \n2|")
        for bad in (0, -1, 5, True, 1.0):
            with self.assertRaises(IndexError):
                self.shelf.render("9", [bad])
        with self.assertRaises(KeyError):
            self.shelf.render("999")

    def test_listing_and_read(self):
        index = self.shelf.run(["INDEX"])
        self.assertIn("\n[9]", index)
        self.assertIn("\n*[10]", index)
        self.assertNotIn("mixed", index)
        self.assertEqual(self.shelf.run(["READ 10 9"]), "> READ 10 9\n" +
                         self.shelf.render("10") + "\n" + self.shelf.render("9"))
        new = self.shelf.run(["READ NEW"])
        self.assertNotIn("[9]", new)
        self.assertIn("[10]", new)
        self.assertIn("[12]", new)
        full = self.shelf.run(["READ *"])
        self.assertLess(full.index("[9]"), full.index("[10]"))
        self.assertLess(full.index("[10]"), full.index("[12]"))
        self.assertNotIn("prior only", full)

    def test_literal_lines(self):
        for query in ("AT 2024abc", "at2024ABC", "AT\t2024abc"):
            hits = self.shelf.run(["LINES " + query])
            self.assertIn("3|AT 2024abc  7", hits)
            self.assertIn("1|候选AT2024abc  8", hits)
            self.assertIn("[12]", hits)
            self.assertNotIn("unrelated", hits)
            self.assertNotIn("mixed", hits)
            self.assertNotIn("READ *", hits)
        self.assertIn("1|  mixed Case  ", self.shelf.run(["LINES MIXED case"]))
        self.assertIn("2|[.*] (x)", self.shelf.run(["LINES [.*] (x)"]))
        self.assertIn("无结果", self.shelf.run(["LINES (.+)+$"]))
        self.assertIn("无结果", self.shelf.run(["LINES prior only"]))

    def test_bm25_field_weights_and_numeric_tie(self):
        docs = [doc("10", "red"), doc("9", "red"), doc("8", "", "red " * 50),
                doc("3", "fred", "fred"), doc("4", "red red"), doc("2", "red x y z")]
        s = Shelf(docs, [], {})
        self.assertEqual(s.rank("RED red"), ["4", "10", "9", "2", "8"])
        self.assertEqual(s.rank("nonexistent"), [])
        self.assertEqual(s.rank(""), [])
        self.assertEqual(s.rank("red"), s.rank("RED red"))
        self.assertEqual(s.run(["FIND red"]).splitlines()[1:],
                         [s.render(k, []) for k in s.rank("red")])
        self.assertEqual(self.shelf.rank("prior only"), [])
        self.assertEqual(Shelf([doc("1", "", "abc")], [], {}).rank("abc"), ["1"])

    def test_history_and_snapshot_isolation(self):
        self.history["T1"]["record.md"] = "later"
        self.history["T3"] = {"record.md": "later"}
        self.docs[0]["body"] = "later"
        result = self.shelf.run(["HISTORY T1"])
        self.assertIn("[T1/record.md]\n1|alpha\n2|old\n3|omega", result)
        self.assertIn("[T1/memo]\n1|prior only", result)
        self.assertNotIn("T2", result)
        full = self.shelf.run(["READ *", "HISTORY *"])
        self.assertIn("[T2/record.md]", full)
        self.assertNotIn("later", full)
        self.assertNotIn("prior only", Shelf(self.docs, [], {}).run(["HISTORY *"]))

    def test_diff_matches_before_numbering(self):
        result = self.shelf.run(["DIFF T1 T2 record.md"])
        self.assertIn("--- [T1/record.md]\n+++ [T2/record.md]", result)
        self.assertIn("-2|old\n+2|new\n+3|extra", result)
        self.assertNotIn("omega", result)
        s = Shelf([doc("A", "", "one\nlast\n"), doc("B", "", "one\nlast")], [], {})
        self.assertIn("-2|last\n+2|last\n\\ 末行无换行符", s.run(["DIFF A B"]))
        self.assertIn("无差异", s.run(["DIFF A A"]))
        self.assertIn("未找到", self.shelf.run(["DIFF T1 T2 memo"]))
        self.assertIn("未找到", self.shelf.run(["DIFF 9 999"]))

    def test_no_file_or_network_access_or_nested_operations(self):
        blocked = AssertionError("unexpected external access")
        with patch("builtins.open", side_effect=blocked), patch("io.open", side_effect=blocked), \
             patch("os.open", side_effect=blocked), patch("os.system", side_effect=blocked), \
             patch("socket.socket", side_effect=blocked), patch("subprocess.Popen", side_effect=blocked):
            s = Shelf(self.docs, ["10"], self.history)
            result = s.run(["READ 10", "LINES READ *", "FIND blue", "DIFF T1 T2 ../x",
                            "HISTORY ../x", "READ /etc/passwd", "READ 10\nREAD *",
                            "INDEX; READ *", "", "LINES", "READ NEW"])
        self.assertIn("3|READ *", result)
        self.assertNotIn("Orange", result)
        self.assertNotIn("prior only", result)
        self.assertEqual(result.count("无效操作或参数"), 4)
        self.assertTrue(result.endswith("3|READ *"))

    def test_no_read_cap_and_empty_inputs(self):
        s = Shelf([doc(str(i), "topic", "unique line") for i in range(500)], [], {})
        self.assertEqual(s.run(["READ *"]).count("1|unique line"), 500)
        self.assertEqual(s.run(["LINES unique"]).count("1|unique line"), 500)
        self.assertEqual(len(s.rank("topic")), 500)
        empty = Shelf([], [], {})
        self.assertEqual(empty.run([]), "")
        self.assertEqual(empty.rank("topic"), [])
        self.assertIn("无结果", empty.run(["READ NEW"]))
        self.assertIn("无通报 [999]", self.shelf.run(["READ 999 9"]))
        self.assertIn("3|AT 2024abc  7", self.shelf.run(["READ 999 9"]))
        for command in ("INDEX", "READ", "FIND", "LINES", "HISTORY", "DIFF"):
            self.assertIn(command, GUIDE)


if __name__ == "__main__":
    unittest.main()
