"""Optional download of a single text file. Validate provider hash before using local data."""
from pathlib import Path
import hashlib, json, sys, gzip, subprocess
P=Path(__file__).resolve().parent
signal=json.loads((P/'hf_index.json').read_text())['stages']
last=signal[-1]['visible']
url='https://huggingface.co/bigscience/tr11-176B-logs/resolve/'+last['hash']+'/logs/main/main_log.txt'
file=P/'public-main.txt.gz'
def validate(b):
    match=[]
    for stage in signal:
        m=stage['visible']
        match.append(hashlib.sha256(b[:m['bytes']]).hexdigest()==m['sha256'])
    assert len(b)==last['bytes'] and match[-1]
    return match
if __name__=='__main__':
    if sys.argv[1:]==['--fetch']:
        b=subprocess.check_output(['curl','-sSfL','--max-filesize','64000000','--max-time','90',url])
        print(validate(b))
        with file.open('xb') as f:f.write(gzip.compress(b,compresslevel=5,mtime=0))
    else:print(validate(gzip.decompress(file.read_bytes())))
