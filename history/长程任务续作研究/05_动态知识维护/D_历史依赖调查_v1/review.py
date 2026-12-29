from corpus import *
import csv,io
def input_rows(file='primary.tsv'):
    return list(csv.DictReader((ROOT/'audit'/file).read_text().splitlines(),delimiter='\t'))
def present(x):
    # Display only for manual reading, never used as shortened model inputs.
    b=re.sub(r'(?ms)^>.*?(?=^[^>\n\s])',r'',x['body'])
    b=re.sub(r'(?m)^>.*$',r'',b)
    return flat(b)
def prior(x,db):
    a=x['start'];start=db[a];d=db.get(x['decision'])
    return [u for u in load(start['project']) if u['thread']==a and (not d or u['j']<d['j'])]
def look(label):
    data=db()
    for row in input_rows():
        if row['kind']!='release' or row['start'][0] not in label:continue
        r=data[row['start']];d=data.get(row['decision'])
        def view(u):
            b=present(u)
            return u['id'][1:]+('+'if u['author']==r['author']else '')+' '+b[:42].replace('------------------------------------------------------------------','')+' '+(' '.join(re.findall(r'(?i)(?:.|\s){0,8}(?:\bbinding\b|PMC|\bcommitter\b).{0,12}',b[:130])[:1]) if 'binding' not in b[:42] else '')
        print('\n',r['id'],r['subject'][:58], 'initial?',re.findall(r'(?i).{0,22}(?:my .{0,14}\+1|\+1.{0,13}binding|here.s my).{0,14}',r['top'])[:1])
        print(' | '.join(view(x)for x in prior(row,data)[1:]))
if __name__=='__main__':look(sys.argv[1])
