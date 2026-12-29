"""Show the independent reviewer the given prompts and only the public packets."""
import sys,json
from pathlib import Path
d=json.loads((Path(__file__).parent/'inputs.json').read_bytes())
print(d['prompt'])
for tag,packet in d['cases'].items():
    if sys.argv[1:] and tag[0] not in sys.argv[1:] and tag not in sys.argv[1:]:continue
    print(tag,packet['task'])
    for key,info in packet['evidence'].items():print(key,info['path'],info['kind'],info['stage'],json.dumps(info['text'],ensure_ascii=False))
    print(packet.get('changes',[]))
    for item in packet['items']:
        print(item['id'],item['path'],json.dumps(item['text'],ensure_ascii=False))
