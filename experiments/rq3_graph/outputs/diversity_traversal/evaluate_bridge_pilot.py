"""Evaluate text-judged bridge pilot only after its qrels have been saved."""
import csv
import json
from pathlib import Path

from graph_diversity_replay import OUT, retrieval_metrics


def main():
    qrels = json.loads(Path(__file__).with_name('bridge_pilot_qrels.json').read_text(encoding='utf-8'))
    rankings = json.loads((OUT/'rankings.json').read_text(encoding='utf-8'))
    rows = []
    for qid,pairs in qrels['queries'].items():
        record = rankings[qid]
        assert all(p['bridge'] in record['ids'] and p['target'] in record['ids'] for p in pairs)
        grades = [2 if any(p['target']==c for p in pairs) else 0 for c in record['ids']]
        for method in ['hybrid','one_hop','ppr','uniform_ppr']:
            order = record[method]
            for k in [3,5]:
                result=retrieval_metrics([record['ids'].index(c) for c in order],grades,k)
                rows.append(dict(query=qid,method=method,k=k,pairs=len(pairs),**result,
                                 pair_recall=sum(p['bridge'] in order[:k] and p['target'] in order[:k] for p in pairs)/len(pairs) if pairs else None))
    with (OUT/'bridge_pilot.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print('pilot:',len(qrels['queries']),'windows;',len(rows),'rows')


if __name__=='__main__':
    main()
