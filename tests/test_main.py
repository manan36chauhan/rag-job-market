"""Tests for the web page and the API, with a fake answer instead of the model."""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

import app.main
from app.chatbot import Reply

client = TestClient(app.main.app)


def test_page_loads_and_credits_arbeitnow():
    response = client.get("/")
    assert response.status_code == 200
    assert "https://www.arbeitnow.com" in response.text


def test_ask_returns_the_answer_with_numbered_sources(monkeypatch):
    job = ("Koch", "Beispiel GmbH", "Berlin", "https://example.com/1", "Langer Text", 0.71239)
    monkeypatch.setattr(app.main, "reply", lambda question, history, language, web_pages, listen:
                        Reply("Ja, es gibt eine Stelle [1].", [job], question))

    response = client.post("/ask", json={"question": "Gibt es Stellen als Koch?"})

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Ja, es gibt eine Stelle [1].",
        "sources": [
            {
                "number": 1,
                "title": "Koch",
                "company": "Beispiel GmbH",
                "location": "Berlin",
                "url": "https://example.com/1",
                "similarity": 0.712,
            }
        ],
        "web_pages": [],
        "searched": "Gibt es Stellen als Koch?",
    }


def test_ask_passes_the_chat_and_the_language_on(monkeypatch):
    seen = []
    monkeypatch.setattr(app.main, "reply", lambda question, history, language, web_pages, listen:
                        seen.append((question, history, language, web_pages)) or Reply("Hallo!", []))
    turn = {"question": "Gibt es Stellen?", "answer": "Ja [1]."}
    client.post("/ask", json={"question": "hi", "language": "en", "history": [turn]})
    response = client.post("/ask", json={"question": "hi"})
    assert seen == [("hi", [("Gibt es Stellen?", "Ja [1].")], "en", None), ("hi", [], "de", None)]
    assert response.json() == {"answer": "Hallo!", "sources": [], "web_pages": [], "searched": ""}


def test_ask_with_web_search_returns_the_pages(monkeypatch):
    from app.web_search import WebResult
    job = ("Koch", "Beispiel GmbH", "Berlin", "https://example.com/1", "Langer Text", 0.5)
    calls = []

    def fake_reply(question, history, language, web_pages, listen):
        calls.append((question, language))
        web_pages.append(WebResult("Gehälter", "https://example.org/gehalt", "Text"))
        return Reply("Etwa 60.000 € [W1], eine Stelle [1].", [job], question)

    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr(app.main, "reply", fake_reply)
    response = client.post("/ask", json={"question": "Was verdient ein Koch?", "language": "en", "web": True})

    assert response.status_code == 200
    assert calls == [("Was verdient ein Koch?", "en")]
    assert response.json()["web_pages"] == [{"number": 1, "title": "Gehälter", "url": "https://example.org/gehalt"}]
    assert response.json()["sources"][0]["title"] == "Koch"


def test_ask_with_web_search_needs_the_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    response = client.post("/ask", json={"question": "Was verdient ein Koch?", "web": True})
    assert response.status_code == 409


@pytest.mark.parametrize("body", [
    {}, {"question": "   "}, {"question": "x" * 501}, {"question": "x", "history": [{"question": "x"}]}, {"question": "Gibt es Stellen?", "language": "fr"}])
def test_ask_rejects_invalid_questions(body):
    assert client.post("/ask", json=body).status_code == 422


@pytest.mark.parametrize("body", [{}, {"profile": "zu kurz"}, {"profile": "x" * 20001}])
def test_match_rejects_invalid_profiles(body):
    assert client.post("/match", json=body).status_code == 422


def test_ask_hides_internal_errors(monkeypatch):
    def fail(question, history, language, web_pages, listen):
        raise ConnectionRefusedError("internal detail")

    monkeypatch.setattr(app.main, "reply", fail)
    response = client.post("/ask", json={"question": "Gibt es Stellen?"})
    assert response.status_code == 503
    assert "internal detail" not in response.text


def stream(**body):
    response = client.post("/ask/stream", json={"question": "hi", **body})
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines() if line]


def test_stream_sends_the_words_and_then_the_whole_answer(monkeypatch):
    def fake_reply(question, history, language, web_pages, listen):
        listen({"type": "status", "step": "search", "detail": question})
        for text in ("", "Hallo ", "Welt"):  # empty while the model is reasoning
            listen({"type": "text", "text": text})
        return Reply("Hallo Welt", [])

    monkeypatch.setattr(app.main, "reply", fake_reply)
    assert stream() == [
        {"type": "status", "step": "search", "detail": "hi"},
        {"type": "text", "text": "Hallo "}, {"type": "text", "text": "Welt"},
        {"type": "done", "answer": "Hallo Welt", "sources": [], "web_pages": [], "searched": ""},
    ]


@pytest.mark.parametrize("error", [ConnectionRefusedError("internal detail"), KeyError("internal detail")])
def test_stream_reports_errors_without_details(monkeypatch, error):
    def fail(*arguments, **options):
        raise error

    monkeypatch.setattr(app.main, "reply", fail)
    assert stream() == [{"type": "error"}]


def test_stream_checks_the_request_first(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert client.post("/ask/stream", json={"question": "hi", "web": True}).status_code == 409
    assert client.post("/ask/stream", json={"question": " "}).status_code == 422


def test_leaving_the_page_stops_the_model(monkeypatch):
    ended = threading.Event()

    def endless_reply(question, history, language, web_pages, listen):
        try:
            while True:
                listen({"type": "text", "text": "Wort "})
                time.sleep(.01)
        finally:
            ended.set()

    monkeypatch.setattr(app.main, "reply", endless_reply)
    events = app.main.answer_events(app.main.AskRequest(question="hi"))
    assert "Wort" in next(events)
    events.close()  # what the server does when the connection is closed
    assert ended.wait(timeout=5)


def test_cv_upload_returns_the_text(monkeypatch):
    monkeypatch.setattr(app.main, "read_cv", lambda data: f"Gelesen: {data.decode()}")
    response = client.post("/cv-text", files={"file": ("cv.pdf", b"%PDF Inhalt", "application/pdf")})
    assert response.json() == {"text": "Gelesen: %PDF Inhalt"}


def test_unreadable_cv_upload_is_rejected():
    response = client.post("/cv-text", files={"file": ("cv.png", b"kein Bild", "image/png")})
    assert response.status_code == 422
    assert "neither a PDF nor an image" in response.text


class NoDatabase:
    """Stands in for connect(): the numbers are replaced, so nothing is queried."""

    def __enter__(self):
        return self

    def __exit__(self, *details):
        return False


def test_market_returns_the_numbers(monkeypatch):
    numbers = {"ads": 2, "companies": 1, "remote": 1, "skills": [["Python", 2]],
               "cities": [["Berlin", 2]], "levels": [["student", 0], ["junior", 1], ["none", 1], ["senior", 0]],
               "days": [["2026-12-18", 2]]}
    monkeypatch.setattr(app.main, "connect", NoDatabase)
    monkeypatch.setattr(app.main, "stored_market_stats", lambda conn: numbers)
    response = client.get("/market")
    # Without a trained classifier, the job fields are empty.
    assert response.status_code == 200
    assert response.json() == {**numbers, "fields": [], "field_accuracy": None, "field_report": None}


def test_market_without_database_says_so(monkeypatch):
    def fail():
        raise app.main.psycopg.OperationalError("connection refused")

    monkeypatch.setattr(app.main, "connect", fail)
    response = client.get("/market")
    assert response.status_code == 503 and "connection" not in response.text


@pytest.mark.parametrize(("name", "kind", "content"), [
    ("dashboard.js", "text/javascript", "export function renderDashboard"),
    ("ui.js", "text/javascript", "export function showAnswer"),
    ("chat.js", "text/javascript", "export function startApp"),
    ("theme.css", "text/css", "--accent"),
    ("favicon.svg", "image/svg+xml", "<svg"),
])
def test_shared_files_are_served(name, kind, content):
    response = client.get(f"/{name}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(kind)
    assert content in response.text


@pytest.mark.parametrize("path", ["/main.py", "/index.html", "/..%2Fmain.py", "/.env"])
def test_other_files_are_not_served(path):
    assert client.get(path).status_code == 404
