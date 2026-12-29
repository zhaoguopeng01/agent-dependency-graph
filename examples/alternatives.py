"""Reproduce the joint-support fixture using the frozen G6.0 core. No model calls."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"logic/04_方法与代码/G6.0"))
from tests.cases import Script, claim, write, link, binding, direct, review, finding

a,b,c,d,q = items = [claim(k,"Resource "+k+" is available.") for k in "abcd"] + [
    claim("q","Workshop runs with A+B or with C+D.")]
s = Script(items, "Resource a has been withdrawn.")
s.writes[4] = write(q, binding(q, [link(a,q),link(b,q)], [link(c,q),link(d,q)]))
s.changes = [direct(a,s.update)]
s.reviews = [review(a,s.update,"LOST",change=s.changes[0])]
s.reviews.extend(review(x,s.update,"HOLDS") for x in (b,c,d))
s.reviews.append(review(q,s.update,"HOLDS",list("abcd")))
s.findings = [finding(q)]
g,e = s.execute(),s.execute("edge_cascade")
if g["history_sha256"] != e["history_sha256"]:
    raise ValueError("the two methods received different histories")
states = [obj["prediction"]["statuses"]["q"] for obj in (g,e)]
if states != ["CURRENT","UNCERTAIN"]:
    raise ValueError(states)
print("q = (a AND b) OR (c AND d). After withdrawing a, c AND d survives.")
print("G6.0 =",states[0],"| Edge control =",states[1],"| Scripted example only.")
