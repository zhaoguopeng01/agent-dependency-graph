"""Exercise transport denial, isolation, accounting and paired receipts without an API key."""
import sys
from copy import deepcopy
import json
from pathlib import Path
import httpx
import pytest
import provider as api
import credentials
import evaluation as ev
import synthetic
import fixture
from sg.inputs import digest, encode
from sg.replay import replay

def test_snapshot_cap_and_mode():
    p=next(replay(fixture.example().synthetic()))
    body=api.payload("StateGraph",p,p["request_sha256"])
    assert body["model"]=="gpt-5.2-2025-12-11" and body["reasoning"]=={"effort":"none"}
    assert body["store"] is False and body["service_tier"]=="default"
    assert body["text"]=={"format":{"type":"json_object"}} and body["max_output_tokens"]==8192
    assert not set(body)&{"previous_response_id","tools","conversation","background","metadata","stream"}

def attempt(mock,events,limit=1000000000):
    p=next(replay(fixture.example().synthetic()))
    with api.session(mock=mock) as client:
        reader=api.Reader(client,"StateGraph",limit_nusd=limit,limit_calls=1,emit=events.append)
        return reader(p,p["request_sha256"])

@pytest.mark.parametrize("what",["effort","missing","snapshot","store","partial","refused","usage","tier","malformed","tokens"])
def test_fail_closed_no_semantic_repair(what):
    events=[]
    def mock(req):
        raw=synthetic.response('{"states":[]}')
        if what=="effort":raw["reasoning"]["effort"]="high"
        if what=="missing":del raw["reasoning"]
        if what=="snapshot":raw["model"]="gpt-5.2"
        if what=="store":raw["store"]=True
        if what=="partial":raw["status"]="incomplete"
        if what=="refused":raw["output"][0]["content"][0]["type"]="refusal"
        if what=="usage":del raw["usage"]
        if what=="tier":raw["service_tier"]="priority"
        if what=="malformed":raw["output"][0]["content"][0]["text"]="no JSON"
        if what=="tokens":raw["usage"]["output_tokens_details"]["reasoning_tokens"]=1
        return httpx.Response(200,json=raw)
    with pytest.raises(api.ProtocolFailure):attempt(mock,events)
    assert sum(e["event"]=="transport" for e in events)==1

@pytest.mark.parametrize("status",[302,401,403,500,429,0])
def test_no_redirect_secret_output_or_unconfirmed_retry(monkeypatch,status):
    events=[]
    monkeypatch.setattr(api,"sleep",lambda *_:None)
    def mock(req):
        assert req.url.host=="api.openai.com"
        if not status:raise httpx.ReadTimeout("private-message")
        return httpx.Response(status,headers={"location":"https://example.invalid"},
                              json={"error":"private-message"})
    with pytest.raises(api.ProtocolFailure) as err:attempt(mock,events)
    assert sum(e["event"]=="transport" for e in events)==(3 if status==429 else 1)
    assert all(w not in str(events)+str(err.value) for w in ("offline-placeholder","private-message"))

def test_refuse_before_transport():
    records=[]
    with pytest.raises(api.ProtocolFailure):attempt(lambda *_:pytest.fail("network"),records,1)
    assert [x["event"] for x in records]==["blocked_budget"]

def test_metadata_only_uses_get():
    def mock(req):
        assert req.method=="GET" and str(req.url)==api.ORIGIN+"/v1/models/"+api.MODEL
        return httpx.Response(200,json={"id":api.MODEL,"object":"model"})
    with api.session(mock=mock) as client:assert api.access(client)["inference_requests"]==0

def test_keychain_structure_without_access():
    key=credentials.Keychain()
    for text in ("","invalid","sk-"+"x"*18+"\n"):
        with pytest.raises(ValueError):credentials.valid(text)
    key.add=key.find=lambda *_:pytest.fail("Keychain access during offline check")
    assert "kSecReturnData" in key._call(prepare_only=True)
    assert "kSecValueData" in key._call("sk-"+"x"*18,prepare_only=True)

def test_offline_guards():
    with pytest.raises(PermissionError):sys.audit("socket.connect",None,None)
    with pytest.raises(PermissionError):sys.audit("open",str(ev.SOURCE),"r",0)
    with pytest.raises(PermissionError):sys.audit("open",str(ev.ROOT/"03_题库与标注/答案与解析/x"),"r",0)

def test_complete_wire_pair(monkeypatch):
    monkeypatch.setattr(credentials.Keychain,"load",lambda *_:pytest.fail("Unexpected key request"))
    s=synthetic.integration()
    assert [r["mock_messages"] for r in s["cross_over"]]==[12,10,10,12]
    assert s["same_counts"] and not s["network_requests"]

def test_sealed_ledger_scope_and_reconciliation(tmp_path):
    c,mock,_,_=synthetic.callbacks()
    folder=tmp_path.resolve()/"batch"
    job=ev.plan([c],1,100,64,fixture=True)
    pin=ev.execute(folder,[c],job,mock=mock)
    _,seal=ev.verify(folder,pin,synthetic=True)
    assert seal["approved_plan_sha256"]==digest(encode(job))
    with pytest.raises(ValueError):ev.score(folder,pin)
    with pytest.raises(FileExistsError):ev.execute(folder,[c],job,mock=mock)
    # New receipt hashes do not make inconsistent internal logs valid.
    path=folder/"seal.json"
    for key,val in [("method","other"),("list_nusd",1),("calls",0)]:
        bad=deepcopy(seal)
        bad["accounting"][0][key]=val
        path.write_bytes(encode(bad))
        with pytest.raises(ValueError):ev.verify(folder,digest(path.read_bytes()),synthetic=True)
    path.write_bytes(encode(seal)+b"\n")
    log=folder/next(iter(seal["ledger_sha256"]))
    assert b"offline-placeholder" not in log.read_bytes()
    log.write_bytes(log.read_bytes()+b" ")
    with pytest.raises(ValueError):ev.verify(folder,pin,synthetic=True)

def test_failed_call_has_evidence_but_no_pair(tmp_path):
    c=fixture.example().synthetic()
    folder=tmp_path.resolve()/"blocked"
    job=ev.plan([c],1,1,64,fixture=True)
    with pytest.raises(api.ProtocolFailure):ev.execute(folder,[c],job,mock=lambda _:pytest.fail("network"))
    assert (folder/"failure.json").is_file() and not (folder/"seal.json").exists()
    assert json.loads((folder/"failure.json").read_bytes())["scores"] is None

def test_reject_mixed_settings_and_transport(tmp_path):
    c=fixture.example().synthetic()
    job=ev.plan([c],1,100,60,fixture=True)
    folder=tmp_path.resolve()/"mixed"
    with pytest.raises(ValueError):ev.execute(folder,[c],job)
    job["protocol"]["model"]["reasoning_effort"]="high"
    with pytest.raises(ValueError):ev.execute(folder,[c],job,mock=lambda _:pytest.fail("network"))
    assert not folder.exists()
