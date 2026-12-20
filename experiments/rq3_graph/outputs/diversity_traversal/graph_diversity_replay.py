"""Six-team exploratory replay with frozen historical inputs and fair reranking."""
import csv
import hashlib
import itertools
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import AgglomerativeClustering

from graph_adapter import reinforced_edges, retrieve
from inventory import ROOT, SERIES

RUN = ROOT / 'artifacts/runs/rq3'
OUT = Path(__file__).resolve().parent
GRID = np.linspace(0, 1, 11)
FACETS = {
    'interaction': (r'按键|按钮|菜单|摇杆|滚轮|触摸|语音|选台|界面|编程|显示|频道|交互|操作', r'button|keypad|key\b|menu|joystick|wheel|touch|voice|channel|volume|screen|display|interface|programming|navigation'),
    'electronics': (r'电池|充电|供电|芯片|红外|信号|通信|网络|电能|动力|存储|USB', r'batter|charg|power|chip|infrared|signal|wireless|circuit|energy|solar|memory|usb|internet'),
    'industrial_design': (r'外壳|造型|形态|尺寸|形状|人体工学|颜色|配色|材料|橡胶|塑料|握持|结构', r'shape|form factor|shell|casing|material|rubber|plastic|colour|color|ergonomic|hand shape|grip|style|appearance'),
    'safety_recovery': (r'防丢|找回|寻找|定位|遗失|丢失|儿童|锁定|误按|锁功能|防摔|防误', r'lost|lose|find the remote|locat|track|child|lock|accidental|drop|break'),
    'market_accessibility': (r'老年|残障|易用|易学|用户群|成本|市场|品牌|企业形象|价格|标志', r'elder|disabled|accessib|market|cost|price|brand|logo|customer|target group|usability'),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def csv_save(name, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def facets(text, language):
    return {name for name, patterns in FACETS.items() if re.search(patterns[language], text, re.I)}


def rank_score(scores):
    return {card: rank for rank, card in enumerate(sorted(scores, key=lambda c: (-scores[c], c)), 1)}


def rerank(ids, relevance, lam, redundancy=None, aspects=None):
    selected = [ids[0]]
    while len(selected) < min(3, len(ids)):
        if aspects is not None:
            # Uniform aspect priors and binary cluster posterior.
            covered = set(aspects[selected])
            prior = 1 / len(set(aspects))
            objective = [(1-lam)*relevance[i] + lam*prior*(aspects[i] not in covered) for i in range(len(ids))]
        else:
            objective = (1-lam)*relevance - lam*redundancy[:, selected].max(axis=1)
        selected.append(max((i for i in ids if i not in selected), key=lambda i: (objective[i], -i)))
    return selected


def alpha_gain(order, qualified):
    seen = defaultdict(int)
    gain = 0.
    for j, i in enumerate(order):
        gain += sum(.5 ** seen[a] for a in qualified[i]) / math.log2(j+2)
        for a in qualified[i]:
            seen[a] += 1
    return gain


def ideal_alpha(qualified, k=3):
    return max((alpha_gain(o, qualified) for o in itertools.permutations(range(len(qualified)), min(k, len(qualified)))), default=0.)


def metrics(order, labels, qualified, strict, denominator, strict_denominator):
    n = len(order)
    exposed = set().union(*(qualified[i] for i in order))
    strict_exposed = set().union(*(strict[i] for i in order))
    available = set().union(*qualified)
    available_strict = set().union(*strict)
    relevance_grades = [r for r, _ in labels]
    return dict(R=np.mean([labels[i][0] for i in order]), I=np.mean([labels[i][1] for i in order]),
                R_ndcg=retrieval_metrics(order, relevance_grades, len(order))['ndcg'] or 0.,
                serendipity=sum(i >= 3 and labels[i][1] >= 2 for i in order)/n,
                alpha_ndcg=alpha_gain(order, qualified)/denominator if denominator else 0.,
                s_recall=len(exposed)/len(available) if available else 0.,
                strict_alpha_ndcg=alpha_gain(order, strict)/strict_denominator if strict_denominator else 0.,
                strict_s_recall=len(strict_exposed)/len(available_strict) if available_strict else 0.,
                strict_serendipity=sum(i >= 3 and bool(strict[i]) for i in order)/n,
                breadth=len(strict_exposed))


def retrieval_metrics(order, grades, k):
    positives = sum(g >= 2 for g in grades)
    dcg = lambda values: sum((2**g-1)/math.log2(i+2) for i,g in enumerate(values[:k]))
    ideal = dcg(sorted(grades, reverse=True))
    return dict(recall=sum(grades[i]>=2 for i in order[:k])/positives if positives else None,
                ndcg=dcg([grades[i] for i in order])/ideal if ideal else None)


def macro(rows, metric):
    means = [np.mean([r[metric] for r in rows if r['team']==team and r[metric] is not None]) for team in SERIES if any(r['team']==team and r[metric] is not None for r in rows)]
    return float(np.mean(means)) if means else None


def paired(rows_a, rows_b, metric):
    deltas = [macro([r for r in rows_a if r['team']==t], metric)-macro([r for r in rows_b if r['team']==t], metric) for t in SERIES]
    observed = np.mean(deltas)
    null = [np.mean(np.asarray(signs)*deltas) for signs in itertools.product([-1,1], repeat=6)]
    return dict(delta=float(observed), p=float(np.mean(np.abs(null)>=abs(observed)-1e-12)), team_deltas=dict(zip(SERIES,deltas)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    label_path = RUN/'six_team_v3/labels_joined.csv'
    labels = defaultdict(dict)
    with label_path.open(encoding='utf-8-sig') as stream:
        for row in csv.DictReader(stream):
            labels[row['query']][row['card']] = (int(row['R']),int(row['I']))
    bm = read(RUN/'bm25_graph/rankings.json')
    assert len(bm)==len(labels)==200 and sum(map(len,labels.values()))==1927
    cache = {}
    for path in (RUN/'cache/embeddings').glob('*.json'):
        entry = read(path)
        if entry['kind']=='passage':
            cache[tuple(entry['utterances'])] = path.with_suffix('.npy')
    rows, traversal, saved, budgets, domain_rows = [], [], {}, [], []
    hashes = {str(label_path.relative_to(ROOT)):hashlib.sha256(label_path.read_bytes()).hexdigest()}
    rng = np.random.default_rng(42)
    for qid, record in bm.items():
        q = record['query']; team=q['series_id']
        assert team in SERIES
        path=RUN/'graph_snapshots'/team/(chr(ord(q['meeting_id'][-1])-1)+'.json')
        graph=read(path)
        assert graph['history_meetings']==q['history_meetings']
        hashes[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
        vector_path=RUN/'results/rankings'/q['split']/(qid+'.json')
        vector_record=read(vector_path)
        assert vector_record['graph_hash']==hashes[str(path.relative_to(ROOT))]==record['graph_hash']
        br=rank_score(record['scores']); vr=rank_score(vector_record['vector_scores'])
        assert set(br)==set(vr)==set(labels[qid])
        ids=sorted(br,key=lambda c:(-(1/(60+br[c])+1/(60+vr[c])),c)); n=len(ids)
        cards={c['card_id']:c for c in graph['cards']}
        raw=np.array([1/(60+br[c])+1/(60+vr[c]) for c in ids])
        rel=(raw-raw.min())/(raw.max()-raw.min()) if np.ptp(raw) else np.ones(n)
        embeddings=np.array([np.load(cache[tuple([cards[c]['title'],cards[c]['description']]+[e['content'] for e in cards[c]['evidence']])],allow_pickle=False) for c in ids])
        cosine=np.clip((embeddings@embeddings.T+1)/2,0,1)
        aspect=AgglomerativeClustering(n_clusters=min(4,n),metric='cosine',linkage='average').fit_predict(embeddings) if n>1 else np.zeros(n,dtype=int)
        # Evaluation tags are lexical task proxies, independent of retrieval and clustering.
        card_facets=[facets(cards[c]['title'],0) for c in ids]
        qfacets=facets(q['query_text'],1)
        grades=[labels[qid][c] for c in ids]
        qualified=[a if i>=2 else set() for a,(r,i) in zip(card_facets,grades)]
        strict=[a-qfacets if i>=2 and r<2 and qfacets else set() for a,(r,i) in zip(card_facets,grades)]
        d=ideal_alpha(qualified); sd=ideal_alpha(strict)
        domain_rows.append(dict(query=qid,team=team,current_facets='|'.join(sorted(qfacets)),qualified_facets=len(set().union(*qualified)),strict_facets=len(set().union(*strict)),known_card_facets=sum(bool(a) for a in card_facets),n=n))
        edges=reinforced_edges(graph['edges'],graph['events'],graph['history_meetings'])
        matrix=np.zeros((n,n)); index={c:i for i,c in enumerate(ids)}
        for e in edges:
            i,j=index[e['source_id']],index[e['target_id']]
            matrix[i,j]=max(matrix[i,j],e['weight']);matrix[j,i]=max(matrix[j,i],e['weight'])
        base=list(range(min(n,3))); orders={}
        for method in ['MMR','xQuAD','Graph']:
            for lam in GRID:
                order=rerank(list(range(n)),rel,lam, redundancy=cosine if method=='MMR' else matrix, aspects=aspect if method=='xQuAD' else None)
                assert order[0]==0 and len(set(order))==len(base)
                result=metrics(order,grades,qualified,strict,d,sd)
                rows.append(dict(query=qid,team=team,method=method,lam=round(float(lam),1),**result))
                orders[f'{method}:{lam:.1f}']=[ids[i] for i in order]
        rows.append(dict(query=qid,team=team,method='RRF',lam=0.,**metrics(base,grades,qualified,strict,d,sd)))
        # Fixed full-diversification graph point. Conditional rank-cost random control.
        chosen=[index[c] for c in orders['Graph:1.0']]
        eligible=[(0,*pair) for pair in itertools.combinations(range(1,n),len(base)-1)]
        replacements=len(set(chosen)-set(base)); cost=sum(chosen)
        matched=[o for o in eligible if len(set(o)-set(base))==replacements and sum(o)==cost]
        assert matched
        actual=metrics(chosen,grades,qualified,strict,d,sd)
        random_values=[metrics(o,grades,qualified,strict,d,sd) for o in matched]
        # Permute card-node identity within source meeting (not the unavailable original rank-bin protocol).
        groups=defaultdict(list)
        for i,c in enumerate(ids): groups[cards[c]['meeting_id']].append(i)
        simulations=[]
        for _ in range(199):
            perm=np.arange(n)
            for group in groups.values(): perm[group]=rng.permutation(group)
            order=rerank(list(range(n)),rel,1.,redundancy=matrix[np.ix_(perm,perm)])
            simulations.append(metrics(order,grades,qualified,strict,d,sd)['strict_alpha_ndcg'])
        budgets.append(dict(query=qid,team=team,actual=actual['strict_alpha_ndcg'],matched=float(np.mean([v['strict_alpha_ndcg'] for v in random_values])),shuffled=float(np.mean(simulations)),matched_options=len(matched)))
        seeds=ids[:2]; neighbors={}
        for e in edges:
            if e['source_id'] in seeds and e['target_id'] not in seeds:
                dest=e['target_id']; neighbors[dest]=max(neighbors.get(dest,0),e['weight'])
        direct=list(range(n)); one=[index[c] for c in dict.fromkeys(seeds+sorted(neighbors,key=lambda c:(-neighbors[c],index[c]))+ids)]
        ppr=retrieve([dict(cards[c],idea_id=c) for c in ids],edges,ids,intent='neutral',limit=n)
        ppr_order=[index[c] for c in ppr['selected_ids']]
        unweighted=retrieve([dict(cards[c],idea_id=c) for c in ids],[dict(e,weight=1.) for e in edges],ids,intent='neutral',limit=n)
        # Graph-blind low-BM25 endpoint subset, a lexical difficulty diagnostic rather than bridge gold.
        relevant=[r for r,i in grades]; weak=[r if br[c]>math.ceil(n/2) else 0 for c,(r,i) in zip(ids,grades)]
        for name, order in [('Hybrid',direct),('One-hop',one),('PPR',ppr_order),('Uniform PPR',[index[c] for c in unweighted['selected_ids']])]:
            for target, g in [('R',relevant),('low_BM25_R',weak)]:
                for k in (1,3,5):
                    traversal.append(dict(query=qid,team=team,method=name,target=target,k=k,**retrieval_metrics(order,g,k)))
        saved[qid]=dict(ids=ids,orders=orders,card_facets=[sorted(x) for x in card_facets],query_facets=sorted(qfacets),hybrid=ids,one_hop=[ids[i] for i in one],ppr=ppr['selected_ids'],ppr_paths=ppr['paths'],uniform_ppr=unweighted['selected_ids'])
    csv_save('diversity_by_query.csv',rows);csv_save('traversal_by_query.csv',traversal);csv_save('facet_coverage.csv',domain_rows);csv_save('conditional_controls.csv',budgets);save('rankings.json',saved);save('input_hashes.json',hashes)
    measures=['R','I','R_ndcg','alpha_ndcg','s_recall','serendipity','strict_alpha_ndcg','strict_s_recall','strict_serendipity','breadth']
    curve=[]
    for method in ['RRF','MMR','xQuAD','Graph']:
        for lam in ([0.] if method=='RRF' else GRID):
            subset=[r for r in rows if r['method']==method and r['lam']==round(float(lam),1)]
            curve.append(dict(method=method,lam=round(float(lam),1),**{m:macro(subset,m) for m in measures}))
    csv_save('frontier.csv',curve)
    chosen_rows=[]; selection=[]
    for cap in [0.,.05,.1,.2]:
        for team in SERIES:
            training=[r for r in rows if r['team']!=team]; base=macro([r for r in training if r['method']=='RRF'],'R')
            for method in ['MMR','xQuAD','Graph']:
                candidates=[]
                for lam in GRID:
                    part=[r for r in training if r['method']==method and r['lam']==round(float(lam),1)]
                    if macro(part,'R')>=base*(1-cap)-1e-12: candidates.append((macro(part,'alpha_ndcg'),macro(part,'R'),-float(lam)))
                best=round(-max(candidates)[2],1)
                selection.append(dict(cap=cap,team=team,method=method,lam=best))
                chosen_rows.extend(dict(r,cap=cap) for r in rows if r['team']==team and r['method']==method and r['lam']==best)
    csv_save('crossfit_parameters.csv',selection);csv_save('crossfit_by_query.csv',chosen_rows)
    crossfit=[dict(cap=cap,method=m,**{key:macro([r for r in chosen_rows if r['cap']==cap and r['method']==m],key) for key in measures}) for cap in [0.,.05,.1,.2] for m in ['MMR','xQuAD','Graph']]
    csv_save('crossfit_summary.csv',crossfit)
    comparisons=[]
    for m in ['MMR','xQuAD']:
        for metric in ['alpha_ndcg','strict_alpha_ndcg']:
            comparisons.append(dict(baseline=m,metric=metric,**paired([r for r in chosen_rows if r['cap']==.1 and r['method']=='Graph'],[r for r in chosen_rows if r['cap']==.1 and r['method']==m],metric)))
    for j,item in enumerate(sorted(comparisons,key=lambda r:r['p'])):
        item['holm_p']=min(1.,max(x['p']*(len(comparisons)-i) for i,x in enumerate(sorted(comparisons,key=lambda r:r['p'])[:j+1])))
    save('paired_comparisons.json',comparisons)
    summary=[dict(method=m,target=t,k=k,**{key:macro([r for r in traversal if r['method']==m and r['target']==t and r['k']==k],key) for key in ['recall','ndcg']}) for m in ['Hybrid','One-hop','PPR','Uniform PPR'] for t in ['R','low_BM25_R'] for k in [1,3,5]]
    csv_save('traversal_summary.csv',summary)
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    for ax, metric, display in zip(axes,['alpha_ndcg','strict_alpha_ndcg','serendipity'],['α-nDCG@3','Cross-facet α-nDCG@3','Serendipity@3']):
        for method in ['RRF','MMR','xQuAD','Graph']:
            sub=[r for r in curve if r['method']==method]; ax.scatter([r['R'] for r in sub],[r[metric] for r in sub],label=method,s=18)
            frontier=[r for r in sub if not any(o['R']>=r['R'] and o[metric]>=r[metric] and (o['R']>r['R'] or o[metric]>r[metric]) for o in sub)]
            frontier.sort(key=lambda r:r['R']); ax.plot([r['R'] for r in frontier],[r[metric] for r in frontier],lw=1)
        ax.set(xlabel='Mean direct relevance (R)',ylabel=display);ax.grid(alpha=.2)
    axes[0].legend(frameon=False);fig.tight_layout();fig.savefig(OUT/'pareto.pdf');fig.savefig(OUT/'pareto.png',dpi=180);plt.close(fig)
    save('protocol.json',dict(teams=SERIES,grid=GRID.tolist(),rrf_constant=60,facet_rules=FACETS,facet_labels='reconstructed lexical proxy; graph and ranking blind; no human validation',graph='symmetrized maximum original reinforced edge weight; MMR-form penalty',xquad='four or fewer agglomerative cosine clusters, uniform aspects',alpha=.5,ideal='exact unrestricted top-three order',empty='zero for no available facet, strict zero for unknown query facet',serendipity='fraction outside RRF top three and I>=2',control='fixed graph lambda 1; exact conditional rank sum/replacement mean; 199 per-window within-meeting identity shuffles, descriptive',crossfit='six leave-one-team-out; team-macro alpha optimum at relative R budget',bridge_gold='unavailable; existing R plus low-BM25-R diagnostic only'))
    print('complete',len(rows),len(traversal),len(saved))


if __name__=='__main__':
    main()
