"""Deterministic prefiltering of Idea Card pairs for relation judging.

Similarity is character-bigram Jaccard over the normalized idea text (Chinese
characters are split into bigrams directly; whitespace is normalized first).
Pairs are selected greedily in descending similarity order with ties broken by
meeting_id, keeping every card to at most ``limit`` partners. That bounds the
returned undirected pairs to ``len(cards) * limit // 2`` (84 for 21 cards and
``limit=8``), so relation judging stays within budget.

The function is pure and deterministic: no randomness, no model calls, and
identical inputs always produce identical results.
"""

from itertools import combinations


def _text(card):
    idea = card.get("idea")
    if isinstance(idea, str) and idea.strip():
        return idea
    summary = card.get("summary")
    if isinstance(summary, str) and summary.strip():
        return summary
    return ""


def _bigrams(text):
    normalized = " ".join(text.split())
    if len(normalized) < 2:
        return set()
    return {normalized[index:index + 2] for index in range(len(normalized) - 1)}


def _similarity(first, second):
    first_bigrams = _bigrams(first)
    second_bigrams = _bigrams(second)
    if not first_bigrams or not second_bigrams:
        return 0.0
    return len(first_bigrams & second_bigrams) / len(first_bigrams | second_bigrams)


def _ordered(first, second):
    if first["meeting_id"] <= second["meeting_id"]:
        return (first, second)
    return (second, first)


def rank_pairs(cards, limit=8):
    cards = list(cards)
    if len(cards) < 2:
        return []
    scored = []
    for first, second in combinations(cards, 2):
        first, second = _ordered(first, second)
        similarity = _similarity(_text(first), _text(second))
        scored.append((similarity, first["meeting_id"], second["meeting_id"], first, second))
    if limit <= 0:
        scored.sort(key=lambda item: (item[1], item[2]))
        return [(item[3], item[4]) for item in scored]
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    selected = []
    degree = {}
    for similarity, first_id, second_id, first, second in scored:
        if degree.get(first_id, 0) >= limit or degree.get(second_id, 0) >= limit:
            continue
        degree[first_id] = degree.get(first_id, 0) + 1
        degree[second_id] = degree.get(second_id, 0) + 1
        selected.append((first, second))
    selected.sort(key=lambda pair: (pair[0]["meeting_id"], pair[1]["meeting_id"]))
    return selected
