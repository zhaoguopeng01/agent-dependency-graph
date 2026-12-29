"""After grading: evidence diagnostic, not a correction, classifier or reason to rerun."""
from base6 import *
def binding():
    # Is the inferred proposal/sample linkage explicit anywhere in this period?
    r=read(ROOT/'live/9/results.json')
    d,n=prior(9);v=d['input']
    docs={z['id']:z['text'] for z in v['截至当前的原件']}
    source={}
    for key,text in docs.items():
        ids=sorted(set(re.findall(r'#\d+',text)))
        qty=sorted(set(re.findall(r'\d+\s*(?:份|项)',text)))
        if ids or qty:source[key]=dict(numbers=ids,sizes=qty)
    flags={}
    for a,i in r['arms'].items():
        body=r['unique'][i]['work']['body']
        flags[a]=[]
        for m in re.finditer('[^。\\n；]+',body):
            for z in re.findall(r'#\d+',m.group()):
                for y in re.findall(r'\d+\s*(?:份|项)',m.group()):
                    if not any(z in f['numbers'] and y in f['sizes'] for f in source.values()):
                        flags[a].append([z,y,m.start(),m.end(),m.group()])
    return dict(note='同句提案号与项数/份数缺少同件共现。只提示可能的来源越界。共现本身也不足以证明归属。',sources=source,flags=flags)
if __name__=='__main__':
    x=binding();put(ROOT/'binding.json',x);print(x['flags'])
