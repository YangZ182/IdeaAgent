"""Controlled graph ablations using the production retrieval function."""
import sys
from inventory import SOURCE
sys.path.insert(0,str(SOURCE/'src'))
from ideaagent.idea_graph.retrieval import retrieve


def reinforced_edges(edges, events, history_meetings):
    counts={}
    for event in events:
        if event['meeting_id'] not in history_meetings:
            continue
        assert event['source_id'] != event['target_id']
        pair=tuple(sorted([event['source_id'],event['target_id']]))
        counts.setdefault(pair,set()).add(event['meeting_id'])
    result=[]
    for edge in edges:
        pair=tuple(sorted([edge['source_id'],edge['target_id']]))
        count=len(counts.get(pair,set()))
        result.append(dict(edge,weight=min(1.0,edge['base_weight']+0.10*count),reinforcement_count=count))
    return result


def rank_methods(cards, edges, direct_ids, intent, events, history_meetings):
    assert len(direct_ids)==len(set(direct_ids))
    assert set(direct_ids)=={c['card_id'] for c in cards}
    assert all(c['meeting_id'] in history_meetings for c in cards)
    indexed=[dict(c,idea_id=c['card_id']) for c in cards]
    static=[dict(e,weight=e['base_weight']) for e in edges]
    dynamic=reinforced_edges(edges,events,history_meetings)
    results={'vector':dict(selected_ids=direct_ids,seeds=direct_ids[:2],scores={},paths={},edges=[])}
    for name, graph, query_intent in [('static_graph',static,'neutral'),('intent_graph',static,intent),('ideaagent',dynamic,intent)]:
        results[name]=retrieve(indexed,graph,direct_ids,intent=query_intent,limit=len(cards))
        assert set(results[name]['selected_ids'])==set(direct_ids)
    return results
