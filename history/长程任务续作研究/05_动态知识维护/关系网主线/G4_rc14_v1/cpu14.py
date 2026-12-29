"""Descriptive local costs only; no inference or user sessions."""
from local14 import *
from network14 import Network14
import real14 as r
from time import process_time_ns
from statistics import median
def run(repeats=9):
    docs,prior,edits,outputs,info=r.replay()
    from writer_s import apply_edits
    def bare():
        out,err=apply_edits(prior,edits)
        require(not err and out==outputs,'old layout')
    def index():
        n=Network14()
        for s,b in docs.items():n.file(s,b)
        for k,text in prior.items():n.file('T5/'+k,text)
        return n
    base=index().checkpoint()
    def tracked(n):
        for edit in edits:
            key=edit['file']
            n.record_edit(key,edit,base='T5/'+key,seen=info['seen'])
            require(n._body14(key)==outputs[key],'capture')
        return n
    obj=tracked(index());snap=obj.checkpoint()
    def timed(f):
        start=process_time_ns();f();return (process_time_ns()-start)/1000000
    prices=[]
    for _ in range(repeats):
        n=Network14.restore(base)
        prices.append(dict(edit_only=timed(bare),source_index=timed(index),edit_and_capture=timed(lambda:tracked(n)),
                trace=timed(lambda:obj.source_changes(['36402'])),cross_file=timed(obj.cross_references),
                restore=timed(lambda:Network14.restore(snap))))
    return dict(repeats=repeats,raw=prices,median_ms={m:median([row[m] for row in prices]) for m in prices[0]},
                source_snapshot_bytes=len(fmt(base).encode()),with_documents_bytes=len(fmt(snap).encode()),
                note='Local CPU only: archived edits, same document bytes. No delivery, reviewer, model or new run.')
if __name__=='__main__':
    result=run();print(result['median_ms'],result['source_snapshot_bytes'],result['with_documents_bytes'])
    write(HERE14/'cpu_result.json',result)
