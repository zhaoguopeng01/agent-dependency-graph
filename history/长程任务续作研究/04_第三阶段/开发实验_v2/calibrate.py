"""Synthetic, not scored. Estimate safe page lengths and check the two ends of an input."""
from office import *
from concurrent.futures import ThreadPoolExecutor
def calibrate(m):
    base=ROOT/'qualification/v2'
    assert all(read(base/k/'pass.json')['passed'] for k in 'QG')
    folder=ROOT/'qualification/sizing'/m
    stamps=[sha('sizing|'+str(x))[:8] for x in range(1024)]
    data='\n'.join(f'{i:04d}\t测试材料\tShelf-{i%70:02}\t{str(i%105)}\t{x}' for i,x in enumerate(stamps))
    prompt=GUIDE+'\n下面是用于调试输入容量的虚构离线表格。请在 reply 中只给第一条和最后一条的末列编号，以空格分隔。无需工具，直接完成。\n'+data+'\n请读出首末两条的末列。'
    text,c=infer(m,prompt,SCHEMA,folder,350)
    a=unpack(text);visible=all(v in a['reply'] for v in [stamps[0],stamps[-1]])
    r=dict(model=m,bytes=len(prompt.encode()),chars=len(prompt),visible=visible,cost=c)
    put(folder/'sizing.json',r);print(fmt(r),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(2) as pool:list(pool.map(calibrate,'QG'))
