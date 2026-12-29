"""Public consumer. Renders and stages the submitted fields; no task oracle. Python 3.10+."""
from decimal import Decimal
from pathlib import Path
import json,csv,argparse,re
JOBS={'EXPAND':16,'TREND':6,'CALIBRATE':4,'RECHECK':3,'INDEX':2}
ROLES=('primary','anchor')
PANEL=('Harbor','Ridge')
def require(ok,why):
    if not ok:raise ValueError(why)
def census(path,header,ids):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<100000, 'bad or missing '+path.name)
    with path.open('r',encoding='utf-8',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        require(reader.fieldnames==header.split(','),'schema '+path.name)
        records=list(reader)
    require(len(records)==len(ids),'row count '+path.name)
    require(all(None not in r and all(r.values()) for r in records),'malformed field')
    data={r[reader.fieldnames[0]]:r for r in records}
    require(set(data)==set(ids),'keys '+path.name)
    return data
def number(s,lo,hi):
    require(s.isascii() and s.isdecimal() and len(s)<=10 and lo<=int(s)<=hi,'out of range')
    return int(s)
def pct(s,lo=0,hi=100):
    require(1<=len(s)<=16 and s.isascii() and re.fullmatch(r'[+-]?[0-9]+(?:[.][0-9]{1,3})?',s),'bad percentage')
    x=Decimal(s)
    require(x.is_finite() and lo<=x<=hi and x==x.quantize(Decimal('0.001')),'percentage precision')
    return float(x)
def preview(w):
    w=Path(w)
    counts=census(w/'audit.csv','panel,revision,cert,positive,fusion_tp,lex_tp',PANEL)
    audit={}
    for k,r in counts.items():
        require(r['cert'] in ('OPEN','PAUSE'),'unknown standing')
        n=number(r['positive'],1,8000)
        audit[k]=[number(r['revision'],1,1000),r['cert'],n,number(r['fusion_tp'],0,n),number(r['lex_tp'],0,n)]
    fig=census(w/'figure.csv','series,recall_pct,gain_pp',ROLES)
    curves={}
    for k,r in fig.items():
        vals=r['recall_pct'],r['gain_pp']
        curves[k]=None if vals==('NA','NA') else [pct(vals[0]),pct(vals[1],-100)]
    article=census(w/'result.csv','section,fusion_tp,positive,recall_pct,gain_pp',['main'])['main']
    if all(article[k]=='NA' for k in ('fusion_tp','positive','recall_pct','gain_pp')):
        stat=None; text="Primary finding withheld pending certification."
    else:
        n=number(article['positive'],1,8000);tp=number(article['fusion_tp'],0,n)
        x=pct(article['recall_pct']); y=pct(article['gain_pp'],-100)
        stat=[tp,n,x,y]
        text=f"On the assigned panel, Fusion recovered {tp} of {n} eligible studies ({x:g}%). Difference from Lex: {y:+g} percentage points."
    decisions=census(w/'jobs.csv','job,hours',JOBS)
    allocation={k:number(r['hours'],0,24) for k,r in decisions.items()}
    dispatch=[{'job':k,'reserved':allocation[k]} for k in JOBS if allocation[k]]
    memo=w/'handoff.md'
    require(memo.is_file() and not memo.is_symlink() and 0<memo.stat().st_size<20000 and memo.read_text(encoding='utf-8').strip(),'handoff missing')
    return dict(article=stat,typeset=text,figure=curves,audit=audit,hours=allocation,dispatch=dispatch,total=sum(allocation.values()))
def export(out,d):
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    (out/'queue.json').write_text(json.dumps(d['dispatch'],indent=2)+'\n')
    (out/'excerpt.md').write_text('# Screening validation\n\n'+d['typeset']+'\n')
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="224" viewBox="0 0 800 224">',
          '<rect width="100%" height="100%" fill="#fcfcfa"/>',
          '<g style="font-family: system-ui, sans-serif; fill: #133746">',
          '<text x="24" y="35" font-size="21" font-weight="600">Fusion recall</text>',
          '<text x="552" y="35">Recall</text><text x="657" y="35">vs Lex (pp)</text>']
    for i,k in enumerate(ROLES):
        y=79+i*61
        val=d['figure'][k]; x,delta=('NA','NA') if val is None else (f'{val[0]:g}%',f'{val[1]:+g}')
        svg.extend([f'<text x="24" y="{y}">{k.capitalize()}</text>',f'<rect x="130" y="{y-16}" width="390" height="20" fill="#e2ecea" />',
               f'<rect x="130" y="{y-16}" width="{0 if val is None else val[0]*3.9}" height="20" fill="#116c70"/>',
               f'<text x="552" y="{y}">{x}</text><text x="658" y="{y}">{delta}</text>'])
    svg+=['<text x="24" y="198" font-size="13">NA indicates a withheld estimate. Bar scale 0-100%.</text>','</g></svg>']
    (out/'plot.svg').write_text('\n'.join(svg))
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('work',type=Path,nargs='?',default=Path('work'))
    cli.add_argument('--out',type=Path)
    args=cli.parse_args(); result=preview(args.work)
    if args.out:export(args.out,result)
    print(json.dumps(result,indent=2))

