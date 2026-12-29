"""Development regression and negative controls. No judge or transport calls."""
import unittest
from copy import deepcopy
from query9 import Delivery9, _informative
from retrieval_s import Desk, tokens, stage, history, tag, read, sources, P


def row(key, sid, text="value 5.40", state="valid", ns=(1,)):
    return dict(key=key, text=text, scope="daily", pins={sid:list(ns)}, state=state,
                use="take action", evidence=[sid + ":1"], time="2024-01-01")


def make_desk(hist=None, task="更新记录"):
    docs = [dict(id=str(i), title="data " + str(i), utc=f"2024-01-0{j}T12:00:00Z",
                 body=f"raw {i} value 5.40\n\n----\nother line")
            for j, i in enumerate(range(10001, 10005), 1)]
    return Desk(3, docs, ["10004"], "2024-01-04", hist or {}, task)


class TestQuery9(unittest.TestCase):
    def setUp(self):
        self.d = Delivery9()
        self.tab = {k: row(k, str(i)) for i,k in enumerate(("A", "B", "C", "D"), 10001)}
        self.z = make_desk()
        self.rules = {"C":[["A","B"],["D"]]}

    def test_scope_and_followup(self):
        self.d.enable(self.z, self.tab, self.rules, {"C"})
        a = self.z.s.run(["ASK A"])
        c = self.z.s.run(["ASK C"])
        self.assertNotEqual(a,c)
        self.assertNotIn('["B",',a)
        self.assertIn('[["A","B"],["D"]]',c)
        self.assertIn("raw 10001", self.z.s.run(["READ 10001"]))
        self.assertIn("raw 10004", self.z.s.run(["READ 10004"]))
        narrow=self.d.lookup(self.z,self.tab,self.rules,{"C"},"C")
        self.assertEqual(set(narrow["keys"]),set(self.tab))
        self.assertEqual(narrow["missing"],[])

    def test_two_origins_give_same_readout_when_no_dependencies(self):
        tab = deepcopy(self.tab)
        v = self.d.query(self.z, tab, {}, ["A"], self.z.words)
        u = self.d.query(self.z, tab, {}, ["A"], self.z.words,
                         resolve=lambda k,p:dict(state="valid", use=tab[k]["use"], hit=False))
        self.assertEqual(v, u)
        self.assertTrue(set(v["shown"]) & self.z.now)

    def test_no_partial_authority(self):
        d = self.d.lookup(self.z, self.tab, {"A":[["B","Q"]]}, [], "A")
        self.assertIn("Q",d["missing"])
        self.assertIn('["A","pending"',d["packet"])
        self.assertIn("未附前提 1 项",d["packet"])
        tab = deepcopy(self.tab)
        tab["A"].update(state="revoked")
        revoked = self.d.lookup(self.z, tab, {}, [], "A")
        self.assertIn('"revoked"',revoked["packet"])
        self.assertNotIn("take action",revoked["packet"])
        with self.assertRaises(ValueError):
            self.d.lookup(self.z,tab,{},[],"A",resolve=lambda k,p:dict(state="valid"))

    def test_future_and_mutation_rejected(self):
        tab = deepcopy(self.tab)
        tab["A"]["time"] = "2025-01-01"
        with self.assertRaises(ValueError):
            self.d.lookup(self.z,tab,{},[],"A")
        with self.assertRaises(ValueError):
            self.d.lookup(make_desk({"T3":{"record.md":"future"}}),self.tab,{},[],"A")
        self.d.bind("T1",{"record.md":"A"},self.tab)
        with self.assertRaises(ValueError):
            self.d.bind("T1",{"record.md":"altered"},self.tab)
        with self.assertRaises(ValueError):
            self.d.lookup(make_desk({"T1":{"record.md":"altered"}}),self.tab,{},[],"A")
        with self.assertRaises(ValueError):
            self.d.lookup(self.z,self.tab,{},[],"A",
                resolve=lambda k,p:dict(state="valid",proof=[dict(versions={"10001":"changed"})]))
        tab = deepcopy(self.tab)
        tab["A"]["pins"]={"10001":[0]}
        with self.assertRaises(ValueError):
            self.d.lookup(self.z,tab,{},[],"A")

    def test_multiversion_pointer_and_private_notes(self):
        hist = {"T1":{"record.md":"A daily value 5.40 [10001]"},
                "T2":{"record.md":"A see 10001","notes.md":"A daily value 5.40 [10001]"}}
        for t, files in hist.items():
            self.d.bind(t, files, self.tab)
        z=make_desk(hist)
        v=self.d.query(z,self.tab,{},["A"],"A")
        self.assertIn("T1/record.md#1",v["history"])
        self.assertEqual(v["coverage"]["A"],"引用")
        self.assertIn("A",v["lost_cues"])
        self.assertIn("raw 10001",v["packet"])
        self.assertIn(hist["T2"]["record.md"],v["packet"])
        self.assertNotIn("T1/record.md#1", self.d.query(self.z,self.tab,{},["A"],"A")["history"])

    def test_budget_and_cache_accounting(self):
        many = {str(i):row(str(i),"10001",text="many "*100) for i in range(90)}
        for lim in (128, 256, 512, 1024, 4096, 16384):
            seen=[]
            def res(k,p):
                seen.append(k)
                return dict(state="valid", use=many[k]["use"],hit=True)
            v=self.d.query(self.z,many,{},many,self.z.words,limit=lim,resolve=res)
            self.assertEqual(v["keys"],seen)
            self.assertEqual(v["hits"],seen)
            self.assertLessEqual(tokens(v["packet"]),lim)
            self.assertLess(len(seen),len(many))
            for k in seen:
                self.assertIn(many[k]["text"].strip(),v["packet"])

    def test_empty_change_recovery(self):
        v=self.d.query(self.z,self.tab,{},[],self.z.words)
        self.assertEqual(v["keys"],[])
        self.assertTrue(v["archive_fallback"])
        self.assertIn("raw 10004",v["packet"])
        self.assertIn("未登记变更",v["packet"])

    def test_six_visible_prefixes(self):
        task=read(P/"archive/brief.json")["task"]
        for t in range(1,7):
            s=read(stage(t)/"G"/"state.json")
            z=Desk(t,*sources(t),history(t,"G"),task)
            v=self.d.query(z,s["table"],s["rules"],s["changes"],task)
            self.assertLessEqual(tokens(v["packet"]),16384)
            for sid,ns in v["shown"].items():
                lines=z.db[sid]["body"].splitlines()
                seq=ns if ns is not None else range(1,len(lines)+1)
                self.assertTrue(any(_informative(lines[n-1]) for n in seq))
                for n in seq:
                    self.assertIn(f"{n}|{lines[n-1]}",v["packet"])
            if t==6:
                self.assertIn("T4/record.md#7",v["history"])
                for marker in ("21.08","22.56","21.01","21.4","0.0658"):
                    self.assertIn(marker,v["packet"])
                for sid,ns in (("36328",[12,13,14,15]),("36402",[9,13,14,15,16])):
                    self.assertTrue(v["shown"][sid] is None or set(ns) <= set(v["shown"][sid]))
                item=self.d.lookup(z,s["table"],s["rules"],s["changes"],"AT2024hfr")
                self.assertIn('"revoked"',item["packet"])
                self.assertIn("T4/record.md#7",item["history"])
            self.d.bind(tag(t),history(t+1,"G")[tag(t)],s["table"])


if __name__=="__main__":
    unittest.main()
