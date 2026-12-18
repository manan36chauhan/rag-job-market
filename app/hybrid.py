"""Combine the vector search with a keyword search (hybrid search).

The vector search finds ads with a similar meaning, even if they use other
words. But it can miss a rare exact word such as "Kubernetes" or
"Quereinsteiger". The keyword search, BM25, finds exactly those words, but
nothing else. Hybrid search merges both rankings.

docs/search.js does the same in the browser, so keep both in step.
"""

import math
import re
from collections import Counter
from collections.abc import Mapping

# The usual BM25 values. K1: how fast a word stops counting more when it is
# repeated. B: how much longer texts are held back, as they contain more words.
K1 = 1.2
B = 0.75
# Reciprocal rank fusion: each list gives an ad 1 / (RRF_K + its place).
# 60 is the value from the paper that introduced the method.
RRF_K = 60
# Only the top results of each list are merged. Otherwise an ad that is only
# average in both lists collects points twice and overtakes one that is near
# the top of a single list. 10 is the number of ads the model gets.
FUSION_DEPTH = 10


def tokenize(text: str) -> list[str]:
    """Split a text into lowercase words, keeping "c++" and "c#" together."""
    return re.findall(r"\w[\w+#]*", text.lower())


def keyword_text(title: str, description: str) -> str:
    """The text the keyword search sees. The title counts twice."""
    return f"{title} {title} {description}"


def bm25_ranking(texts: Mapping[str, str], query: str) -> list[str]:
    """Return the keys of the texts that contain a word of the query, best first.

    A word counts more if it appears often in a text, and more if it is rare
    in the other texts (inverse document frequency), so "Kubernetes" counts
    more than "Stelle".
    """
    words = {key: tokenize(text) for key, text in texts.items()}
    if not words:
        return []
    average_length = sum(map(len, words.values())) / len(words) or 1
    # In how many texts each word appears
    document_frequency = Counter(word for text in words.values() for word in set(text))
    # dict.fromkeys removes repeated words but keeps the order, so that the
    # sum below is the same in JavaScript.
    query_words = list(dict.fromkeys(tokenize(query)))

    scores = {}
    for key, text in words.items():
        counts = Counter(text)
        score = 0.0
        for word in query_words:
            if counts[word]:
                found_in = document_frequency[word]
                idf = math.log(1 + (len(words) - found_in + 0.5) / (found_in + 0.5))
                length = 1 - B + B * len(text) / average_length
                score += idf * counts[word] * (K1 + 1) / (counts[word] + K1 * length)
        if score > 0:
            scores[key] = score
    # sorted keeps the input order for equal scores.
    return sorted(scores, key=lambda key: -scores[key])


def fuse_rankings(vector: list[str], keyword: list[str]) -> list[str]:
    """Merge the two rankings with reciprocal rank fusion.

    The ads below FUSION_DEPTH in the vector ranking follow in their order, so
    the result still contains every ad.
    """
    points: dict[str, float] = {}
    for ranking in (vector, keyword):
        for place, key in enumerate(ranking[:FUSION_DEPTH], 1):
            points[key] = points.get(key, 0.0) + 1 / (RRF_K + place)
    fused = sorted(points, key=lambda key: -points[key])
    return fused + [key for key in vector if key not in points]
