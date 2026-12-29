"""Print local historical references. Optional public comparison reads only the path index."""
from pathlib import Path
import json,subprocess,sys
P=Path(__file__).resolve().parent
DATES=['2022-03-21','2022-03-22','2022-03-24','2022-04-02','2022-04-06','2022-04-13']
if __name__=='__main__':
    saved=json.loads((P/'pathlog.json').read_text())
    refs=[c['sha'] for c in saved['commits']]
    if sys.argv[1:]==['--fetch']:
        now=json.loads(subprocess.check_output(['curl','-sfSL','--max-time','45',saved['url']]))
        assert 0<len(now)<100
        assert refs==[r['sha'] for r in reversed(now) if r['commit']['committer']['date']<=saved['cut']]
    for c in saved['commits']:
        if c['date'][:10]>=DATES[0]:print(c['date'],c['url'])

