"""Public-only retrieval helpers. Do not download patches, tests, clients or images."""
from pathlib import Path
import csv,json,re,subprocess,hashlib,concurrent.futures,sys,io
ROOT=Path(__file__).resolve().parent
FROZEN=ROOT.parents[1]/'G5_任务与接入调研_v1'
REPO='navidrome_navidrome_v0.57.0_v0.58.0'
REV='3500478e740d42583277c2658aa7729eb36e10f4'
BASE='https://huggingface.co/datasets/DeepCommit-ai/SWE-Milestone-data/resolve/'+REV+'/'+REPO+'/'
RUNNER='17a8f1593e172e26b36cea15e2b30fb9536c93f5'
def saved(name):
    a=json.loads((FROZEN/('task_'+name+'.json')).read_bytes())
    assert a['revision']==REV
    return a
def sha(b):return hashlib.sha256(b).hexdigest()
def get(url):
    if not url.startswith(BASE) or url[len(BASE):] not in ALLOWED:raise ValueError(url)
    return subprocess.check_output(['curl','-q','--fail','-SsL','--proto','=https','--proto-redir','=https','--max-time','25','--retry','1','--compressed',url])
def parallel(paths):
    with concurrent.futures.ThreadPoolExecutor(4) as pool:return dict(zip(paths,pool.map(get,paths.values())))
PARENT=saved('metadata')
PROJECT=PARENT['repos'][REPO]
IDS=sorted(PROJECT['nodes'])
ALLOWED={'dependencies.csv','additional_dependencies.csv','selected_milestone_ids.txt','non-graded_milestone_ids.txt','milestones.csv'}|{'srs/'+k+'/SRS.md' for k in IDS}|{f'test_results/{k}/{k}_{c}.json' for k in IDS for c in ('classification','filter_list')}
def read_specs(nodes):
    specs=saved('spec_index')['sources']
    paths={k:'srs/'+k+'/SRS.md' for k in nodes}
    d=parallel({k:BASE+p for k,p in paths.items()})
    for k,v in d.items():
        assert sha(v)==specs[REPO+'/'+paths[k]]['sha256']
    return {k:b.decode().splitlines() for k,b in d.items()}
