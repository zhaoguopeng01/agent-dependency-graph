"""Per-session simulation only. No endpoint, key, external ledger or retry path."""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
import re
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
from tempfile import TemporaryFile
from threading import Lock

from . import _legacy as old

HERE = Path(__file__).resolve().parent
WIRE_MAX = 4_000_000
ATTEMPTS = 21
CURRENCY = "simulated_nanoUSD"


class Blocked(RuntimeError):
    """Only stable codes cross the controller boundary."""


def check(condition, code):
    if not condition:
        raise Blocked(code)


def require_mode():
    # In particular, preserve the assertions inside the frozen bridge.
    check(__debug__ and sys.flags.isolated and sys.dont_write_bytecode, "isolated_python_required")


def wire_limit(n):
    check(type(n) is int and 0 < n <= WIRE_MAX, "transport_bytes")


def available(arm, totals):
    """Return the tightest allowance, in nanodollars, before the next reservation."""
    check(arm in ("A", "D") and totals["unresolved"] == 0, "pending")
    paid = totals["arms"]
    check(set(paid) == {"A", "D"} and totals["total"] == sum(paid.values()), "aggregate")
    for a in ("A", "D"):
        check(type(paid[a]) is int and 0 <= paid[a] <= old.BALANCE
              and old.EXPECTED[a] + paid[a] <= old.ARM, "arm_balance")
    return min(old.BALANCE - paid[arm],
               old.ARM - old.EXPECTED[arm] - paid[arm],
               old.CAP - sum(old.EXPECTED.values()) - totals["total"])


@dataclass(frozen=True)
class Context:
    wire_sha: str
    input_tokens: int
    window_tokens: int


def context_gate(report, sha):
    check(type(report) is Context and report.wire_sha == sha, "context_unverified")
    check(all(type(n) is int and n > 0 for n in (report.input_tokens, report.window_tokens)),
          "context_unverified")
    check(report.input_tokens + old.MAX_OUT <= report.window_tokens, "context_length")


class _Fixture:
    """The only endpoint. Its token counts are scripted as in the previous fixture.

    No claim is made about a vendor tokenizer or a deployed model's window.
    Neither the window nor the input count is accepted from a request.
    """
    def context(self, buf):
        return Context(old.hashb(buf), 10_000, 262_144)

    def receive(self, buf, reservation, report):
        observed_sha = old.hashb(buf)
        check(observed_sha == reservation["sha"] == report.wire_sha
              and len(buf) == reservation["bytes"], "delivery_integrity")
        body = json.loads(buf)
        check(body["stream"] is False and body["store"] is False
              and body["model"] == old.MODEL and body["max_output_tokens"] == old.MAX_OUT
              and body["service_tier"] == "default" and body["reasoning"] == {"effort": "medium"}
              and all(t["type"] in ("function", "namespace") for t in body["tools"]),
              "receiver_profile")
        return dict(id=f"simulated_{reservation['id']}", wire_sha=observed_sha,
                    model=old.MODEL, service_tier="default", status="completed",
                    usage=dict(input_tokens=report.input_tokens, output_tokens=120,
                               total_tokens=report.input_tokens + 120,
                               input_tokens_details=dict(cached_tokens=2_000),
                               output_tokens_details=dict(reasoning_tokens=50)),
                    output=[dict(type="message", role="assistant", content=[])])


def validate_usage(usage, maximum):
    """Keep only numeric usage fields. Never journal untrusted response content."""
    n = usage["input_tokens"]
    o = usage["output_tokens"]
    t = usage["total_tokens"]
    cached = usage["input_tokens_details"]["cached_tokens"]
    reasoning = usage["output_tokens_details"]["reasoning_tokens"]
    check(all(type(z) is int for z in (n, o, t, cached, reasoning))
          and 0 <= cached <= n and 0 <= reasoning <= o <= old.MAX_OUT and n + o == t,
          "meter_invalid")
    clean = dict(input_tokens=n, output_tokens=o, total_tokens=t,
                 input_tokens_details=dict(cached_tokens=cached),
                 output_tokens_details=dict(reasoning_tokens=reasoning))
    cost = old.charge(clean)
    check(cost <= maximum, "reservation_exceeded")
    return clean, cost


def _guard_output(arm, buf, items, past_ids):
    # Reuse the old tool checks on inert paths. Never schedule or execute a tool.
    home = Path("/private/tmp/g52_offline/isolated/ch")
    client = SimpleNamespace(d=arm == "D", b=SimpleNamespace(home=home, work=home.parent / "work"),
                             dynamic_names={"read_public", "submit_revision", "g_evidence"})
    check(type(items) is list and items, "output_guard")
    obj = json.loads(buf)
    seen = {item["call_id"] for item in obj["input"]
            if item.get("type") in ("function_call", "function_call_output")} | past_ids
    issued = set()
    submitting = False
    for item in items:
        if item.get("type") != "function_call":
            continue
        cid = item.get("call_id")
        check(type(cid) is str and re.fullmatch(r"call_[A-Za-z0-9_-]{5,100}", cid)
              and cid not in seen, "output_guard")
        seen.add(cid)
        issued.add(cid)
        submitting |= item.get("name") == "submit_revision"
        if item.get("name") == "exec_command":
            args = json.loads(item["arguments"])
            check(not args.get("tty") and args.get("cmd"), "output_guard")
    check(not submitting or len(issued) == 1, "output_guard")
    controls = {}
    old.safe_operations(client, items, obj, controls)
    check(not controls.get("expect_native_rejection")
          and not controls.get("parallel_submissions"), "output_guard")
    return issued


def _integrity_error(original, row, stamp):
    """Compare caller-owned objects to the private pre-delivery snapshot."""
    try:
        if old.digest(original) != stamp["raw_hash"]:
            return "request_changed"
    except Exception:
        return "request_changed"
    try:
        expected = {k: v for k, v in stamp.items() if k != "forward"}
        if old.digest(row) != old.digest(expected):
            return "witness_changed"
    except Exception:
        return "witness_changed"
    return None


class SimulationLedger:
    """Unlinked private file shared by the two arms for this fixture only."""
    def __init__(self):
        require_mode()
        self._lock = Lock()
        self._book = TemporaryFile("w+b", dir=os.environ["TMPDIR"])
        self._fixture = _Fixture()
        self._profiles = {}
        self._returned_ids = {"A": set(), "D": set()}
        # Conservative mirror. A reservation counts before persistence is attempted.
        # A finish cannot release that reservation until its fsync succeeds.
        self._records = []
        self._fault = None
        self._unconfirmed_charge = None

    def close(self):
        with self._lock:
            self._book.close()

    @contextmanager
    def _exclusive(self):
        with self._lock:
            f = self._book
            check(not f.closed, "closed")
            if self._fault:
                # Never interpret bytes left by a failed write as a successful finish.
                yield self._records
                return
            try:
                s = os.fstat(f.fileno())
                check(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and s.st_nlink == 0
                      and not (s.st_mode & 0o077), "ledger_permissions")
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            except BaseException:
                self._fault = "ledger_access"
                raise
            try:
                try:
                    f.seek(0)
                    check([json.loads(line) for line in f] == self._records, "ledger_integrity")
                except BaseException:
                    self._fault = "ledger_read"
                    raise
                try:
                    yield self._records
                except BaseException:
                    if not self._fault and self._records and self._records[-1]["event"] == "reserve":
                        self._fault = "interrupted"
                    raise
            finally:
                try:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                except BaseException:
                    self._fault = self._fault or "ledger_unlock"
                    raise

    def _append(self, **fields):
        f = self._book
        entry = dict(simulated=True, unit=CURRENCY, **fields)
        finishing = entry["event"] == "finish"
        if not finishing:
            self._records.append(entry)
        try:
            data = old.js(entry).encode() + b"\n"
            f.seek(0, os.SEEK_END)
            check(f.write(data) == len(data), "short_write")
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            self._fault = "storage_" + entry["event"]
            raise
        if finishing:
            self._records.append(entry)
            self._unconfirmed_charge = None
            if entry.get("error"):
                self._fault = entry["error"]

    def snapshot(self):
        with self._exclusive() as records:
            totals = old.tally(records)
            return dict(simulated=True, unit=CURRENCY, **totals,
                        halted=bool(self._fault or totals["unresolved"]),
                        fault=self._fault, observed_unconfirmed_nanoUSD=self._unconfirmed_charge)

    def settle(self, arm, index, buf, *, original, row, stamp):
        """Validate, reserve, deliver immutable bytes once, meter, then return output."""
        wire_limit(len(buf))
        check(type(buf) is bytes and arm in ("A", "D") and type(index) is int
              and 0 <= index < ATTEMPTS, "attempt_limit")
        sha = old.hashb(buf)
        maximum = old.amount(buf)
        profile = stamp["request"]["tool_hash"]
        check(sha == stamp["forward"]["wire_sha"], "delivery_integrity")
        with self._exclusive() as records:
            previous = [r for r in records if r["event"] == "reserve" and r["arm"] == arm]
            check(not any(r["index"] == index or r["sha"] == sha for r in previous), "duplicate")
            check(index == len(previous) < ATTEMPTS, "attempt_sequence")
            check(self._profiles.get(arm, profile) == profile, "profile_changed")
            totals = old.tally(records)
            remaining = available(arm, totals)
            check(not self._fault and not any(r.get("error") for r in records), "halted")
            check(maximum <= remaining, "budget_gate")
            report = self._fixture.context(buf)
            context_gate(report, sha)
            check(report.input_tokens <= len(buf) + 32768, "context_over_reservation")
            changed = _integrity_error(original, row, stamp)
            check(changed is None, changed)
            base = dict(id=totals["attempts"] + 1, arm=arm, index=index)
            reservation = dict(**base, bytes=len(buf), max=maximum, sha=sha)
            self._append(event="reserve", **reservation)
            self._profiles[arm] = profile
            # A missing finish, unknown charge, or failed response blocks the next call.
            try:
                response = self._fixture.receive(buf, reservation.copy(), report)
                if response.get("failure") == "context_length" and not response.get("usage"):
                    raise Blocked("context_rejected")
                usage, cost = validate_usage(response["usage"], maximum)
                self._unconfirmed_charge = cost
            except Exception as exc:
                reason = str(exc) if type(exc) is Blocked and str(exc) in (
                    "meter_invalid", "reservation_exceeded", "context_rejected",
                    "delivery_integrity", "receiver_profile") else "unknown_charge"
                self._append(event="finish", **base, charge=None, error=reason)
                raise Blocked(reason) from None
            valid = (response.get("id") == f"simulated_{base['id']}"
                     and response.get("wire_sha") == sha and response.get("model") == old.MODEL
                     and response.get("service_tier") == "default"
                     and response.get("status") == "completed" and not response.get("failure")
                     and usage["input_tokens"] == report.input_tokens)
            error = None if valid else "response_profile"
            if valid:
                try:
                    issued = _guard_output(arm, buf, response.get("output"), self._returned_ids[arm])
                except Exception:
                    error = "output_guard"
            # Final integrity checks belong to the same locked settlement. A valid
            # meter is charged once even if the caller changed either object.
            error = error or _integrity_error(original, row, stamp)
            self._append(event="finish", **base, usage=usage, charge=cost, error=error)
            check(error is None, error)
            self._returned_ids[arm].update(issued)
            row["forward"] = stamp["forward"]
            return dict(simulated=True, simulation_id=base["id"], arm=arm, index=index,
                         bytes=len(buf), wire_sha=response["wire_sha"],
                         reserved_nanoUSD=maximum, charge_nanoUSD=cost,
                         available_before_nanoUSD=remaining, context_mode="scripted",
                         input_tokens=report.input_tokens, window_tokens=report.window_tokens,
                         max_output_tokens=old.MAX_OUT)
