"""Tests for preparing applications, with a fake model and without a database."""

from datetime import date

import app.apply
from app.apply import build_prompt, file_name, format_application, write_letter
from app.match import Match
from app.rag import NO_ANSWER

MATCH = Match("AI Engineer (m/w/d)", "Beispiel GmbH", "Berlin", "https://example.com/1",
              0.71, 0.62, ["python", "docker"], ["kubernetes"], True)


def test_prompt_contains_cv_and_ad_as_data():
    prompt = build_prompt("Ich kann Python.", MATCH, "Wir suchen eine KI-Person.")
    assert "<lebenslauf>\nIch kann Python.\n</lebenslauf>" in prompt
    assert "Firma: Beispiel GmbH" in prompt and "Wir suchen eine KI-Person." in prompt


def test_empty_reply_is_tried_again(monkeypatch):
    replies = [{"content": ""}, {"content": " Sehr geehrte Damen und Herren, "}]
    monkeypatch.setattr(app.apply, "chat", lambda messages: replies.pop(0))
    assert write_letter("CV", MATCH, "Anzeige") == "Sehr geehrte Damen und Herren,"

    monkeypatch.setattr(app.apply, "chat", lambda messages: {"content": ""})
    assert write_letter("CV", MATCH, "Anzeige") == NO_ANSWER


def test_file_name_is_safe():
    assert file_name(1, MATCH, date(2026, 12, 18)) == "2026-12-18-1-beispiel-gmbh-ai-engineer-m-w-d.md"


def test_file_has_link_skills_and_draft():
    text = format_application(MATCH, "Mein Brief")
    assert "[Zur Anzeige](https://example.com/1)" in text
    assert "python, docker" in text and "kubernetes" in text
    assert "Mein Brief" in text
    assert "Berlin (passt zum gesuchten Ort)" in text
    assert "passt" not in format_application(MATCH._replace(location_fits=False), "Brief")
