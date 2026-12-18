"""Tests for the evaluation and its data."""

from app.evaluate import DATA, MINIMUMS, cited_numbers, worse_than_minimums


def test_cited_numbers():
    assert cited_numbers("Koch (m/w/d) [1], Bäcker [2, 3] und [1]") == {1, 2, 3}
    assert cited_numbers("Nichts gefunden.") == set()


def test_expected_ads_exist():
    ids = [ad["id"] for ad in DATA["ads"]]
    assert len(ids) == len(set(ids))
    for case in DATA["questions"]:
        assert set(case["expected"]) <= set(ids), case["question"]
    for case in DATA["profiles"]:
        assert case["expected"] in ids


def test_worse_results_are_reported():
    assert worse_than_minimums(dict(MINIMUMS)) == []
    better = {name: minimum + 1 for name, minimum in MINIMUMS.items()}
    assert worse_than_minimums(better) == []
    worse = {**MINIMUMS, "search top 5": MINIMUMS["search top 5"] - 1}
    assert worse_than_minimums(worse) == [
        f"search top 5: {MINIMUMS['search top 5'] - 1}, expected at least {MINIMUMS['search top 5']}"]
