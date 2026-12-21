"""Tests for the numbers of the job market dashboard. They need no database."""

from datetime import date

import pytest

from app.market import REMOTE_WORDS, city_of, field_stats, job_level, market_stats


def ad(title="Entwickler (m/w/d)", company="Beispiel GmbH", location="Berlin",
       description="Wir suchen dich.", published=None):
    return {"title": title, "company": company, "location": location,
            "description": description, "published": published}


@pytest.mark.parametrize(("title", "level"), [
    ("Werkstudent:in Data Analytics", "student"),
    ("Praktikum im Marketing", "student"),
    ("Junior Python Developer", "junior"),
    ("Berufseinsteiger Vertrieb", "junior"),
    ("Senior Data Engineer", "senior"),
    ("Head of Finance", "senior"),
    ("Teamleitung Pflege", "senior"),
    ("Pflegefachkraft (m/w/d)", "none"),
    # "International" contains "intern", but isn't an internship.
    ("International Sales Manager", "none"),
])
def test_job_level_comes_from_the_title(title, level):
    assert job_level(title) == level


@pytest.mark.parametrize(("location", "city"), [
    ("Munich", "München"),
    ("München", "München"),
    ("Zurich, Zürich, Switzerland", "Zürich"),
    ("Frankfurt am Main, Hessen, Deutschland", "Frankfurt"),
    ("Homeoffice", "remote"),
    ("Remote", "remote"),
])
def test_spellings_of_a_city_count_together(location, city):
    assert city_of(location) == city


@pytest.mark.parametrize(("text", "counts"), [
    ("Homeoffice möglich", True),
    ("Wir bieten mobiles Arbeiten", True),
    ("Hybrid: 3 Tage im Office, 2 Tage remote", True),
    ("Remote-Anteil nur innerhalb der Schweiz", True),
    ("Du arbeitest hybrid", True),
    ("Erfahrung mit Remote Monitoring & Management", False),
    ("Sie betreiben die hybride IT-Infrastruktur", False),
    ("Cloud und hybriden HR Systemlandschaften", False),
])
def test_home_office_words(text, counts):
    assert bool(REMOTE_WORDS.search(text)) is counts


def test_stats_count_ads_skills_places_and_levels():
    stats = market_stats([
        ad("Senior Python Developer", "A GmbH", "Munich", "Python, SQL und Docker. Homeoffice möglich."),
        ad("Werkstudent Data", "A GmbH", "München", "Python und Excel."),
        ad("Koch (m/w/d)", "B GmbH", "Homeoffice", "Kochen für viele Gäste."),
    ])
    assert stats["ads"] == 3 and stats["companies"] == 2
    # The fully remote ad counts, and so does the one that mentions home office.
    assert stats["remote"] == 2
    # Counted once per ad, written properly, sorted by count and then by name.
    assert stats["skills"] == [("Python", 2), ("Docker", 1), ("Excel", 1), ("SQL", 1)]
    assert stats["cities"] == [("München", 2), ("remote", 1)]
    assert stats["levels"] == [["student", 1], ["junior", 0], ["none", 1], ["senior", 1]]
    assert stats["days"] == []  # no dates, so no chart of new ads per day


def test_days_include_days_without_ads():
    stats = market_stats([ad(published=date(2026, 12, 14)), ad(published=date(2026, 12, 16)),
                          ad(published=date(2026, 12, 16))])
    assert stats["days"] == [["2026-12-14", 1], ["2026-12-15", 0], ["2026-12-16", 2]]


def test_days_show_at_most_the_last_30():
    stats = market_stats([ad(published=date(2026, 10, 1)), ad(published=date(2026, 12, 18))])
    assert len(stats["days"]) == 30
    assert stats["days"][0] == ["2026-11-19", 0] and stats["days"][-1] == ["2026-12-18", 1]


class FakeModel:
    """Sure of IT for texts that mention Python, otherwise unsure between the two."""

    classes_ = ["it", "sales"]

    def predict_proba(self, pairs):
        import numpy as np
        return np.array([[0.9, 0.1] if "Python" in text else [0.2, 0.3] for text, _ in pairs])


def test_fields_are_counted_with_the_tested_accuracy():
    saved = {"model": FakeModel(), "report": {"confident": {"accuracy": 0.777}}}
    pairs = [("Python-Entwickler", None), ("Vertrieb", None), ("Python und SQL", None)]
    assert field_stats(pairs, saved) == {"fields": [("it", 2), ("other", 1)], "field_accuracy": 0.777,
                                         "field_report": saved["report"]}


def test_no_fields_before_the_classifier_is_trained(monkeypatch):
    monkeypatch.setattr("app.fields.load", lambda: None)
    assert field_stats([("Python", None)]) == {"fields": [], "field_accuracy": None, "field_report": None}


def test_an_ad_with_several_places_counts_for_the_first():
    assert city_of("Cologne; Dusseldorf") == "Köln"
    assert city_of("Berlin/Remote") == "Berlin"
