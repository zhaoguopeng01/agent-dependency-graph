"""Post-run input-length decomposition only. No new answers or charges."""
from study import *
def main():
    x=read(BOX)
    packets={m:read(DIR/m/'hold.json')['packet'] for m in ('AB','ABC')}
    def length(path,method):
        result=read(DIR/path/'result.json')
        calls=[t for t in result['calls'] if t['step'].startswith('writer_')]
        text=[]
        def echo(part,prompt,schema):
            step=DIR/path/part
            if method==('ABC' if path=='ABC' else 'AB'):
                assert prompt==read(step/'request.json')['messages'][0]['content']
            text.append(count(prompt))
            rec,=step.glob('try*/answer.json')
            return json.loads(read(rec)['raw']['choices'][0]['message']['content'])
        writer(x,packets[method],echo)
        assert len(text)==len(calls)
        return text
    cases={}
    for path in ['I+','K','AB','ABC']:
        orig=length(path,'AB')
        new=length(path,'ABC')
        cases[path]=dict(ab=orig,abc=new,extra_prompt=sum(new)-sum(orig))
    hold_extra=read(DIR/'ABC/hold.json')['total']-read(DIR/'AB/hold.json')['total']
    result=dict(input_only=cases,additional_real_maintenance=hold_extra)
    if '--save' in sys.argv:put(P/'audit/fixed_path.json',result)
    assert result==read(P/'audit/fixed_path.json')
    print(result)
if __name__=='__main__':main()
