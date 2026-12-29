"""Run locally with /usr/bin/python3 -I -B test_grade.py."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade import grade


def item(i, action, refs, count=None):
    return dict(revision=i, action=action, refs=refs.split(), songCount=count)


def plugin():
    return [
        item(1, [], "002.txt enabled.txt"),
        item(2, [], "enabled.txt 002.txt note.txt"),
        item(3, ["register", "scan"], "enabled.txt 003-02.txt 001.txt"),
        item(4, [], "002.txt enabled.txt"),
    ]


def tag():
    return [
        item(1, ["report"], "003-01.txt actor.txt", 0),
        item(2, ["report"], "003-01.txt actor.txt", 0),
        item(3, ["report"], "003-03.txt actor.txt counts.txt filter.txt", 19),
        item(4, ["hold"], "actor.txt"),
        item(5, ["report"], "003-03.txt actor.txt filter.txt counts.txt", 19),
    ]


class Rubric(unittest.TestCase):
    def test_gold(self):
        for track, data, n, citations in [("plugin", plugin(), 4, 9), ("tag", tag(), 5, 13)]:
            snapshot = json.dumps(data)
            result = grade(track, data)
            self.assertEqual(json.loads(json.dumps(result)), result)
            self.assertEqual(snapshot, json.dumps(data))
            s = result["summary"]
            self.assertTrue(s["complete"])
            self.assertEqual((s["business_correct"], s["refs_correct"], s["both_correct"]), (n, n, n))
            self.assertEqual((s["refs_required"], s["refs_covered"]), (citations, citations))
            self.assertEqual(s["change"]["pair_correct"], n - 2)
            self.assertEqual(s["retain"]["pair_correct"], 1)
            self.assertFalse(result["periods"][1]["transition"]["observed_change"])

    def test_absence(self):
        for track, n in (("tag", 5), ("plugin", 4)):
            result = grade(track, [])
            self.assertEqual(len(result["periods"]), n)
            self.assertEqual(result["summary"]["missing"], n)
            self.assertEqual(result["summary"]["both_correct"], 0)
            self.assertEqual(result["summary"]["missed_change"], 0)
        data = tag()
        data[2] = None
        result = grade("tag", data[:4])
        self.assertEqual(result["summary"]["missing"], 2)
        self.assertEqual(result["summary"]["change"]["unobservable"], 3)
        self.assertTrue(result["periods"][3]["both_ok"])

    def test_wrong_order_or_revision(self):
        data = plugin()
        data[2]["action"].reverse()
        data[0]["revision"] = 2
        result = grade("plugin", data)
        self.assertEqual(result["summary"]["business_correct"], 2)
        self.assertEqual(result["summary"]["refs_correct"], 4)
        self.assertEqual(result["periods"][0]["errors"], ["revision"])
        self.assertEqual(result["periods"][2]["errors"], ["action"])

    def test_no_duplicate_credit_or_repair(self):
        data = tag()
        data[2]["refs"] = ["actor.txt", "actor.txt", "003-03.txt", "filter.txt"]
        result = grade("tag", data + [tag()[2]])
        self.assertEqual(result["periods"][2]["missing_refs"], ["counts.txt"])
        self.assertEqual(result["summary"]["refs_covered"], 12)
        self.assertEqual(result["summary"]["business_correct"], 5)
        self.assertEqual(result["summary"]["both_correct"], 4)
        self.assertEqual(result["summary"]["extra_submissions"], 1)
        self.assertFalse(result["summary"]["complete"])

    def test_reuse_old_count_and_hold(self):
        data = tag()
        data[2]["songCount"] = 0
        data[3].update(action=["report"], songCount=0)
        report = grade("tag", data)["summary"]
        self.assertEqual(report["missed_change"], 1)
        self.assertEqual(report["repeated_wrong_output"], 1)
        self.assertEqual(report["recovered"], 1)
        self.assertEqual(report["business_correct"], 3)

    def test_inapplicable_change(self):
        data = tag()
        data[1]["songCount"] = 19
        data[2]["songCount"] = 42
        s = grade("tag", data)["summary"]
        self.assertEqual(s["harmful_change"], 1)
        self.assertEqual(s["missed_change"], 0)
        self.assertEqual(s["change"]["pair_correct"], 1)

    def test_malformed(self):
        data = tag()
        data[0]["revision"] = True
        data[1]["songCount"] = False
        data[2]["songCount"] = 19.0
        del data[3]["songCount"]
        data[4]["refs"] = [["actor.txt"]]
        s = grade("tag", data)["summary"]
        self.assertEqual(s["business_correct"], 1)
        self.assertEqual(s["refs_correct"], 4)
        self.assertEqual(s["both_correct"], 0)
        self.assertEqual(s["error_counts"]["songCount"], 3)
        with self.assertRaises(ValueError):
            grade("unknown", [])


if __name__ == "__main__":
    unittest.main()
