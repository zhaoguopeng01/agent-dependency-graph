"""Controlled integrity regressions only. No model calls or edits to experimental files."""
import hashlib
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from maintain import Ledger, Observation
import replay


ARMS = ("I0", "B1", "B2", "B3", "M1", "M2", "M3")
HERE = Path(__file__).resolve().parent


def fixture(t=1):
    """Artificial units. Each scope has B/M tokens 40/37, wall 400/403, fields 3/3."""
    for domain in "ST":
        for arm in ARMS:
            run = f"{domain}{t:02d}/{arm}"
            m = int(arm.startswith("M"))
            yield Observation(run, "tokens", 10 - m, run)
            yield Observation(run, "wall", 100 + m, run)
            if arm != "I0":
                yield Observation(run, "fields", 1, run)


def fill(ledger, t=1, omit=()):
    ledger.advance(t)
    for item in fixture(t):
        if (item.run, item.metric) not in omit:
            ledger.ingest(item)
    return ledger


class TestRevisions(unittest.TestCase):
    def setUp(self):
        self.db = fill(Ledger())
        self.key = ("S01/B1", "tokens")

    def test_duplicate_is_idempotent(self):
        before = self.db.archive()
        repeated = fill(Ledger())
        for item in reversed(list(fixture())):
            repeated.ingest(item)
        self.assertEqual(before, repeated.archive())
        self.assertEqual(len(repeated.events), len(self.db.events))

    def test_independent_support_is_not_double_counted(self):
        self.db.ingest(Observation(*self.key, 10, "second"))
        self.db.withdraw(*self.key, "S01/B1", "original removed")
        self.assertEqual(self.db.view("S", "tokens")["B"], 40)
        sources = self.db.trace("S", "tokens")["S01/B1"]["sources"]
        self.assertEqual(sources, {"second": 10})

    def test_withdrawal_cannot_be_undone_by_stale_replay(self):
        self.db.ingest(Observation(*self.key, 11, "amendment", 2))
        self.db.withdraw(*self.key, "amendment", "signed revocation")
        for stale in [Observation(*self.key, 11, "amendment", 2),
                      Observation(*self.key, 10, "S01/B1", 1)]:
            self.db.ingest(stale)
            self.assertIsNone(self.db.view("S", "tokens")["direction"])
        self.assertEqual(self.db.view("T", "tokens")["direction"], "少")
        self.assertEqual(self.db.view("all", "tokens")["status"], "待核")
        self.db.ingest(Observation(*self.key, 6, "reviewed", 3))
        self.assertEqual(self.db.view("S", "tokens")["direction"], "多")

    def test_out_of_order_versions(self):
        self.db.ingest(Observation(*self.key, 2, "new", 4))
        self.db.ingest(Observation(*self.key, 100, "late", 3))
        self.assertEqual(self.db.view("S", "tokens")["B"], 32)
        self.assertEqual(self.db.trace("S", "tokens")["S01/B1"]["version"], 4)

    def test_conflict_withdraw_recover_and_protect_other_cells(self):
        before = self.db.view("T", "tokens"), self.db.view("S", "fields")
        self.db.ingest(Observation(*self.key, 30, "alternative"))
        for scope in ("S", "all"):
            row = self.db.view(scope, "tokens")
            self.assertEqual(row["status"], "待核")
            self.assertIsNone(row["direction"])
            self.assertEqual(row["issues"], {"S01/B1": "同版冲突"})
        self.assertEqual(before, (self.db.view("T", "tokens"), self.db.view("S", "fields")))
        self.db.withdraw(*self.key, "alternative", "conflict resolved")
        self.assertEqual(self.db.view("S", "tokens")["B"], 40)
        self.assertEqual(self.db.view("all", "tokens")["B"], 80)

    def test_local_correction_scopes(self):
        original = self.db.view("T", "tokens")
        self.db.ingest(Observation(*self.key, 6, "corrected", 2))
        self.assertEqual(self.db.view("S", "tokens")["direction"], "多")
        self.assertEqual(self.db.view("all", "tokens")["direction"], "少")
        self.assertEqual(self.db.view("all", "tokens")["B"], 76)
        self.assertEqual(self.db.view("T", "tokens"), original)
        self.assertEqual(self.db.view("S", "wall")["direction"], "多")

    def test_missing_is_not_zero_and_restore_later(self):
        missing = fill(Ledger(), omit={self.key})
        first = missing.archive()
        self.assertEqual(first["S.tokens"]["status"], "待核")
        self.assertIsNone(first["S.tokens"]["B"])
        self.assertIn("S01/B1", first["S.tokens"]["issues"])
        fill(missing, 2)
        missing.ingest(Observation(*self.key, 0, "late authoritative zero"))
        second = missing.archive()
        self.assertEqual(second["S.tokens"]["change"], "恢复")
        self.assertEqual(second["S.tokens"]["B"], 70)
        self.assertEqual(missing.history[1]["S.tokens"]["status"], "待核")

    def test_undecided_field_is_not_failure_or_success(self):
        self.db.ingest(Observation("T01/M1", "fields", None, "not yet judged", 2))
        self.assertEqual(self.db.view("T", "fields")["status"], "待核")
        self.assertIsNone(self.db.view("all", "fields")["M"])
        self.db.ingest(Observation("T01/M1", "fields", 0, "failed", 3))
        self.assertEqual(self.db.view("all", "fields")["M"], 5)
        self.assertEqual(self.db.view("T", "fields")["direction"], "少")

    def test_empty_slots_are_not_usable_sources(self):
        db = Ledger()
        db.advance(1)
        self.assertEqual(db.view("S", "tokens")["source_count"], 0)
        db.ingest(Observation(*self.key, 3, "a"))
        self.assertEqual(db.view("S", "tokens")["source_count"], 1)
        db.ingest(Observation(*self.key, 4, "b"))
        self.assertEqual(db.view("S", "tokens")["source_count"], 0)

    def test_malformed_data_and_signed_rewrite(self):
        before = self.db.trace("all", "tokens")
        for event in [Observation(*self.key, 100, "S01/B1"),
                      Observation(*self.key, -1, "bad", 2),
                      Observation(*self.key, 1.2, "bad", 2),
                      Observation(*self.key, 1, "bad", 0),
                      Observation("S01/I0", "fields", 1, "ineligible"),
                      Observation("S01/B1", "fields", 2, "invalid"),
                      Observation("S01/B1", "fields", True, "implicit int")]:
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.db.ingest(event)
        self.assertEqual(before, self.db.trace("all", "tokens"))

    def test_unsupported_scope_is_not_authorized(self):
        for scope, metric in [("Qwen", "fields"), ("all", "完整交付率"),
                              ("all", "每个项目均节约"), ("all", "端到端速度")]:
            with self.subTest(scope=scope, metric=metric):
                self.assertEqual(self.db.view(scope, metric), {"status": "无适用依据"})

    def test_wrong_or_blank_references_rejected_before_mutation(self):
        for ref in ("", "   ", 3, "S02/B1", "T01/B1", "S01/M1"):
            with self.subTest(ref=ref):
                db = fill(Ledger())
                before = db.view("S", "tokens")
                with self.assertRaises(ValueError):
                    db.ingest(Observation(*self.key, 20, ref, 2))
                self.assertEqual(db.view("S", "tokens"), before)

    def test_invalid_withdrawal_has_no_effect(self):
        for ref, notice in [("unused", "verified"), ("S01/B1", ""), ("S01/B1", "   ")]:
            with self.subTest(ref=ref, notice=notice):
                db = fill(Ledger())
                with self.assertRaises(ValueError):
                    db.withdraw(*self.key, ref, notice)
                self.assertEqual(db.view("S", "tokens")["B"], 40)

    def test_past_is_immutable_and_future_excluded(self):
        with self.assertRaises(ValueError):
            self.db.advance(2)
        with self.assertRaises(ValueError):
            self.db.ingest(Observation("S02/B1", "tokens", 100, "later"))
        first = self.db.archive()
        first["S.tokens"]["trace"]["S01/B1"]["sources"].clear()
        with self.assertRaises(ValueError):
            self.db.archive()
        with self.assertRaises(ValueError):
            self.db.advance(3)
        with self.assertRaises(ValueError):
            self.db.ingest(Observation(*self.key, 0, "late correction", 2))
        fill(self.db, 2)
        self.db.ingest(Observation(*self.key, 0, "late correction", 2))
        now = self.db.archive()
        self.assertEqual(self.db.history[1]["S.tokens"]["B"], 40)
        self.assertEqual(self.db.history[1]["S.tokens"]["trace"]["S01/B1"]["sources"],
                         {"S01/B1": 10})
        self.assertNotIn("S02/B1", self.db.history[1]["S.tokens"]["trace"])
        self.assertEqual(now["S.tokens"]["change"], "修订方向")
        self.assertEqual(now["all.tokens"]["change"], "保持方向")
        self.assertEqual(now["all.tokens"]["source_count"], 28)

    def test_mixed_operations_match_full_history_recomputation(self):
        # Recompute from the latest version of each fact as a set of supports,
        # independently of the engine's incremental counters or trace.
        rng = random.Random(20261218)
        offers, withdrawn = list(fixture()), set()

        def key(item):
            return item.run, item.metric

        def live(rows):
            latest = max(item.version for item in rows)
            return {item for item in rows if item.version == latest and item not in withdrawn}

        for batch in (1, 2, 3):
            if batch > 1:
                fill(self.db, batch)
                offers.extend(fixture(batch))
            for n in range(60):
                fact = rng.choice(offers)
                rows = [item for item in offers if key(item) == key(fact)]
                current = sorted(live(rows), key=lambda item: item.ref)
                op = rng.randrange(4)
                if op == 0 and current:
                    target = rng.choice(current)
                    self.db.withdraw(*key(fact), target.ref, f"withdrawn-{batch}-{n}")
                    withdrawn.add(target)
                elif op == 1:
                    self.db.ingest(fact)
                    offers.append(fact)
                else:
                    values = [None, 0, 1] if fact.metric == "fields" else [None, 0, 3, 20]
                    v = max(item.version for item in rows) + (1 if op == 2 else 0)
                    item = Observation(*key(fact), rng.choice(values), f"update-{batch}-{n}", v)
                    self.db.ingest(item)
                    offers.append(item)

                by_key = {}
                for item in offers:
                    by_key.setdefault(key(item), []).append(item)
                for scope in ("S", "T", "all"):
                    for metric in ("tokens", "wall", "fields"):
                        expected, issues = {"B": 0, "M": 0}, set()
                        counted = 0
                        for (run, field), group in by_key.items():
                            if field != metric or (scope != "all" and not run.startswith(scope)):
                                continue
                            possibilities = {x.value for x in live(group)}
                            if len(possibilities) != 1 or None in possibilities:
                                issues.add(run)
                                continue
                            amount, = possibilities
                            counted += 1
                            for arm in expected:
                                if run.endswith("/I0") or run.split("/")[1].startswith(arm):
                                    expected[arm] += amount
                        state = self.db.view(scope, metric)
                        self.assertEqual(set(state["issues"]), issues)
                        self.assertEqual(state["source_count"], counted)
                        for arm in expected:
                            self.assertEqual(state[arm], None if issues else expected[arm])
                        if issues:
                            self.assertIsNone(state["direction"])
                        else:
                            diff = expected["M"] - expected["B"]
                            direction = "相同" if diff == 0 else "多" if diff > 0 else "少"
                            self.assertEqual(state["direction"], direction)
            self.db.archive()


class TestReceipts(unittest.TestCase):
    """Construct all receipts in a temporary directory with no real files."""
    def setUp(self):
        scratch = HERE / "异常核查"
        scratch.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=scratch)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.manifest = {}
        data_patch = patch.object(replay, "DATA", self.tmp)
        data_patch.start()
        self.addCleanup(data_patch.stop)
        self.make_batch(1)

    def write(self, k, filename, value):
        label = f"sol-first/{k}/{filename}"
        dest = self.tmp/label
        dest.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(value, ensure_ascii=False).encode()
        dest.write_bytes(raw)
        self.manifest[label] = hashlib.sha256(raw).hexdigest()
        return self.manifest[label]

    def make_batch(self, k):
        rows, fields, anonymous = [], {}, []
        for s in "ST":
            for arm in ARMS:
                code = f"{s}{k:02d}"
                raw = f"{code}/{arm}".encode()
                sha = hashlib.sha256(raw).hexdigest()
                token = hashlib.sha256(("first-sign-off|" + sha).encode()).hexdigest()[:10]
                rows.append(dict(code=code, key=arm, token=token, sha256=sha, steps=1,
                                 status="done", cost=dict(input=2, output=1, total=3, wall=1.25)))
                anonymous.append(dict(token=token, code=code, i=int(arm[-1]), status="done"))
                fields[token] = dict(eligible=True)
        self.rows = rows
        self.checked = dict(subjects=self.write(k, "index-private.json", rows),
                            anonymous=self.write(k, "anonymous.json", anonymous),
                            previous=self.manifest.get(f"sol-first/{k-1}/checked.json"),
                            fields=fields)
        self.write(k, "checked.json", self.checked)

    def test_tampered_index_and_corrupt_chain(self):
        self.rows[0]["cost"]["input"] = 999
        (self.tmp/"sol-first/1/index-private.json").write_text(json.dumps(self.rows))
        with self.assertRaises(ValueError):
            replay.batch_records(1, None, self.manifest)
        self.make_batch(1)
        self.make_batch(2)
        with self.assertRaises(ValueError):
            replay.batch_records(2, "unrelated", self.manifest)

    def test_field_stamp_cannot_reference_a_different_token(self):
        fields = self.checked["fields"]
        fields["unknown"] = fields.pop(self.rows[0]["token"])
        self.write(1, "checked.json", self.checked)
        with self.assertRaises(ValueError):
            replay.batch_records(1, None, self.manifest)

    def test_replay_never_reads_future_batches_and_keeps_original_output(self):
        with patch.object(replay, "check_scope", return_value=self.manifest):
            # Batch 2 does not even exist when this call succeeds.
            dest = self.tmp/"toy"
            replay.replay(1, dest)
            batch1 = dest/"批次1.json"
            original = batch1.read_bytes()
            self.make_batch(2)
            replay.replay(2, dest)
            self.assertEqual(original, batch1.read_bytes())
            self.assertEqual(json.loads((dest/"批次2.json").read_bytes())
                             ["state"]["all.fields"]["M"], 12)
            batch1.write_text("changed")
            with self.assertRaises(ValueError):
                replay.replay(2, dest)
            self.assertEqual(batch1.read_text(), "changed")

    def test_signed_index_must_have_all_and_only_expected_core_keys(self):
        self.rows[1]["key"] = "I0"
        self.checked["subjects"] = self.write(1, "index-private.json", self.rows)
        self.write(1, "checked.json", self.checked)
        with self.assertRaises(ValueError):
            replay.batch_records(1, None, self.manifest)

    def test_request_time_precision(self):
        self.assertEqual(replay.ticks(0.0003 + 0.0004), 7)
        with self.assertRaises(ValueError):
            replay.ticks(1.20005)


if __name__ == "__main__":
    unittest.main()
