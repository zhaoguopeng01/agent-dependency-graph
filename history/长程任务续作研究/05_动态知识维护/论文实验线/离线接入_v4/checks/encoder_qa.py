"""No text generation. Run in an offline Python virtual environment."""
from pathlib import Path
import sys,argparse,math,platform,importlib.metadata
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,require,ROOT,writejson,digest,count_words
enforce()
from common.encoder import Encoder,dot
def run():
    x=Encoder()
    raw=['Will the north gallery stay open on Saturday?','The north gallery will be open on Saturday from noon to five.',
         'The reserve stock for the presses consists of sixty rolls of green paper.','The north gallery will be open on Saturday from noon to five.',
         '图书馆北馆星期六照常开放。']
    a=x.encode(raw);b=x.encode(raw);c=[x.encode([t])[0] for t in raw]
    maxerr=max(abs(u-v) for v1,v2 in zip(a,c) for u,v in zip(v1,v2))
    require(all(len(v)==768 and abs(dot(v,v)-1)<1e-5 for v in a) and a==b and a[1]==a[3] and maxerr<1e-5,'encoding reproducibility')
    require(dot(a[0],a[1])>dot(a[0],a[2]),'directional control')
    body='\n'.join('Gallery records %d reference section %d. 内部说明第二行。'%(i,i%5) for i in range(150))
    parts=x.chunks(body);lines=body.splitlines()
    require(len(parts)>2 and parts[0][1]==1 and parts[-1][2]==len(lines),'incomplete coverage')
    for span,start,last in parts:
        require(span in '\n'.join(lines[start-1:last]) and len(x.tok(span,add_special_tokens=False)['input_ids'])<=256, 'bad overlap')
    indexes=[(body.index(t),body.index(t)+len(t)) for t,_,_ in parts]
    require(all(i[0]<j[0]<i[1] for i,j in zip(indexes,indexes[1:])), 'character coverage')
    require(1<=len(x.encode([p[0] for p in parts]))==len(parts),'not encoded')
    try:x.encode([body])
    except ValueError:pass
    else:raise AssertionError('silently truncated')
    cnt=count_words();require(cnt('hello world')==2,'public token count')
    return {'model':x.meta,'qa':dict(unit_norm=True,exact_repeat=True,duplicate_text=True,distinct_source_ids_recorded_by_caller=True,
        identical_embedding_digest=digest(a[1]),largest_single_vs_batch_difference=maxerr,near_dot=dot(a[0],a[1]),far_dot=dot(a[0],a[2]),
        long_mixed_text_windows=len(parts),full_line_coverage=True,oversize_rejected=True),
        'versions':{s:importlib.metadata.version(s) for s in ('torch','transformers','numpy','tiktoken','tokenizers')},'platform':platform.machine(),
        'external_generation_requests':0}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--save',type=Path)
    args=ap.parse_args();out=run();print(out['qa'])
    if args.save:writejson(args.save,out)
