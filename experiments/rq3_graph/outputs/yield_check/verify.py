from pathlib import Path
import csv
from collections import defaultdict
out=Path(__file__).resolve().parent
def read(name):
    with (out/name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
areas={};scores={};anchor={};outside={}
for r in read('cards.csv'):
    scores[r['query'],r['card']]=int(r['I'])
    areas[r['card']]=r['domain']
    outside[r['query'],r['domain']]=int(r['cross'])
# Look up cards never shown by other systems independently.
p=Path(__file__).resolve().parents[2]/'artifacts/runs/rq3'
with (p/'six_team_v3/labels_joined.csv').open(encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        assert scores.setdefault((r['query'],r['card']),int(r['I']))==int(r['I'])
labels={x:str(k) for k,g in enumerate(['BNVMH','CPE','S','LF']) for x in g}
for r in read('../displays.csv'):
    assert areas.setdefault(r['card'],labels[r['topic']])==labels[r['topic']]
data=defaultdict(dict)
for r in read('within.csv'):
    q=r['query']
    a,b,c=r['anchor'],r['second'],r['third']
    assert len({a,b,c})==3
    assert anchor.setdefault(q,a)==a
    assert q not in data or r['edges'] not in data[q]
    data[q][r['edges']]=(areas[b],areas[c])
    for k,key in [(2,'hit'),(3,'top')]:
        assert sum(outside[q,areas[i]]*(scores[q,i]>=k) for i in (b,c))==int(r[key])
assert len(data)==158 and all(v['0']==v['1'] for v in data.values())
for name in ['A','B']:
    f=(out/(name+'.pdf')).read_bytes()
    assert f.startswith(b'%PDF') and f.strip().endswith(b'%%EOF')
print('verified 158 paired domain sequences, 632 placements and both PDF containers')

