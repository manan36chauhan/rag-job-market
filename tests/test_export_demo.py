"""Checks that the online demo uses the same data and settings as the project."""

import json

from app.evaluate import DATA
from app.export_demo import DASHBOARD, DASHBOARD_COPY, OUTPUT, QUESTIONS_EN, export_settings
from app.market import market_stats
from app.rag import NO_ANSWERS

# If one of these tests fails, run: python -m app.export_demo (see the README)
DEMO = json.loads(OUTPUT.read_text(encoding="utf-8"))


def test_settings_are_up_to_date():
    assert DEMO["settings"] == export_settings()


def test_ads_are_up_to_date():
    ads = [{key: value for key, value in ad.items() if key != "vectors"} for ad in DEMO["ads"]]
    assert ads == DATA["ads"]


def test_every_question_has_an_answer_in_both_languages():
    questions = [q["question"] for q in DATA["questions"]]
    assert [a["question"] for a in DEMO["answers"]["de"]] == questions
    assert [a["question"] for a in DEMO["answers"]["en"]] == [QUESTIONS_EN[q] for q in questions]
    for language in ("de", "en"):
        assert all(a["answer"] not in NO_ANSWERS.values() for a in DEMO["answers"][language])


def test_market_numbers_are_up_to_date():
    # json turns the [name, count] pairs into lists, as the web page receives them.
    # The job fields need the trained classifier, which the tests don't have.
    counted = {key: value for key, value in DEMO["market"].items()
               if key not in ("fields", "field_accuracy", "field_report")}
    assert counted == json.loads(json.dumps(market_stats(DATA["ads"])))


def test_demo_uses_the_same_charts_as_the_web_page():
    assert DASHBOARD_COPY.read_text("utf-8") == DASHBOARD.read_text("utf-8")
