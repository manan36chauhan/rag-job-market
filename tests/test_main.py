"""Tests for the web page and the API, with a fake answer instead of the model."""

import pytest
from fastapi.testclient import TestClient

import app.main

client = TestClient(app.main.app)


def test_page_loads_and_credits_arbeitnow():
    response = client.get("/")
    assert response.status_code == 200
    assert "https://www.arbeitnow.com" in response.text


def test_ask_returns_the_answer_with_numbered_sources(monkeypatch):
    job = ("Koch", "Beispiel GmbH", "Berlin", "https://example.com/1", "Langer Text", 0.71239)
    monkeypatch.setattr(app.main, "answer",
                        lambda question, language: ("Ja, es gibt eine Stelle [1].", [job]))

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
    }


@pytest.mark.parametrize("body", [
    {}, {"question": "   "}, {"question": "x" * 501}, {"question": "Gibt es Stellen?", "language": "fr"}])
def test_ask_rejects_invalid_questions(body):
    assert client.post("/ask", json=body).status_code == 422


@pytest.mark.parametrize("body", [{}, {"profile": "zu kurz"}, {"profile": "x" * 20001}])
def test_match_rejects_invalid_profiles(body):
    assert client.post("/match", json=body).status_code == 422


def test_ask_hides_internal_errors(monkeypatch):
    def fail(question, language):
        raise ConnectionRefusedError("internal detail")

    monkeypatch.setattr(app.main, "answer", fail)
    response = client.post("/ask", json={"question": "Gibt es Stellen?"})
    assert response.status_code == 503
    assert "internal detail" not in response.text


def test_ask_passes_the_language_on(monkeypatch):
    languages = []
    monkeypatch.setattr(app.main, "answer",
                        lambda question, language: languages.append(language) or ("", []))
    client.post("/ask", json={"question": "Are there jobs?", "language": "en"})
    client.post("/ask", json={"question": "Gibt es Stellen?"})
    assert languages == ["en", "de"]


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


def test_dashboard_script_is_served():
    response = client.get("/dashboard.js")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert "export function renderDashboard" in response.text
