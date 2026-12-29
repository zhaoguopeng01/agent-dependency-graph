"""Fetch public release metadata only. Preserve dated notes without later live site navigation."""
import json, subprocess
from pathlib import Path
base=Path(__file__).resolve().parent/'sources'/'releases'
base.mkdir(exist_ok=True,parents=True)
def get(u):
    return json.loads(subprocess.check_output(['curl','-q','--proto','=https','--proto-redir','=https','-fsSL','--max-time','35','--retry','1',u]))
if __name__=='__main__':
    for slug in ['upload-artifact','download-artifact']:
        u=f'https://api.github.com/repos/actions/{slug}/releases?per_page=100'
        src=get(u)
        assert min(x['published_at'] for x in src if x['published_at'])<'2024-02-01'
        keep=[{k:x[k] for k in ['html_url','id','tag_name','name','published_at','body','prerelease']} for x in src if not x['draft'] and x['published_at'] and '2023-12-01'<=x['published_at']<'2024-09-05']
        keep.sort(key=lambda x:x['published_at'])
        (base/(slug+'.json')).write_text(json.dumps(keep,ensure_ascii=False,indent=2)+'\n')
        print(slug,[(x['tag_name'],x['published_at'][:10]) for x in keep],flush=True)
    p=get('https://pypi.org/pypi/fastapi/0.110.1/json')
    result=[(x['filename'],x['upload_time_iso_8601'],x['url']) for x in p['urls']]
    (base/'fastapi.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result[0][:2])
