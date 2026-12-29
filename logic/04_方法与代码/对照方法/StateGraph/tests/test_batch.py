"""No real cases, model replies or score generation."""
from copy import deepcopy
import pytest
from sg.batch import seal, verify, evaluate
from sg.inputs import digest

def demo():
    config=dict(method="fixture",source_sha256=digest(b"fictional"),
                configuration_sha256=digest(b"not-a-model"))
    plan=dict(config,case_ids=["a","b"],run_ids=["1","2"])
    predictions=[dict(config,case_id=c,run_id=r) for c in plan["case_ids"] for r in plan["run_ids"]]
    return plan,predictions

def test_complete_seal_rechecks_and_cannot_be_overwritten(tmp_path):
    path=tmp_path/"sealed"
    plan,rows=demo()
    checksum=seal(path,plan,rows)
    assert rows==verify(path,plan,checksum)
    with pytest.raises(FileExistsError): seal(path,plan,rows)
    with pytest.raises(ValueError,match="exact v5 case order"):
        evaluate(path,plan,checksum)
    with pytest.raises(ValueError,match="Mismatched plan"):
        verify(path,dict(plan,method="other"),checksum)
    with (path/"predictions.jsonl").open("ab") as f: f.write(b" ")
    with pytest.raises(ValueError,match="Predictions changed"):
        verify(path,plan,checksum)

def test_missing_whole_run_and_wrong_method(tmp_path):
    plan,rows=demo()
    for bad in (rows[::2],rows[:-1],rows+rows,
                [dict(rows[0],method="other")]+rows[1:],
                [dict(rows[0],gold_answer="oops")]+rows[1:],
                [dict(rows[0],failure="unavailable")]+rows[1:]):
        with pytest.raises(ValueError):
            seal(tmp_path/"refused",plan,bad)
    assert not (tmp_path/"refused").exists()
