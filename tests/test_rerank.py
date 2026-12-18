"""Tests for the reranker, with a fake model instead of the real one."""

import app.rerank
from app.rerank import best_scores, rerank


def ad(url):
    return ("Titel", "Firma", "Berlin", url, "Text", 0.5)


def test_an_ad_counts_with_its_best_passage():
    assert best_scores([("a", 0.1), ("b", 0.5), ("a", 0.9), ("a", -2.0)]) == {"a": 0.9, "b": 0.5}


def test_ads_are_sorted_by_the_model(monkeypatch):
    class FakeModel:
        def predict(self, pairs, batch_size):
            # Scores how often "Kubernetes" appears in the passage.
            return [text.count("Kubernetes") for _, text in pairs]

    monkeypatch.setattr(app.rerank, "load_model", FakeModel)
    ads = [ad("a"), ad("b"), ad("c")]
    passages = [("a", "Büro"), ("b", "Kubernetes"), ("b", "Kubernetes und Kubernetes"), ("c", "Kubernetes")]
    assert [found[3] for found in rerank("Kubernetes?", ads, passages)] == ["b", "c", "a"]


def test_nothing_to_score_keeps_the_order():
    ads = [ad("a"), ad("b")]
    assert rerank("Frage", ads, []) == ads
