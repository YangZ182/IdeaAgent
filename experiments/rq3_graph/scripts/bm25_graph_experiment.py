"""Keyword-seeded graph retrieval and meeting-level discovery accounting."""
import csv
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from six_team_v3 import ROOT, RUN, read, save, digest
from graph_adapter import reinforced_edges
from ideaagent.idea_graph.retrieval import retrieve

OUT=RUN/'bm25_graph'
STOP=set(ENGLISH_STOP_WORDS)|{'um','uh','mm','yeah','okay','hmm','kay'}
STEM=PorterStemmer()


def tokens(text):
    return [STEM.stem(t) for t in re.findall(r"[a-z]+(?:'[a-z]+)?|\d+(?:\.\d+)?",text.lower()) if t not in STOP]


def bm25(query,documents):
    docs={c:Counter(tokens(text)) for c,text in documents.items()}
    n=len(docs);avg=mean(sum(d.values()) for d in docs.values())
    terms=set(tokens(query));df=Counter(t for d in docs.values() for t in d)
    scores={}
    for c,doc in docs.items():
        length=sum(doc.values());score=0.
        for t in terms&doc.keys():
            tf=doc[t];idf=math.log1p((n-df[t]+.5)/(df[t]+.5))
            score+=idf*tf*2.2/(tf+1.2*(.25+.75*length/avg))
        scores[c]=score
    return scores


def csvsave(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def export(fig,name):
    for ext in ['png','pdf']:fig.savefig(OUT/(name+'.'+ext),dpi=180,bbox_inches='tight')
    plt.close(fig)


def auc(order,targets,n):
    if not targets:return None
    return sum(sum(c in targets for c in order[:k])/len(targets) for k in range(n))/n


def paired_test(deltas):
    observed=mean(deltas)
    null=[mean(sign*x for sign,x in zip(signs,deltas)) for signs in itertools.product([-1,1],repeat=len(deltas))]
    p=mean(abs(x)>=abs(observed)-1e-12 for x in null)
    samples=np.random.default_rng(42).choice(deltas,size=(10000,len(deltas))).mean(axis=1)
    return dict(delta=observed,p_two_sided=p,ci95=np.quantile(samples,[.025,.975]).tolist(),teams=len(deltas))


def main():
    config=dict(teams=['ES2008','ES2003','ES2014','TS3010','IS1007','ES2007'],k1=1.2,b=.75,
        idf='log(1+(N-df+0.5)/(df+0.5))',index_scope='same-team eligible historical pool only',
        representation='English/alphanumeric tokens in title, description, and all evidence; no translation',
        tokenizer='lowercase ASCII words/numbers; sklearn English stop words plus AMI fillers; Porter stemming',
        stop_words=sorted(STOP),query='90-second original discussion, timestamps/speaker markers removed',
        keyword_gate='strict score > 0; zero-score cards excluded',seeds='first two positive BM25 cards',
        graph='existing directed reinforced graph; neutral intent; alpha .85; equal seeds; no vector scores',
        budget='ceil(fraction*N) maximum cards; report actual returned counts',fractions=[.25,.5,.75],
        primary_target='A: R<2 and I>=2',primary_metric='full-pool reading-fraction recall AUC',
        statistics='exact two-sided sign-flip of six team paired AUC means; 10000 team bootstrap',
        labels_hash=digest(RUN/'six_team_v3/labels_joined.csv'),human_validated=False,
        interpretation='Exploratory baseline change after prior results; no new independent confirmation')
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'protocol.json').exists():assert read(OUT/'protocol.json')==config
    else:save(OUT/'protocol.json',config)
    labels=defaultdict(dict)
    with (RUN/'six_team_v3/labels_joined.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):labels[r['query']][r['card']]=dict(R=int(r['R']),I=int(r['I']))
    records={};budgets=[];metrics=[];case_candidates=[]
    for q in read(RUN/'prepared/queries.json'):
        qid=q['query_id'];n=len(labels[qid]);stage=chr(ord(q['meeting_id'][-1])-1)
        gp=RUN/'graph_snapshots'/q['series_id']/(stage+'.json');graph=read(gp)
        assert graph['history_meetings']==q['history_meetings']
        documents={c['card_id']:'\n'.join([c['title'],c['description']]+[e['content'] for e in c['evidence']]) for c in graph['cards']}
        text='\n'.join(re.sub(r'^\[[^\]]+\]\s+[A-D]:\s*','',line) for line in q['query_text'].splitlines())
        scores=bm25(text,documents);full=sorted(scores,key=lambda c:(-scores[c],c));direct=[c for c in full if scores[c]>0]
        indexed=[dict(c,idea_id=c['card_id']) for c in graph['cards']]
        edges=reinforced_edges(graph['edges'],graph['events'],graph['history_meetings'])
        result=retrieve(indexed,edges,direct,intent='neutral',limit=n)
        orders={'BM25':direct,'BM25 + Graph':result['selected_ids']}
        assert set(scores)==set(labels[qid]) and result['seeds']==direct[:2]
        assert all(len(order)==len(set(order)) and set(order)<=set(scores) for order in orders.values())
        records[qid]=dict(query=q,graph_hash=digest(gp),scores=scores,bm25=direct,graph=result,zero_scores=n-len(direct))
        target_sets={'H':{c for c,j in labels[qid].items() if j['R']>=2},'I':{c for c,j in labels[qid].items() if j['I']>=2},'A':{c for c,j in labels[qid].items() if j['R']<2 and j['I']>=2}}
        for t,targets in target_sets.items():
            for method,order in orders.items():
                metrics.append(dict(query=qid,team=q['series_id'],meeting=q['meeting_id'],target=t,method=method,n=n,targets=len(targets),returned=len(order),auc=auc(order,targets,n)))
            # Full-ranking sensitivity includes zero-score tail to isolate the keyword gate.
            complete_graph=retrieve(indexed,edges,full,intent='neutral',limit=n)['selected_ids']
            for method,order in [('BM25 full tail',full),('BM25 graph full tail',complete_graph)]:
                metrics.append(dict(query=qid,team=q['series_id'],meeting=q['meeting_id'],target=t,method=method,n=n,targets=len(targets),returned=len(order),auc=auc(order,targets,n)))
            for fraction in config['fractions']:
                k=math.ceil(n*fraction);a=set(direct[:k]);b=set(orders['BM25 + Graph'][:k])
                common=a&b;go=b-a;bo=a-b
                row=dict(query=qid,team=q['series_id'],meeting=q['meeting_id'],target=t,fraction=fraction,budget=k,n=n,
                    BM25_returned=len(a),graph_returned=len(b),common=len(common&targets),graph_only=len(go&targets),bm25_only=len(bo&targets),
                    bm25_hits=len(a&targets),graph_hits=len(b&targets),target_count=len(targets),net=len(b&targets)-len(a&targets))
                assert row['net']==row['graph_only']-row['bm25_only'];budgets.append(row)
                if t=='A' and fraction==.5 and go&targets:
                    case_candidates.append(dict(query=qid,net=row['net'],extra=sorted(go&targets),lost=sorted(bo&targets),bm25=direct[:k],graph=orders['BM25 + Graph'][:k],budget=k))
    save(OUT/'rankings.json',records);save(OUT/'case_candidates.json',case_candidates)
    csvsave('budgets.csv',budgets);csvsave('auc_by_query.csv',metrics)
    summary={}
    for t in ['H','I','A']:
        teamrows=[]
        for team in config['teams']:
            vals={m:mean(r['auc'] for r in metrics if r['team']==team and r['target']==t and r['method']==m and r['auc'] is not None) for m in ['BM25','BM25 + Graph','BM25 full tail','BM25 graph full tail']}
            teamrows.append(dict(team=team,**vals))
        summary[t]=dict(teams=teamrows,BM25=mean(r['BM25'] for r in teamrows),graph=mean(r['BM25 + Graph'] for r in teamrows),
            inference=paired_test([r['BM25 + Graph']-r['BM25'] for r in teamrows]),
            full_tail_sensitivity=paired_test([r['BM25 graph full tail']-r['BM25 full tail'] for r in teamrows]))
    summary['coverage']=dict(queries=len(records),pairs=sum(len(j) for j in labels.values()),zero_score_queries=sum(r['zero_scores']>0 for r in records.values()),no_keyword_hit_queries=sum(not r['bm25'] for r in records.values()),
        BM25_total_returned=sum(len(r['bm25']) for r in records.values()),graph_total_returned=sum(len(r['graph']['selected_ids']) for r in records.values()))
    save(OUT/'summary.json',summary)
    meetings=sorted({r['meeting'] for r in budgets});meeting_rows=[]
    for t in ['I','A']:
        fig,axes=plt.subplots(3,1,figsize=(16,10),sharex=True)
        for ax,fraction in zip(axes,config['fractions']):
            selected=[r for r in budgets if r['target']==t and r['fraction']==fraction]
            totals={key:[sum(r[key] for r in selected if r['meeting']==m) for m in meetings] for key in ['common','bm25_only','graph_only']}
            x=np.arange(len(meetings));w=.35
            for offset,unique,color,label in [(-w/2,'bm25_only','#4c78a8','BM25 only'),(w/2,'graph_only','#e68a2e','Graph only')]:
                ax.bar(x+offset,totals['common'],w,color='#c9cdd2',label='Both methods' if offset<0 else None)
                ax.bar(x+offset,totals[unique],w,bottom=totals['common'],color=color,label=label)
            ax.set(ylabel='Target query-card pairs',title=f'{fraction:.0%} pool reading budget · '+('All inspiration (I >= 2)' if t=='I' else 'Associative (R < 2, I >= 2)'))
            ax.legend(loc='upper left',fontsize=8,ncol=3);ax.grid(axis='y',alpha=.15)
            for meeting in meetings:
                rr=[r for r in selected if r['meeting']==meeting]
                meeting_rows.append(dict(meeting=meeting,target=t,fraction=fraction,queries=len(rr),**{k:sum(r[k] for r in rr) for k in ['BM25_returned','graph_returned','common','bm25_only','graph_only','bm25_hits','graph_hits','net']}))
        axes[-1].set_xticks(range(len(meetings)));axes[-1].set_xticklabels(meetings,rotation=45,ha='right')
        fig.suptitle('Left bar BM25 · right bar BM25-seeded graph · same gray segment denotes shared targets',fontsize=12)
        fig.tight_layout();export(fig,'meeting_stacked_'+t)
    csvsave('by_meeting.csv',meeting_rows)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
