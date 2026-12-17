"""Checks that the online demo uses the same data and settings as the project."""

import json

from app.evaluate import DATA
from app.export_demo import OUTPUT, export_settings
from app.rag import NO_ANSWER

# If one of these tests fails, run: python -m app.export_demo (see the README)
DEMO = json.loads(OUTPUT.read_text(encoding="utf-8"))


def test_settings_are_up_to_date():
    assert DEMO["settings"] == export_settings()


def test_ads_are_up_to_date():
    ads = [{key: value for key, value in ad.items() if key != "vectors"} for ad in DEMO["ads"]]
    assert ads == DATA["ads"]


def test_every_question_has_an_answer():
    assert [a["question"] for a in DEMO["answers"]] == [q["question"] for q in DATA["questions"]]
    assert all(a["answer"] != NO_ANSWER for a in DEMO["answers"])
