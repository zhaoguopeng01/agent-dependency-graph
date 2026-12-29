"""Compact, de-identified evidence view. Includes no API passwords or local project paths."""
from casebook import formatted, SUP, DIR, read, write
import csv,json
def read_rows(p):
    with p.open(encoding='utf-8-sig',newline='') as s:
        return {(r['project'],int(r['stage']),r['arm']):r for r in csv.DictReader(s)}
def main():
    base=read(SUP/'case_data.json')
    actorfiles={'c2':read_rows(DIR/'gpt_agent'/'predictions.csv'),'c3':read_rows(DIR/'isolated_gpt'/'predictions.csv')}
    minimal=[]
    arms=['A5','E5','F12']
    for v in base:
        d={k:z for k,z in v.items() if k!='results'}
        d['actor']={f'q{i}':{a:v['results'][i][a] for a in arms} for i in (0,1)}
        stage=int(v['branch']=='应改')
        for label,data in actorfiles.items():
            if (v['project'],stage,'A5') not in data:continue
            values={}
            for a in arms:
                row=data[(v['project'],stage,a)]
                assert formatted(json.loads(row['target']))==d['goal']
                values[a]=[int(row['passed']),int(row['found']),formatted(json.loads(row['output']))]
            d['actor'][label]=values
        minimal.append(d)
    rows=json.dumps(minimal,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e')
    (SUP/'comparison_data.json').write_text(rows)
    print('examples',len(minimal),'actors',sum(len(d['actor']) for d in minimal),'bytes',len(rows.encode()))
if __name__=='__main__':main()
