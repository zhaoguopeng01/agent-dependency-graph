from base6 import *
def mask():
    # Compare explanatory links without revealing responsible methods, scores, or candidate justifications.
    blocks={};prediction=read(ROOT/'prediction.lock.json')
    for k in ('9','13','wrong2'):
        a=prediction['positions'][k]['analysis']
        src={f['key']:f['span'][2] for f in a['frames']}
        b=read(ROOT/'semantic'/k/'record.json')
        pairs=sorted({(p['src'],p['dst']) for p in a['edges']+b['edges']})
        blocks[k]=dict(text=src,candidates=[dict(id=sha(fmt([k,i,j]))[:9],src=i,dst=j) for i,j in pairs])
    return blocks
if __name__=='__main__':
    v=mask();put(ROOT/'pair_check/blind.json',v)
    print([len(x['candidates']) for x in v.values()])
