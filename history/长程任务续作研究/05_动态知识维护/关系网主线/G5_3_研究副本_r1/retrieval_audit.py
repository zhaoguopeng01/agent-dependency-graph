"""Retrospective diagnostic only. No edits to locks or predictions, no thresholds tuned.
One nearest historical source per draft; one nearest draft per changed old source.
"""
import sys,json,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay import HERE,V4,canonical,write,require
from common.util import enforce
enforce()
from common.encoder import Encoder,dot
from collections import Counter

def main():
    enc=Encoder()
    report={}
    for key,sub,protocol in [('a','independent','evidence/first.json'),('b','independent_b','second/pred_b.json')]:
        root=HERE/sub
        data=json.loads((root/'stream.json').read_bytes())
        texts=sorted({v for case in data for src in (case['sources'],case['drafts']) for v in src.values()})
        vec=dict(zip(texts,enc.encode(texts),strict=True))
        signals={}
        for row in data:
            old=row['sources'];drafts=row['drafts'];diff=row['changes']
            require(len(diff)==1 and diff.keys()<=old.keys(),'not a revision')
            trigger=next(iter(diff))
            scores={d:{p:dot(vec[s],vec[t]) for p,t in old.items()} for d,s in drafts.items()}
            forward=[d for d in drafts if scores[d][trigger]==max(scores[d].values())]
            reverse=[d for d in drafts if scores[d][trigger]==max(s[trigger] for s in scores.values())]
            signals[row['case']]=dict(forward=forward,reverse=reverse,scores=scores)
        base=json.loads((HERE/protocol).read_bytes())
        labels=json.loads((root/'gold.json').read_bytes())
        result={}
        for variant in ('forward','reverse','frozen+forward','frozen+reverse','union+forward','union+reverse'):
            stat=Counter()
            for c,obs in signals.items():
                picks=set(obs[variant.split('+')[-1]])
                if '+' in variant:picks.update(base[c]['native' if variant.startswith('frozen') else 'union'])
                for group in ('need','safe','uncertain'):stat[group]+=len(set(labels[c][group])&picks)
            result[variant]=stat
        report[key]={'result':result,'pred':signals}
        print(key,canonical(result))
    report.update(encoder=enc.fingerprint,stats=enc.stats)
    target=HERE/'evidence/retrieval.json'
    if target.exists():
        old=json.loads(target.read_bytes())
        for k in ['a','b']:require(report[k]['result']==old[k]['result'],'audit drift')
    else:write(target,report)
if __name__=='__main__':main()
