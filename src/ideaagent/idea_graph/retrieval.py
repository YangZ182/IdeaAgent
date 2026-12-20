"""Directed weighted personalized PageRank over eligible cards."""

import networkx as nx

from .relations import card_id


def _order(seeds, expanded, direct, limit):
    return list(dict.fromkeys([*seeds, *expanded, *direct]))[:limit]


def retrieve(cards, edges, direct_ids, intent="neutral", limit=5):
    indexed = {card_id(card): card for card in cards}
    direct = list(dict.fromkeys(value for value in direct_ids if value in indexed))[:limit]
    seeds = direct[:2]
    result = {"selected_ids": direct, "seeds": seeds, "scores": {}, "paths": {}, "edges": []}
    graph = nx.DiGraph()
    graph.add_nodes_from(indexed)
    for edge in edges:
        if edge["source_id"] in indexed and edge["target_id"] in indexed:
            weight = edge["weight"] * (2.0 if edge["relation"] == intent else 1.0)
            detail = {**edge, "query_weight": weight}
            graph.add_edge(edge["source_id"], edge["target_id"], **detail)
            result["edges"].append(detail)
    if not seeds or not graph.number_of_edges():
        return result
    reachable = set(seeds)
    for seed in seeds:
        reachable.update(nx.descendants(graph, seed))
    if reachable == set(seeds):
        return result
    scores = nx.pagerank(graph, alpha=0.85, personalization={seed: 1 / len(seeds) for seed in seeds}, weight="query_weight")
    expanded = sorted(reachable - set(seeds), key=lambda key: (-scores[key], key))
    selected = _order(seeds, expanded, direct, limit)
    paths = {}
    for target in selected:
        candidates = [nx.shortest_path(graph, seed, target) for seed in seeds if nx.has_path(graph, seed, target)]
        if candidates:
            paths[target] = min(candidates, key=lambda path: (len(path), path))
    return {**result, "selected_ids": selected,
            "scores": {key: value for key, value in scores.items() if key in reachable},
            "paths": paths}
