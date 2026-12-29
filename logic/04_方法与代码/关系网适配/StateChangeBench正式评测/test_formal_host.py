"""Formal admission and parity checks. No benchmark payloads, labels or model invocations."""
from copy import deepcopy
import json

import pytest

from common import G, digest, encode, g_stages
from fixture import example, read_fixture
import formal_host as fh
import g_adapter as ga


@pytest.fixture
def case():
    return example().synthetic()


def test_independent_registry_and_legacy_refusal():
    book = fh._registry()
    assert len(book["cases"]) == 50 and len(book["fixtures"]) == 1
    assert sum(len(c["stages"]) for c in book["cases"].values()) == 256
    assert all(set(row) == {"case_sha256", "query_sha256", "stages"}
               and all(set(s) == {"snapshot_sha256", "event_sha256"} for s in row["stages"])
               for row in book["cases"].values())
    legacy = G / "G5_5_运行纠偏_v1/cases.json"
    assert legacy.resolve() != fh.REGISTRY.resolve()
    assert digest(legacy.read_bytes()) == fh.LEGACY_SHA256
    assert fh.PROJECT not in json.loads(legacy.read_bytes())
    host = ga.frozen()
    for mode in ("advantage", "regression"):
        with pytest.raises(ValueError, match="unregistered task"):
            host.check_task(fh.PROJECT, mode)
    with pytest.raises(ValueError, match="unknown use"):
        host.check_task(fh.PROJECT, fh.MODE)


def test_original_host_parity_with_explicit_identity_boundary(case):
    legacy = ga.native(case, "same", read_fixture, component=True)
    formal = fh.native(case, "same", read_fixture, fixture=True)
    assert formal["fixture"] and formal["mode"] == "scb-rq3" and not formal["comparative"]
    assert formal["registry_sha256"] == fh.REGISTRY_SHA256 and formal["run_id"] == "same"
    assert formal["status_evaluation"] and not formal["transport"]
    assert all(formal[k] == v for k, v in legacy.items() if k not in {"mode", "stages"})
    assert len(legacy["stages"]) == len(formal["stages"]) == 3
    for old, new in zip(legacy["stages"], formal["stages"], strict=True):
        assert old["trace"]["project"] == "local-check" and old["trace"]["mode"] == "probe"
        assert new["trace"]["project"] == fh.PROJECT and new["trace"]["mode"] == fh.MODE
        assert {**old["trace"], "project":fh.PROJECT, "mode":fh.MODE} == new["trace"]
        assert all(new[k] == v for k, v in old.items() if k not in {"trace","seal"})
        assert not new["trace"]["authorizations"] and not new["trace"]["comparative"]
    assert digest((G / "G5_5_运行纠偏_v1/cases.json").read_bytes()) == fh.LEGACY_SHA256


def test_relabelled_inputs_rejected_before_first_callback(case):
    def forbidden(*args):
        pytest.fail("Reader reached before registration")
    for bad in (case, case | {"case_id":"SCB_001"}, case | {"case_id":"LOCAL_ALIAS"}):
        with pytest.raises(ValueError, match="Unregistered RQ3"):
            fh.native(bad, "r", forbidden)
    with pytest.raises(ValueError, match="Unregistered RQ3"):
        fh.native(case | {"case_id":"SCB_001"}, "r", forbidden, fixture=True)
    with pytest.raises(ValueError, match="Invalid evaluation scope"):
        fh.native(case, "r", forbidden, fixture=1)
    with pytest.raises(ValueError, match="Invalid run ID"):
        fh.native(case, " ", forbidden, fixture=True)
    with pytest.raises(ValueError, match="exact registered"):
        fh.preflight([case])


@pytest.mark.parametrize("field", ("history", "source", "query", "update", "extra"))
def test_fixture_is_exact_not_a_prefix_alias(case, field):
    if field == "history":
        case["history"].reverse()
    elif field == "source":
        case["history"][0]["id"] = "changed"
    elif field == "query":
        case["query"] += "?"
    elif field == "update":
        case["new_observation"]["text"] += " "
    else:
        case["gold"] = {}
    with pytest.raises(ValueError):
        fh.native(case, "r", lambda *_: pytest.fail("Unregistered content"), fixture=True)


def test_changed_stage_and_scope_rejected(case):
    fh._release()
    selection = fh._selection(case, "first", True)
    f = next(g_stages(case))
    fh._bind(case, f, selection)
    for bad in (f | {"files":{f["delta"]:"changed"}}, f | {"update":True},
                f | {"ids":{f["delta"]:"wrong"}}, f | {"t":0}):
        with pytest.raises(ValueError):
            fh._bind(case, bad, selection)
    for override in ({"mode":"advantage"}, {"comparative":True}, {"profile":"gcn"},
                     {"registry_sha256":fh.LEGACY_SHA256}):
        with pytest.raises(ValueError):
            fh._bind(case, f, selection | override)


def test_receipt_identity_and_native_integrity(case, tmp_path):
    selection = fh._selection(case, "first", True)
    first, second, third = list(g_stages(case))
    _, prev, dest, _ = fh._stage(tmp_path.resolve(), case, first, selection, None, read_fixture, [], [])
    assert prev["native"]["registry"] == fh.LEGACY_SHA256
    assert prev["selection"]["registry_sha256"] == fh.REGISTRY_SHA256

    def rejected(sel, frame, checkpoint):
        with pytest.raises(ValueError):
            fh._stage(tmp_path.resolve(), case, frame, sel, checkpoint,
                      lambda *_:pytest.fail("Foreign checkpoint consumed"), [dest], [])

    rejected(fh._selection(case, "other", True), second, prev)
    rejected(selection, second, None)
    rejected(selection, first, prev)
    rejected(selection, third, prev)
    rejected(selection, second, prev | {"checksum":"0"*64})
    # Rehashing the outer envelope cannot fix a broken native checkpoint.
    corrupt = deepcopy(prev)
    corrupt.pop("checksum")
    corrupt["native"]["trace"] = "0"*64
    corrupt["checksum"] = digest(encode(corrupt))
    rejected(selection, second, corrupt)


def test_only_current_visible_desk_data(case):
    def reader(packet, key):
        assert key == digest(encode(packet))
        raw = json.dumps(packet)
        for denied in ("registry_sha256", "case_sha256", "old_states", "root_revisions",
                       "gold_", "run_id", case["query"], "SCB_001"):
            assert denied not in raw
        if packet["step"] < 3:
            assert case["new_observation"]["text"] not in raw
        return read_fixture(packet, key)

    result = fh.native(case, "context", reader, fixture=True)
    assert all(s["trace"]["authorizations"] == 0 for s in result["stages"])
    assert {r["role"] for r in result["transcript_hashes"]} == {"action", "basis", "author"}


def test_rejected_semantic_exchange_is_preserved_as_failure(case):
    def broken(packet, key):
        reply = read_fixture(packet, key)
        if packet["role"] == "basis" and "result" in reply:
            reply["result"] = {}
        return reply

    with pytest.raises(ValueError, match="missing independent basis"):
        fh.native(case, "broken", broken, fixture=True)
