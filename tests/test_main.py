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
