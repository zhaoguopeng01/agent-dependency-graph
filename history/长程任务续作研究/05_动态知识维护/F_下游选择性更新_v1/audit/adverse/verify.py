"""Counterexamples on synthetic mail only. Never consult project archives or evaluation labels."""
from pathlib import Path
import json
import sys
from copy import deepcopy
from datetime import datetime, timedelta, timezone
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "code"))
from engine import METHODS, feed, blank

# All mail is fictional. A and B overlap in package but are separate votes.
a = "September 1, 2025"
b = "September 3, 2025"
def mail(uid,subject,text,thread=None):
    return dict(id=uid,subject=subject,top=text,thread=thread or uid,author="test-owner")
def uri(v):
    return f"https://pypi.org/project/apache-airflow-providers-amazon/{v}/"
def vote(r,day,v):
    return mail(r,"[VOTE] Airflow Providers prepared on "+day,uri(v+"rc1"))
def result(r,day,other=""):
    return mail("result"+r,"[RESULT][VOTE] Airflow Providers prepared on "+day,
                "Providers have been accepted. "+other)
def release(r,day,v):
    return mail("pub"+r,"[ANNOUNCE] Apache Airflow Providers prepared on "+day,uri(v))
initial = [vote("A",a,"1.0.0")]
newer = [vote("B",b,"2.0.0"),result("B",b),release("B",b,"2.0.0")]
start = [*initial,result("A",a),release("A",a,"1.0.0")]
out = mail("excl","Re: exclusion","amazon is excluded.","A")
# Clock order is the same as mail order. Messages can arrive after a newer vote.
tests = {
    "reaffirm_out":([*initial,out,*newer,result("A",a,"amazon is excluded.")],
                    dict(board={"A/amazon":"OUT","B/amazon":"LIVE"},live={"amazon":"B/2.0.0"},todo={})),
    "old_link_again":([*start,*newer,mail("fixA","Re: A","The correct link for this release is "+uri("1.0.0"),"pubA")],
                     dict(board={"A/amazon":"LIVE","B/amazon":"LIVE"},live={"amazon":"B/2.0.0"},todo={})),
    "if_only":([*initial,mail("cond","Re: timing","amazon will be excluded if this test fails.","A")],
               dict(board={"A/amazon":"DRAFT"},live={},todo={})),
}
def check():
    summary={}
    for name, (seq, expected) in tests.items():
        xs=deepcopy(seq)
        for i,x in enumerate(xs):
            x["ts"] = (datetime(2025,9,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat()
        events=list(feed(xs))
        assert len(events)==len(xs)
        resultset={}
        for m,cls in METHODS.items():
            model=cls()
            for e in events[:-1]:
                model.step(e)
            prior=deepcopy(model.state)
            patch=model.step(events[-1])
            if name in ("old_link_again","if_only"):
                assert prior==expected
            else:
                assert prior["board"]==expected["board"] and prior["live"]==expected["live"]
                assert prior["todo"]=={}
            resultset[m]=dict(ok=model.state==expected,final=model.state,last_patch=patch)
        summary[name]=dict(mail=xs,events=events,expected=expected,methods=resultset)
    return summary
if __name__ == "__main__":
    summary=check()
    for name,part in summary.items():
        print(name,part["events"][-1]["type"],part["events"][-1]["warnings"])
        for m,x in part["methods"].items():
            print(m,x["ok"],x["last_patch"])
    data=(json.dumps(summary,indent=2,sort_keys=True,ensure_ascii=False)+"\n").encode()
    path=HERE / "synthetic.json"
    if path.exists():
        assert path.read_bytes()==data
    else:
        path.write_bytes(data)
