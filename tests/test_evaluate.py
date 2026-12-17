"""Tests for the evaluation and its data."""

from app.evaluate import DATA, cited_numbers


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
