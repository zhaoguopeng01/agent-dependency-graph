"""Offline post hoc comparison of selection on the 24 changed windows. No model call."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT/'audit'

def load_json(p):
    return json.loads(p.read_text(encoding='utf-8'))

def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as fp:
        return list(csv.DictReader(fp))

def main():
    ranks = {r['project']: r for r in load_csv(AUDIT/'rank_per_checkpoint.csv')
             if r['stage']=='1' and r['rep']=='0'}
    g=load_json(ROOT/'evaluation/gold.json')
    rows=[]
    predictions=load_csv(ROOT/'isolated_gpt/predictions.csv')
    for x in sorted(predictions, key=lambda row:row['project']):
        if x['stage']!='1' or x['arm']!='A5':
            continue
        p=x['project']
        r=ranks[p]
        k=r['key']
        s=g[k]
        assert k==x['key'] and s['focus']==r['focal'] and s['project']==p
        folder=ROOT/'isolated_gpt/run'/k
        q=load_json(folder/'selector/request.json')['messages'][0]['content']
        sel=load_json(folder/'index.json')['sel']['A5']
        status=int(s['focus'] in sel)
        assert status==int(x['found'])
        exact_size=''
        if r['family']=='release':
            size=str(s['expected']['report']['value'])
            exact_size=int(size in q)
            assert size in (ROOT/'workspace'/k/(s['focus']+'.txt')).read_text()
        rows.append({'project':p,'family':r['family'],'source':s['parameters']['name'],
                     'case':k,'doc':s['focus'],'bm25':int(r['BM25']),
                     'dense':int(r['Dense']),'rrf':int(r['RRF']),'C3_found':status,
                     'size_seen_in_selector':exact_size})
    assert len(rows)==len(ranks)==len({r['project'] for r in rows})==24
    with (AUDIT/'selection_check.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for m in ('bm25','dense','rrf'):
        gained=[r['project'] for r in rows if r[m]<=5 and not r['C3_found']]
        lost=[r['project'] for r in rows if r[m]>5 and r['C3_found']]
        print(m, 'hits',sum(r[m]<=5 for r in rows),'gains vs C3',gained,'losses vs C3',lost)
    print('changed release cases with explicit byte value visible to selector',
          sum(r['size_seen_in_selector']==1 for r in rows))
if __name__=='__main__':
    main()
