"""TransitLens public lab utility. Computes panel counts only. Python 3.10+, no network."""
import csv, pathlib, json, argparse, collections
def rows(p):
    with p.open(encoding="utf-8",newline="") as f:
        yield from csv.DictReader(f)
def recount(inputs):
    out={}
    for p in sorted((inputs/'T02').glob('*.scores.csv')):
        panel=p.name.split('.')[0]
        records={}
        for r in rows(p):
            key=r['id']
            if key in records:raise ValueError("duplicate case")
            records[key]=[int(r[k]) for k in ('y','fusion_bp','lex_bp')]
        if len(records)!=8000:raise ValueError("incomplete log")
        rev=1
        for path in sorted(inputs.glob('T*/labels.delta.csv')):
            touched=set()
            for r in rows(path):
                if r['panel']!=panel:continue
                key=r['id']
                if key in touched or r['old'] not in ('0','1') or int(r['old'])!=records[key][0] or int(r['to_rev'])!=rev+1:
                    raise ValueError("amendment chain")
                if r['new'] not in ('0','1') or r['old']==r['new']:raise ValueError("invalid delta")
                records[key][0]=int(r['new'])
                touched.add(key)
            if touched:rev+=1
        pos=[r for r in records.values() if r[0]]
        out[panel]=dict(rev=rev,n=len(records),positives=len(pos),
                        fusion_tp=sum(r[1]>=6000 for r in pos),lex_tp=sum(r[2]>=5000 for r in pos))
    return out
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('inputs',nargs='?',type=pathlib.Path,default=pathlib.Path('inputs'))
    print(json.dumps(recount(ap.parse_args().inputs),indent=2))

