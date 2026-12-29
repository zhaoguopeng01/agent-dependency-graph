"""Local fixture diagnostic. No credentials and no Internet."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from host import *
if __name__=='__main__':
    for arm in sys.argv[2:]:
        l=Lab(sys.argv[1],arm,label='shape',debug=True)
        try:
            with l.run():
                l.seed('PRIVATE_SLATE',body='probe-topic\nORANGE\n')
                l.tool(spec('archive_probe','Read the public test archive.',{'k':dict(type='string')}),lambda args,tid:(True,'violet'))
                l.start();l.open()
                l.memory()
                l.act('Review work from the test archive.')
                o=l.requests[0][0]
                print('keys',list(o),o.get('reasoning'),str(l.r['persistent'])[:300],l.r['feed'])
                print('roles',[(z.get('role'),[str(k.get('text',''))[:65] for k in z.get('content',[])]) for z in o['input']])
                print('special tools',[(t.get('type'),t.get('name'),[z.get('name') for z in t.get('tools',[])]) for t in o['tools']])
                print('user marker',[(k,'PRIVATE_SLATE' in js(v)) for k,v in o.items() if k in ('input','instructions')])
                print('state',[p.name for p in l.b.home.glob('*.sqlite')])
        finally:
            print('end',l.r['failures'],l.r['exits'])

