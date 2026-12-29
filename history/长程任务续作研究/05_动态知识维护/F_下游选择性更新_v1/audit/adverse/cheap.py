"""Check whether a one-condition change to direct indexing is enough. No graph."""
from copy import deepcopy
from verify import check
from engine import Base, Direct, board, pin, pending, blank, feed, Graph, Compact, Replay

class Guarded(Direct):
    def step(self,e):
        self.last=blank()
        for k in e["scope"]:
            root=e["round"]+"/"+k
            old=self.state["board"].get(root)
            b=board(e,k,old)
            if old==b and e["type"]!="yank":
                continue
            l=pin(e,k,b,self.state["live"].get(k))
            q=pending(e,k,b,l,self.state["todo"].get(k))
            self.put("board",root,b)
            self.put("live",k,l)
            self.put("todo",k,q)
        return self.last

if __name__=="__main__":
    for name,part in check().items():
        for extended in (False,True) if name=="reaffirm_out" else (False,):
            mail=deepcopy(part["mail"])
            expected=deepcopy(part["expected"])
            if extended:
                # Avoid an unrealistic empty acceptance. One unrelated item is really accepted.
                mail[0]["top"]+="\nhttps://pypi.org/project/apache-airflow-providers-slack/3.0.0rc1/"
                expected["board"]["A/slack"]="READY"
            cases=list(feed(mail))
            print(name,"with second package" if extended else "minimal")
            for C in [Direct,Replay,Graph,Compact,Guarded]:
                model=C()
                for e in cases: patch=model.step(e)
                ok=model.state==expected
                assert ok == (C in (Graph,Compact,Guarded) and name!="if_only")
                print(C.__name__,ok,patch)
