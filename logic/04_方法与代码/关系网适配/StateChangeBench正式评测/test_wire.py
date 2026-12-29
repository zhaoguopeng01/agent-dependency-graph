"""Transport checks with a fixed response tape only. No benchmark cases or service."""
from copy import deepcopy
import json

import pytest

import fixture
import g_adapter
import sg_adapter
import wire
from sg.inputs import digest, encode
from sg.replay import ver

G = "G5.5"
SG = "StateGraph"


@pytest.fixture(scope="module")
def messages():
    f = fixture.example()
    case = f.synthetic()
    captured = {G: [], SG: []}

    def wrap(method):
        def reader(packet, key):
            original = deepcopy(packet)
            payload = wire.format_request(method, packet, key)
            assert payload["schema"] is None and "JSON" in payload["developer"]
            assert case["query"] not in str(payload) and key not in str(payload)
            if method == SG:
                assert json.loads(payload["user"]) == packet["input"]
                assert payload["developer"].startswith(packet["system"])
                assert json.loads(payload["developer"].split("JSON Schema:\n")[-1]) == packet["schema"]
                obj = f.respond(packet)
                raw = dict(request_sha256=key, response=obj)
            else:
                assert json.loads(payload["user"]) == packet
                raw = fixture.read_fixture(packet, key)
                obj = {k: v for k, v in raw.items() if k != "request_sha256"}
            reply = wire.read_response(method, packet, key, json.dumps(obj))
            assert reply == raw and packet == original
            captured[method].append((packet, key))
            return reply
        return reader

    a = g_adapter.native(case, "wire", wrap(G), component=True)
    b = sg_adapter.native(case, "wire", wrap(SG))
    assert fixture.by_source(a["prediction"]) == fixture.by_source(b["prediction"])
    return captured


def test_synthetic_tape_has_only_prequery_roles(messages):
    assert [len(messages[k]) for k in (G, SG)] == [12, 10]
    assert {p["role"] for p, _ in messages[G]} == {"author", "action", "basis"}
    assert {p["stage"] for p, _ in messages[SG]} == {
        "extract", "candidates", "type", "verify", "revise", "support"
    }
    for packet, key in messages[G]:
        if packet["role"] == "basis":
            payload = wire.format_request(G, packet, key)
            assert "Capacity still stands." not in payload["user"]
            assert "start.drafts" not in payload["developer"]


def test_influence_schema_and_fixed_question():
    origin = {"stage": "influence", "input": {k: "placeholder" for k in
              wire._SG_FIELDS["influence"].split()}, "system": ver.INFLUENCE_SYSTEM,
              "schema": ver.INFLUENCE_SCHEMA}
    key = digest(encode(origin))
    p = dict(origin, request_sha256=key)
    assert json.loads(wire.format_request(SG, p, key)["user"]) == origin["input"]
    valid = dict(influence_present=False, influence_component="NONE", evidence_refs=[], reason="Unrelated.")
    assert wire.read_response(SG, p, key, json.dumps(valid))["response"] == valid
    with pytest.raises(ValueError):
        wire.read_response(SG, p, key, json.dumps(valid | dict(influence_component="VALUE")))


@pytest.mark.parametrize("method", (G, SG))
def test_no_remote_key_or_cross_request_replay(messages, method):
    p, key = messages[method][0]
    other = messages[method][1][1]
    with pytest.raises(ValueError):
        wire.format_request(method, p, other)
    with pytest.raises(ValueError):
        wire.read_response(method, p, other, "{}")
    for text in ('{"states":[],"states":[]}', '{"states":[],"request_sha256":"bad"}',
                 '{"read":[["changes"]],"request_sha256":"bad"}', 'null', '[]', 'NaN',
                 '{"bad": 1e999}', 'JSON\n{}', '{"bad":', 'not JSON', ''):
        with pytest.raises(ValueError):
            wire.read_response(method, p, key, text)


@pytest.mark.parametrize("method", (G, SG))
def test_no_annotations_even_if_rehashed(messages, method):
    packet, _ = messages[method][0]
    for field in ("query", "gold_status_after", "annotations", "depth_stratum", "answer", "api_key"):
        p = deepcopy(packet)
        if method == SG:
            del p["request_sha256"]
            p["input"][field] = "hidden"
            key = p["request_sha256"] = digest(encode(p))
        else:
            p["start"]["policy"][0][field] = "hidden"
            key = digest(encode(p))
        with pytest.raises(ValueError):
            wire.format_request(method, p, key)


def test_desk_scope(messages):
    author, ak = messages[G][0]
    action, rk = next((p, k) for p, k in messages[G] if p["role"] == "action")
    eid = next(iter(action["start"]["sources"]))
    valid = dict(read=[["range", eid, 1, 1], ["full", eid], ["segments", [[eid, 1, 1]]],
                       ["changes"], ["origins", ["d1"]], ["find", "capacity"]])
    assert wire.read_response(G, action, rk, json.dumps(valid))["read"] == valid["read"]
    for op in (["history", "work/claims-0001.md"], ["note", "d1"], ["item", "d1"],
               ["checked", "d1"], ["related", "d1"], ["start"], ["full", "unknown"],
               ["segments", [[eid, 0, 1]]], ["range", eid, True, 4], ["changes", 2], []):
        with pytest.raises(ValueError):
            wire.read_response(G, action, rk, json.dumps({"read": [op]}))
    for obj in (dict(read=[["changes"]], result={}), dict(read=[]),
                dict(result=dict(text="Claim.", uses=[]))):
        with pytest.raises(ValueError):
            wire.read_response(G, author, ak, json.dumps(obj))


def test_no_repair_or_coercion(messages):
    action, key = next((p, k) for p, k in messages[G] if p["role"] == "action")
    for changed in (dict(basis={"mode": "stable"}), dict(status="yes"), dict(id="not_present"),
                    dict(cite=["not_present"]), dict(reason="")):
        original = fixture.read_fixture(action | {"turns": [True]}, key)["result"][0]
        with pytest.raises(ValueError):
            wire.read_response(G, action, key, json.dumps(dict(result=[original | changed])))
    p, k = messages[SG][0]
    for text in ('{"states":"[]"}', '{"states":[{}]}', '{"result":{"states":[]}}'):
        with pytest.raises(ValueError):
            wire.read_response(SG, p, k, text)
