from audit_e import *
def verify():
 z=Register();notes=[];cost=readcsv('extra/cost.csv');new=get('extra/orders.json')
 codes={x['code']for x in new}
 assert len(codes)==len(new)==7
 assert {x['code']for x in cost if x['old']=='False'}==codes
 for name in ('one','two'):
  rs=list(csv.DictReader(open(f'extra/{name}.tsv',encoding='utf-8-sig'),delimiter='\t'))
  assert {x['code']for x in rs}==codes and len(rs)==7
  assert [r['code']for r in rs if r['grade']!='ok']==['4542d60d2f']
 for n,s in series():
  z.refresh(s)
  for p in ('gw','ic'):
   f=folder(n,p,'G');u=P/'extra/results'/str(n)/p/'U';a=get(f/'start.json');b=get(u/'start.json')
   assert a['inbox']==b['inbox']and a['prior']==b['prior']
   def bodies(root):
    return sorted(set(x['id'] for y in get(root/'steps.json')for x in y['received']if 'body'in x))
   seteq=sorted(map(fmt,a['evidence']))==sorted(map(fmt,b['evidence']))
   v=get(u/'result.json');record=get(f/'result.json')
   sub=next(x for x in cost if x['n']==str(n)and x['p']==p)
   assert int(sub['tokens'])==v['tokens'] and code(v)==sub['code']
   if p=='ic'and n==6:
    assert a!=b and seteq and bodies(f)==bodies(u)
   assert all(set(x['external'].split(','))<=({'-'}|{item[0]for item in a['inbox'][x['event']]})for x in v['answer']['rows'])
   notes.append(dict(n=n,project=p,same_order=int(a==b),same_material=int(seteq),extra_body_G=' '.join(bodies(f)),extra_body_U=' '.join(bodies(u)),tokens_G=record['tokens'],tokens_U=v['tokens'],delta=v['tokens']-record['tokens'],pass_U=int(sub['rows']==sub['ok'])))
 csvsave('extra/comparison.csv',notes)
 print('equivalent U',sum(q['tokens_U']for q in notes),'duties passed',sum(q['pass_U']for q in notes))
if __name__=='__main__':verify()
