"""Sort the best search results again with a cross-encoder (reranking).

The embedding model turns the question and each passage into vectors
separately, and the search compares the vectors. A cross-encoder reads the
question and a passage together, so it can check whether the passage really
answers the question. That is more accurate, but too slow for all ads, so it
only sorts the top results of the hybrid search again.
"""

from collections.abc import Iterable

from sentence_transformers import CrossEncoder

# Small and multilingual (German, English and others), fast enough on a CPU.
MODEL_NAME = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
# A fixed version, so that a change on Hugging Face can't change the results.
MODEL_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
# How many results of the hybrid search are sorted again. Twice the 10 ads the
# model gets, so that a good ad from places 11 to 20 can still move up.
CANDIDATES = 20

_model = None


def load_model() -> CrossEncoder:
    """Load the model at the first use, so commands that don't rerank start faster."""
    global _model
    if _model is None:
        _model = CrossEncoder(MODEL_NAME, revision=MODEL_REVISION, device="cpu")
    return _model


def best_scores(scored_passages: Iterable[tuple[str, float]]) -> dict[str, float]:
    """Return the score of each ad's best passage. Keys are the ads' urls."""
    best: dict[str, float] = {}
    for url, score in scored_passages:
        best[url] = max(score, best.get(url, score))
    return best


def rerank(question: str, ads: list[tuple], passages: list[tuple[str, str]]) -> list[tuple]:
    """Sort the ads by their best passage, as judged by the cross-encoder.

    ads are rows from search_jobs, passages are (url, text) pairs of those ads.
    A long ad is split into passages, because the model reads 512 tokens at most.
    """
    if not passages:
        return ads
    scores = load_model().predict([(question, text) for _, text in passages], batch_size=32)
    best = best_scores(zip([url for url, _ in passages], map(float, scores)))
    # sorted keeps the hybrid order for equal scores. Ads without passages go last.
    return sorted(ads, key=lambda ad: -best.get(ad[3], float("-inf")))
