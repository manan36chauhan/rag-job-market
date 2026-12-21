"""Tests for the evaluation with real ads, without a database or a language model."""

import pytest

from app import evaluate_real
from app.evaluate_real import QUESTIONS, agreement, hit_rate, judge_pool, load_judgments, ndcg, sample

FITS = {"a": "yes", "b": "yes", "c": "partly", "d": "no"}


@pytest.fixture(autouse=True)
def own_file(monkeypatch, tmp_path):
    """Never touch the real decisions."""
    monkeypatch.setattr(evaluate_real, "JUDGMENTS_FILE", tmp_path / "judgments.json")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")


def test_questions_are_unique():
    assert len(set(QUESTIONS)) == len(QUESTIONS)


def test_hit_rate_compares_with_what_was_possible():
    # Only two ads fit, so two of the first three are a perfect result.
    assert hit_rate(["a", "d", "b"], FITS, 3) == 1
    assert hit_rate(["a", "d", "c", "b"], FITS, 3) == 0.5


def test_ndcg_rewards_good_ads_near_the_top():
    assert ndcg(["a", "b", "c", "d"], FITS) == pytest.approx(1)
    assert 0 < ndcg(["d", "c", "b", "a"], FITS) < 1
    assert ndcg(["d", "unknown"], FITS) == 0


def test_agreement_removes_chance():
    assert agreement([("yes", "yes"), ("no", "no")]) == (1, 1)
    # Always saying "no" agrees in half of the cases, but only by chance.
    assert agreement([("no", "yes"), ("no", "no")]) == (0.5, 0)
    assert agreement([("no", "no")]) == (1, 1)


def test_only_new_ads_are_judged(monkeypatch):
    asked = []

    def fake_judge(question, ad):
        asked.append(ad[0])
        if ad[0] == "broken":
            raise ValueError
        return {"fits": "yes", "reason": ""}

    monkeypatch.setattr(evaluate_real, "judge", fake_judge)
    judgments = load_judgments()
    pool = {"u1": ("first",), "u2": ("broken",)}
    assert judge_pool("q", pool, judgments) == {"u1": "yes"}
    # The decision was saved, so only the ad without one is tried again.
    judge_pool("q", pool, load_judgments())
    assert asked == ["first", "broken", "broken"]


def test_a_new_model_makes_old_decisions_invalid(monkeypatch):
    judgments = load_judgments()
    judgments["model"] = {"q": {"u": {"fits": "yes", "reason": ""}}}
    judgments["person"] = {"q": {"u": "no"}}
    evaluate_real.save_judgments(judgments)
    monkeypatch.setenv("OLLAMA_MODEL", "other-model")
    assert load_judgments()["model"] == {}
    assert load_judgments()["person"] == {"q": {"u": "no"}}


def test_sample_is_repeatable_and_mixed():
    ads = {f"{fits}{n}": {"fits": fits, "reason": ""} for fits in ("yes", "partly", "no") for n in range(20)}
    chosen = sample({"model": {"q": ads}})
    assert chosen == sample({"model": {"q": ads}})
    assert [sum(url.startswith(fits) for _, url in chosen) for fits in ("yes", "partly", "no")] == [10, 10, 10]
