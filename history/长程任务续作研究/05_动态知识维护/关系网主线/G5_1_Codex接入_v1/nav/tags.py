"""Optional public metadata recheck for exactly the three sampled Hub tags, without Docker."""
from read_nav import *
def main():
    e=json.loads((ROOT/'environment.json').read_bytes())
    hf='https://huggingface.co/api/datasets/DeepCommit-ai/SWE-Milestone-data/revision/v1.0.2'
    manifest='https://raw.githubusercontent.com/DeepCommit-ai/SWE-Milestone/'+RUNNER+'/manifests/digests-v1.0.2.tsv'
    urls={k:'https://hub.docker.com/v2/repositories/hyd2apse/swe-milestone__'+REPO+'__'+k+'/tags/v1.0.2' for k in ('base','base-offline','milestone_001')}
    def fetch(p):
        return subprocess.check_output(['curl','-q','--fail','-SsL','--proto','=https','--proto-redir','=https','--max-time','25','--compressed',p])
    assert json.loads(fetch(hf))['sha']==e['dataset_revision']==REV
    data=fetch(manifest).decode().splitlines()
    for k,p in urls.items():
        x=json.loads(fetch(p))
        [image]=x['images']
        assert [x['digest'],image['os']+'/'+image['architecture'],image['size']]==e['public_tags_sample_only'][k]
        assert any(s.endswith('hyd2apse/swe-milestone__'+REPO+'__'+k+'@'+x['digest']) for s in data)
        print(k,x['digest'])
if __name__=='__main__':main()
