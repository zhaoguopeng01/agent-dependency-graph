"""Offline contract tests for the dated lookup service. Read only, no model or upstream execution."""
import concurrent.futures, hashlib, json, pathlib, re, sys, unittest, zipfile
from shelf3 import PREP,Shelf

class Check(unittest.TestCase):
    def test_01_isolation(self):
        for bad in ("T7","T0","T1/../T2","../T1","T1.zip","T1\n",None):
            with self.assertRaises(ValueError):
                Shelf(bad)

    def test_02_all_windows(self):
        last=None
        last_events=[]
        old=set()
        reports=json.loads((PREP/"checks"/"windows.json").read_text())
        for tag,report in reports.items():
            shelf=Shelf(tag)
            try:
                with self.subTest(tag=tag):
                    snap=shelf.snapshot()
                    self.assertEqual(shelf.previous,last)
                    for k in ("master","events","main_files","commits","archive_sha256"):
                        self.assertEqual(snap[k],report[k])
                    self.assertEqual(snap["file_bytes"],report["distinct_file_bytes"])
                    self.assertEqual(snap["blobs"],report["distinct_file_blobs"])
                    self.assertEqual(shelf.events[:len(last_events)],last_events)
                    self.assertTrue(old<=set(shelf.commits))
                    self.assertIn(shelf.current[:10],shelf.listing())
                    query=lambda q:list(shelf.operation(q))
                    self.assertEqual(len(query("files @")),snap["main_files"])
                    self.assertEqual(len(query("log *")),len(shelf.commits))
                    self.assertEqual(len(query("events all")),len(shelf.events))
                    self.assertTrue(all(e["created_at"]<=shelf.through for e in shelf.events))
                    topics=query("topic")
                    new=query("events new")
                    self.assertEqual([i for _,i,_ in new],[i for i,e in enumerate(shelf.events,1)
                        if e.get("number") and e["created_at"][:10]>shelf.since])
                    self.assertEqual(topics, query("read @/README.md")+(query("read prev/README.md") if last else [])+new)
                    self.assertLess(sum(len(k)+len(str(i))+len(r)+3 for k,i,r in topics),66000)
                    for sha in (shelf.current,last):
                        if sha:
                            text="\n".join(r for k,i,r in topics if k==sha[:10]+"/README.md")
                            oid=shelf.files[sha]["README.md"]
                            self.assertEqual(text,shelf.text[oid].removesuffix("\n"))
                    self.assertEqual(query("read @/README.md:1-2"),query("read "+shelf.current[:7]+":README.md#L1-L2"))
                    self.assertEqual(query("read @/README.md:1-2"),query("read "+shelf.current+"/README.md:1-2"))
                    self.assertEqual(query("diff @ @ README.md"),[])
                    self.assertTrue(query("outline @/README.md"))
                    self.assertTrue(query("grep @/README.md #"))
                    self.assertTrue(query("commit @"))
                    names=set(oid for sha,path,oid in shelf.entries("*"))
                    self.assertEqual(names,set(shelf.blobs))
                    self.assertTrue(all(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==k
                                            for k,b in shelf.blobs.items()))
                    sha,path,oid=next(it for it in shelf.entries("@") if shelf.text[it[2]] is None)
                    row,=query("bytes @/"+path+" 5")
                    self.assertTrue(row[2].endswith(shelf.blobs[oid][5:1029].hex()))
                    for ref in shelf.refs:
                        if ref["available"]:
                            self.assertTrue(query("read "+ref["commit"]+"/README.md")[0][0])
                        else:
                            self.assertFalse(any(k for k,i,r in query("read "+ref["commit"]+"/README.md")))
                    for later in list(reports.values())[int(tag[1:]):]:
                        self.assertFalse(any(k for k,i,r in query("read "+later["master"]+"/README.md")))
                    for cmd in ("read ../../准备清单.json","read /etc/passwd","read @/../../README.md",
                                "commit --all","bytes .git/HEAD","diff @ ../",
                                "event 999999","thread #99999","exec","topic; pwd"):
                        self.assertFalse(any(k for k,i,r in query(cmd)),cmd)
                    expected=query("events *")
                    self.assertEqual(len(expected),sum(bool(e.get("number")) for e in shelf.events))
                    n=expected[-1][1]
                    e=shelf.events[n-1]
                    rows=query("event "+str(n))
                    hdr=json.loads(rows[0][2])
                    self.assertEqual(hdr["number"],e["number"])
                    self.assertTrue(set(rows)<=set(query("thread #"+str(e["number"]))))
                    for rev in shelf.refs:
                        if rev.get("number"):
                            self.assertTrue(query("refs "+str(rev["number"])))
                    last_events=shelf.events
                    last=shelf.current
                    old=set(shelf.commits)
                    with concurrent.futures.ThreadPoolExecutor(2) as executor:
                        views=list(executor.map(query,("topic","topic")))
                    self.assertEqual(topics,views[0])
                    self.assertEqual(views[0],views[1])
                    print(tag,"objects",len(names),"commits",snap["commits"],"events",len(shelf.events),
                          "topic lines",len(topics),"OK",flush=True)
            finally:
                shelf.close()

if __name__=="__main__":
    unittest.main()
