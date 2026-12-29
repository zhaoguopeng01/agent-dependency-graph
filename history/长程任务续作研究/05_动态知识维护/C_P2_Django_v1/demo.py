"""Before the task, reproduce the README current savings example and compare both interfaces."""
from base import *
def demo(live):
    root=P/'demo'
    ident()
    if live:g.install()
    calls=[]
    def ask(prompt):return call(root/('enc'+str(len(calls))),prompt,None,live,calls)
    def answer(prompt):return call(root/'native',prompt,None,live,calls)
    mem=sm.StateMem(ask,answer_llm=answer)
    conv=[
      ('user','My take-home pay is $6,000 a month, and I always put 30% of it into savings.'),
      ('assistant','Got it: $1,800 a month goes to savings.'),
      ('user','Good news, I got a raise. Take-home is $7,500 a month now.'),
      ('assistant',"Congratulations! I've noted the new take-home pay.")]
    for who,text in conv:
        assert text in (P/'vendor/README.md').read_text()
        mem.ingest(text,speaker=who)
    snap=mem.snapshot()
    print('turns',mem._turn_idx,flush=True)
    prompt='How much am I putting into savings each month?'
    native=mem.respond(prompt)
    mem.system_prompt='Report the current amount and basis for the next colleague. Give the amount in digits.'
    mem.answer_llm=lambda p:call(root/'adapt',p,None,live,calls)
    adapted=mem.respond(prompt)
    assert snap==mem.snapshot()
    for name in ['native','adapt']:
        q=g.read(root/name/'request.json')['messages'][0]['content']
        assert mem.store.render()in q and sm.memory.RECOMPUTE_GUIDANCE in q
    stable(root/'check.json',dict(native=native,adapt=adapted,state=snap,bills=calls),live)
    print(native[:220],adapted[:220],len(calls),sum(u['input']+u['output'] for u in calls))
if __name__=='__main__':demo(sys.argv[1]=='live')
