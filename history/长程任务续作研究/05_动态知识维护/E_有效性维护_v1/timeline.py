from ingest import *
def make():
 D=get('data/stream.json');changes={}
 with tarfile.open(P/'raw/gcn.tar.gz')as t:
  for obj in t:
   if not re.search(r'/\d+\.json$',obj.name):continue
   z=json.load(t.extractfile(obj))
   if z.get('editedOn') and '2024-01-01'<=stamp(z['createdOn'])<'2024-08-01':
    changes[str(z['circularId'])]=stamp(z['editedOn'])
 for x in D:
  if x['id']in changes:x['utc']=max(x['utc'],changes[x['id']])
 cut=[x for x in D if x['utc']<'2024-08-01']
 cut.sort(key=lambda r:(r['utc'],r['id']))
 dump('data/edits.json',changes);dump('data/asof.json',cut)
 print(len(cut),len(changes))
if __name__=='__main__':make()
