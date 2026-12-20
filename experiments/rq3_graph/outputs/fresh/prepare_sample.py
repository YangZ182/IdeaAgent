from pathlib import Path
import json,re,sys,random,secrets,hashlib,math
from collections import Counter
from statistics import mean
from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
out=Path(__file__).resolve().parent
p=Path(__file__).resolve().parents[2]/'artifacts/runs/rq3'
src=Path(__file__).resolve().parents[2]/'scripts'
sys.path.insert(0,str(src))
import embeddings as e
import torch
torch.set_num_threads(4)
e.CACHE=out/'vectors'
enc=e.Encoder()
bm=(src/'bm25_graph_experiment.py').read_text(encoding='utf8')
exec(bm[bm.index('STOP='):bm.index('def csvsave')])
ref=(out.parent/'full_pool/compare.py').read_text(encoding='utf8')
exec(ref[ref.index('patterns='):ref.index('audit=[]')])
read=lambda f:json.loads((p/f).read_text(encoding='utf8'))
old=read('prepared/queries.json')
pack=[];inventory=[]
for team in sorted(set(q['series_id'] for q in old)):
    selected=[]
    for stage in 'cd':
        m=team+stage
        qs=[q for q in old if q['meeting_id']==m]
        used={w['word_id'] for q in qs for w in q['words']}
        pool=[]
        for q in qs:
            end=q['start_time']
            words=[w for w in read('prepared/transcripts/'+m+'.json') if end-90<=w['start'] and w['end']<=end and w['word_id'] not in used]
            if len(words)<60:continue
            lines=[];sp=None
            for w in words:
                if sp!=w['speaker']:
                    sp=w['speaker'];lines.append(sp+': '+w['text'])
                else:lines[-1]+=' '+w['text']
            txt=' '.join(w['text'] for w in words)
            hits=len({term for pat in patterns.values() for term in re.findall(r'\b(?:'+pat+r')\b',txt.lower())})
            pool.append((hits,end,lines,txt))
        g=read(f'graph_snapshots/{team}/{chr(ord(stage)-1)}.json')
        cards={c['card_id']:c for c in g['cards']}
        assert all(c['meeting_id']<m and c['series_id']==team for c in cards.values())
        docs={k:[c['title'],c['description']]+[z['content'] for z in c['evidence']] for k,c in cards.items()}
        V={k:enc.encode(v,'passage') for k,v in docs.items()}
        links={frozenset([r['source_id'],r['target_id']]) for r in g['edges']}
        for hits,end,lines,txt in sorted(pool,key=lambda u:(-u[0],u[1]))[:4]:
            qid=f'{m}_{int(end)}'
            vec=enc.encode(lines,'query')
            kw=bm25(txt,{k:'\n'.join(v) for k,v in docs.items()})
            b=sorted(docs,key=lambda k:(-kw[k],k))
            v=sorted(docs,key=lambda k:(-float(vec@V[k]),k))
            order=sorted(b,key=lambda k:-((1/(2+b.index(k)) if kw[k]>0 else 0)+1/(2+v.index(k))))
            graph=[]
            while len(graph)<3:
                graph.append(min((i for i in order if i not in graph),key=lambda i:sum(frozenset((i,j)) in links for j in graph)))
            diff=len(set(graph)-set(order[:3]))
            inventory.append(dict(qid=qid,words=len(txt.split()),hits=hits,swap=diff,off=order[:3],on=graph))
            if diff:
                selected.append(dict(qid=qid,team=team,discussion='\n'.join(lines),hits=hits,end=end,swap=diff,on=graph,off=order[:3],cards={k:docs[k][:2] for k in sorted(set(graph+order[:3]))}))
    pack.extend(sorted(selected,key=lambda z:(-z['swap'],-z['hits'],z['qid'][:7],z['end']))[:3])
    print(team,len(selected),flush=True)
assert 0<len(pack)<=18
seed=out/'seed.txt'
if not seed.exists():seed.write_text(secrets.token_hex(16))
rng=random.Random(int(seed.read_text(),16))
for u in pack:
    u['left']=rng.choice(['on','off'])
    ids=list(u['cards']);rng.shuffle(ids)
    u['map']={i:chr(j+65) for j,i in enumerate(ids)}
    u['panels']={}
    for side,method in [('left',u['left']),('right','off' if u['left']=='on' else 'on')]:
        items=[u['map'][i] for i in u[method][1:]]
        rng.shuffle(items);u['panels'][side]=items
for f,data in [('screen',inventory),('sample',pack)]:
    file=out/(f+'.json')
    if file.exists():assert json.loads(file.read_text(encoding='utf8'))==data
    else:file.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
print(len(pack))
