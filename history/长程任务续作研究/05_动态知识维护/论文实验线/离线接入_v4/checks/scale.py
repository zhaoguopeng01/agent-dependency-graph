"""Supplementary observations. All neutral scenarios, no post-hoc mechanism changes."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,require,readjson,writejson,ROOT,elapsed,timing
from checks.influence import execute,freeze
if __name__=='__main__':
    enforce()
    require(freeze()==readjson(ROOT/'records/i5_preflight.json'),'locked inputs')
    output=[]
    for noise,consume in [(0,'none'),(28,'small'),(124,'small'),(28,'all')]:
        observation=execute({'noise':noise,'consume':consume})
        out=observation['summary']['pooled']
        output.append(observation)
        print(noise,consume,out['prompted'],out['excerpt'],out['visible'],observation['ms'],flush=True)
    writejson(ROOT/'results/03_g_sensitivity.json',output)
