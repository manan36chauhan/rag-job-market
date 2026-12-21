"""Checks that the online demo uses the same data and settings as the project."""

import json
import re

from app.evaluate import DATA
from app.export_demo import (OUTPUT, QUESTIONS_EN, SHARED, SHARED_FILES, WEB_DATA, export_settings,
                             web_problem)
from app.market import market_stats
from app.rag import NO_ANSWERS
from app.web_search import WebResult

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


def test_demo_uses_the_same_look_and_scripts_as_the_web_page():
    for name in SHARED_FILES:
        assert (OUTPUT.parent / name).read_text("utf-8") == (SHARED / name).read_text("utf-8"), name


def test_pages_load_nothing_from_other_servers():
    # Fonts or styles from elsewhere would send visitors' addresses there
    # as soon as the page opens. The demo loads its model only after a click.
    for page in (SHARED / "index.html", OUTPUT.parent / "index.html", SHARED / "theme.css"):
        text = page.read_text("utf-8")
        assert not re.search(r"""(?:<link[^>]*href|src|@import|url\()\W{0,3}https?:""", text), page


def test_web_examples_are_made_up_and_good():
    made_up = {page["url"]: page for page in WEB_DATA["pages"]}
    # example.org is reserved for examples, so no real site is named.
    assert all(url.split("/")[2].endswith(".example.org") for url in made_up)
    for language in ("de", "en"):
        recorded = DEMO["web"]["answers"][language]
        assert [r["question"] for r in recorded] == [q[language] for q in WEB_DATA["questions"]]
        for record, case in zip(recorded, WEB_DATA["questions"]):
            assert all(made_up[page["url"]] == page for page in record["pages"])
            pages = [WebResult(**page) for page in record["pages"]]
            assert web_problem(record["answer"], pages, case["expected"]) == ""


def test_bad_web_answers_are_noticed():
    page = WebResult("Titel", "https://a.example.org", "Text")
    assert web_problem("Ja [W1].", [page], [page.url]) == ""
    assert "never fetched" in web_problem("Ja [W1].", [], [])
    assert "doesn't cite" in web_problem("Ja.", [page], [page.url])
    assert "enough" in web_problem("Vier.", [page], [])
