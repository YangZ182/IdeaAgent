"""Re-score fixed crossfit selections using the earlier 50-window repeats."""
import csv
from collections import defaultdict

from graph_diversity_replay import RUN, OUT, read, metrics, ideal_alpha, macro, csv_save


def main():
    original = defaultdict(dict)
    with (RUN/'six_team_v3/labels_joined.csv').open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            original[r['query']][r['anonymous_card']] = r['card']
    repeats = defaultdict(dict)
    with (RUN/'six_team_v3/repeat_paired_scores.csv').open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            card=original[r['query']][r['card']]
            repeats[r['query']][card]=[(int(r['R1']),int(r['I1'])),(int(r['R2']),int(r['I2']))]
    rankings = read(OUT/'rankings.json')
    with (OUT/'crossfit_parameters.csv').open(encoding='utf-8-sig') as stream:
        parameters={(r['team'],r['method']):float(r['lam']) for r in csv.DictReader(stream) if float(r['cap'])==.1}
    results=[]
    for query, pairs in repeats.items():
        record=rankings[query]; ids=record['ids']; assert set(ids)==set(pairs)
        team=query[:6]
        for repetition in (0,1):
            labels=[pairs[c][repetition] for c in ids]
            facets=[set(a) for a in record['card_facets']]; current=set(record['query_facets'])
            qualified=[a if i>=2 else set() for a,(r,i) in zip(facets,labels)]
            strict=[a-current if i>=2 and r<2 and current else set() for a,(r,i) in zip(facets,labels)]
            d,sd=ideal_alpha(qualified),ideal_alpha(strict)
            for method in ['RRF','MMR','xQuAD','Graph']:
                order=list(range(min(3,len(ids)))) if method=='RRF' else [ids.index(c) for c in record['orders'][f'{method}:{parameters[team,method]:.1f}']]
                results.append(dict(query=query,team=team,method=method,repetition=repetition+1,**metrics(order,labels,qualified,strict,d,sd)))
    csv_save('repeat_sensitivity_by_query.csv',results)
    summary=[dict(method=m,repetition=r,**{key:macro([v for v in results if v['method']==m and v['repetition']==r],key) for key in ['R','alpha_ndcg','strict_alpha_ndcg','s_recall','serendipity']}) for m in ['RRF','MMR','xQuAD','Graph'] for r in (1,2)]
    csv_save('repeat_sensitivity_summary.csv',summary)
    print('repeat sensitivity:',len(repeats),'windows')


if __name__=='__main__':
    main()
