"""Tests for the keyword search and the merging of both rankings."""

from app.hybrid import FUSION_DEPTH, bm25_ranking, fuse_rankings, tokenize


def test_tokenize_keeps_umlauts_and_programming_languages():
    assert tokenize("Erfahrung mit C++, C# und Lösungen!") == [
        "erfahrung", "mit", "c++", "c#", "und", "lösungen"]


def test_rare_words_count_more():
    texts = {
        "a": "Stelle als Koch. Stelle in Berlin.",
        "b": "Stelle mit Kubernetes und Docker.",
        "c": "Stelle im Lager.",
    }
    # "Stelle" is in every text, "Kubernetes" only in one.
    assert bm25_ranking(texts, "Stelle mit Kubernetes")[0] == "b"
    # Texts without any word of the query are left out.
    assert bm25_ranking(texts, "Pflege") == []
    assert bm25_ranking({}, "Koch") == []


def test_found_by_both_ranks_first():
    vector = ["a", "b", "c", "d"]
    keyword = ["c", "e"]
    # c is in both lists. b and e have the same points, so the vector order decides.
    assert fuse_rankings(vector, keyword) == ["c", "a", "b", "e", "d"]


def test_only_the_top_of_each_list_is_merged():
    vector = [f"v{place}" for place in range(1, 16)]
    # The keyword search finds v15 first, so it moves up from place 15.
    fused = fuse_rankings(vector, ["v15"])
    assert fused == ["v1", "v15"] + vector[1:FUSION_DEPTH] + vector[FUSION_DEPTH:14]
