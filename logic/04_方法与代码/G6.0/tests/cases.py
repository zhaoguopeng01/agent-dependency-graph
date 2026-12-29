"""Artificial examples only. Test doubles never inspect a benchmark label or query."""
from copy import deepcopy


def claim(name, text, *, kind="FACT", value="yes", scope="this instance"):
    return dict(id=name, quote=text, field=name + " field", value=value, scope=scope,
                use="current " + name, kind=kind, initial="CURRENT")


def link(p, q, *, basis="EXPLICIT", window=None, relation="DEPENDS_ON"):
    return dict(parent=p["id"], relation=relation, parent_quote=p["quote"],
                target_quote=q["quote"], justification="Necessary for this use.",
                basis=basis, window=window)


def binding(q, *routes, complete=True, weak=(), formula=None):
    return dict(target=q["id"], routes=list(routes), exhaustive=complete, weak=list(weak),
                formula=formula)


def formula(p, op, q, number):
    return dict(left=p["id"], op=op, right_node=None, constant=number, rule_quote=q["quote"])


def direct(c, update, action="RETRACT", window=None):
    return dict(target=c["id"], field=c["field"], action=action, window=window, support=None,
                new_number=None, old_quote=c["quote"],
                update_quote=update["text"], reason="The new observation changes this field.")


def review(c, update, finding, parents=(), change=None):
    return dict(target=c["id"], finding=finding, parents=list(parents), direct=change,
                old_quote=c["quote"], update_quote=update["text"], reason="Checked old and new evidence.")


def finding(c, result="CONFIRM", patch=None):
    return dict(target=c["id"], result=result, field=c["field"], old_quote=c["quote"],
                reason="Checked against the old documents only.", binding=patch)


def write(c, *bindings):
    return dict(claims=[c], context_reason=None, archive=[], bindings=list(bindings))


class Script:
    def __init__(self, claims, update="The supply is no longer available."):
        self.claims = claims
        self.history = [dict(id="h" + str(i), text=x["quote"]) for i, x in enumerate(claims)]
        self.update = {"id": "u", "text": update}
        self.writes = [write(x) for x in claims]
        self.changes, self.reviews, self.findings = [], [], []
        self.flat = {}

    def __call__(self, request):
        k, data = request["stage"], request["input"]
        if k in ("read", "write"):
            i = len(data["history"])
            if self.history[i] != data["incoming"]:
                raise ValueError("unrecognized fixture")
            obj = deepcopy(self.writes[i])
            if k == "read":
                del obj["bindings"]
            return obj
        if k == "forward":
            return {"changes": self.changes}
        if k == "reverse":
            return {"checks": self.reviews}
        if k == "check":
            return {"findings": self.findings}
        return {"decisions": self.flat[k]}

    def execute(self, method="g60", reverse=True):
        from g60 import run
        return run(method, "example", "r1", self.history, self.update, self, reverse=reverse)


def volume():
    a = claim("a", "Orchid crate capacity is 18 liters.", value="18")
    b = claim("b", "Orchid crate half volume is 9 liters, calculated from Orchid crate capacity divided by 2.",
              kind="VALUE", value="9")
    s = Script([a, b], "Orchid crate capacity has changed to 24 liters.")
    s.history[0]["id"], s.history[1]["id"], s.update["id"] = "initial", "derived", "update"
    edge = link(a, b, basis="CALCULATION", relation="DERIVED_FROM")
    s.writes[1] = write(b, binding(b, [edge], formula=formula(a, "/", b, "2")))
    s.changes = [direct(a, s.update, "REPLACE")]
    s.changes[0]["new_number"] = "24"
    s.reviews = [review(a, s.update, "LOST", change=s.changes[0]), review(b, s.update, "LOST", ["a"])]
    flat = [dict(target=c["id"], action=action, old_quote=c["quote"], update_quote=s.update["text"],
                 reason="The amount depends on capacity.") for c, action in [(a,"REPLACE"),(b,"RECOMPUTE")]]
    s.flat = {"whole": flat, "whole_review": deepcopy(flat)}
    return s


def chain(*, missing=False):
    a = claim("a", "The workshop has the red permit.")
    b = claim("b", "Press access depends on the red permit.")
    c = claim("c", "Trial operation requires press access.")
    d = claim("d", "The batch is scheduled only if the trial is possible.", kind="ACTION")
    s = Script([a,b,c,d], "The workshop's red permit is revoked.")
    s.changes = [direct(a, s.update)]
    s.reviews = [review(a, s.update, "LOST", change=s.changes[0])]
    for i, (p, q) in enumerate(zip(s.claims, s.claims[1:]), 1):
        edge = link(p, q, relation="AFFECTS_ACTION" if i == 3 else "DEPENDS_ON")
        relation = binding(q, [edge])
        if i != 2 or not missing:
            s.writes[i] = write(q, relation)
        else:
            s.findings.append(finding(q, "REBUILD", relation))
        s.reviews.append(review(q, s.update, "LOST", [p["id"]]))
    if missing:
        s.findings.append(finding(d))
    return s


def alternate(joint=False):
    a, b = claim("a", "Resource A is online."), claim("b", "Resource B is online.")
    c = claim("c", "Operation requires both A and B." if joint else "Either A or B can power operation.")
    s = Script([a, b, c], "Resource A failed.")
    s.changes = [direct(a, s.update)]
    x, y = link(a,c), link(b,c)
    s.writes[-1] = write(c, binding(c, [x, y]) if joint else binding(c, [x], [y]))
    s.reviews = [review(a, s.update, "LOST", change=s.changes[0]), review(b, s.update, "HOLDS"),
                 review(c, s.update, "LOST" if joint else "HOLDS", ["a","b"])]
    return s

