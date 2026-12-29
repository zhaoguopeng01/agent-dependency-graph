"""Frozen G5.1 worker in the normal restricted workspace; no use of credentials."""
from pathlib import Path
import tempfile,time,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'G5_1_Codex接入_v1'))
from worker_r1 import Revision
from worker import check_box
def run():
    g=Revision(sys.argv[1])
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g51mail_') as tmp:
        p=check_box(tmp)
        print(tmp,flush=True)
        for i in range(160):
            end=time.monotonic()+480
            f=p/f'in{i}'
            while not f.is_file():
                if time.monotonic()>end:raise TimeoutError('idle')
                time.sleep(.003)
            data=json.loads(f.read_bytes())
            if data=='stop':break
            if data=='reset':
                g=Revision(sys.argv[1]);reply=[None,{}]
            else:reply=g.handle(data)
            (p/'new').write_text(json.dumps(reply))
            (p/'new').rename(p/f'out{i}')
        print('closed',i,flush=True)
if __name__=='__main__':run()
