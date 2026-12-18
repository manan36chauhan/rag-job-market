"""Tests for sending applications, with a fake email server."""

import pytest

import app.send_application
from app.apply import format_application
from app.send_application import SENT_MARK, SendError, build_email, main, read_application
from tests.test_apply import MATCH

LETTER = "Sehr geehrte Frau Muster,\n\nich bewerbe mich.\n\nMit freundlichen Grüßen\nAlex"


@pytest.fixture
def server(monkeypatch):
    """Replace the email server. The list collects every email sent."""
    sent = []

    class FakeServer:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.gmail.com", 465)

        def __enter__(self):
            return self

        def __exit__(self, *details):
            return False

        def login(self, user, password):
            if (user, password) != ("me@gmail.com", "app-password"):
                raise app.send_application.smtplib.SMTPAuthenticationError(535, b"wrong")

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(app.send_application.smtplib, "SMTP_SSL", FakeServer)
    monkeypatch.setenv("SMTP_USER", "me@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    return sent


def test_letter_and_subject_are_read():
    subject, letter = read_application(format_application(MATCH, LETTER))
    assert subject == "Bewerbung als AI Engineer (m/w/d)"
    assert letter == LETTER


@pytest.mark.parametrize("text, problem", [
    (format_application(MATCH, "Sehr geehrte/r [Name],\n[Datum]"), "[Datum], [Name]"),
    (format_application(MATCH, LETTER) + f"\n{SENT_MARK} 2026-12-18 10:00 an a@b.de\n", "already"),
    ("# Notizen\n\nKein Brief", "no letter"),
])
def test_unfinished_or_sent_letters_are_refused(text, problem):
    with pytest.raises(SendError, match=problem.replace("[", r"\[").replace("]", r"\]")):
        read_application(text)


@pytest.mark.parametrize("recipient", ["hr@firma.de, other@firma.de", "hr@firma.de\nBcc: x@y.de", "hr"])
def test_only_one_valid_address_is_accepted(recipient):
    with pytest.raises(SendError, match="valid"):
        build_email("me@gmail.com", recipient, "Betreff", LETTER, [])


def test_attachment_is_added(tmp_path):
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.7")
    message = build_email("me@gmail.com", "hr@firma.de", "Betreff", LETTER, [cv])
    attachment = next(message.iter_attachments())
    assert attachment.get_filename() == "cv.pdf"
    assert attachment.get_content_type() == "application/pdf"


def test_nothing_is_sent_without_ja(tmp_path, server):
    path = tmp_path / "bewerbung.md"
    path.write_text(format_application(MATCH, LETTER), encoding="utf-8")
    main([str(path), "hr@firma.de"], ask=lambda prompt: "j")
    assert server == []
    assert SENT_MARK not in path.read_text(encoding="utf-8")


def test_sent_once_after_ja(tmp_path, server):
    path = tmp_path / "bewerbung.md"
    path.write_text(format_application(MATCH, LETTER), encoding="utf-8")
    main([str(path), "hr@firma.de"], ask=lambda prompt: " Ja ")

    assert len(server) == 1
    assert server[0]["To"] == "hr@firma.de"
    assert "ich bewerbe mich." in server[0].get_body().get_content()
    assert "an hr@firma.de" in path.read_text(encoding="utf-8")
    # The second try is refused, so nobody gets the same email twice.
    with pytest.raises(SendError, match="already"):
        main([str(path), "hr@firma.de"], ask=lambda prompt: "ja")
    assert len(server) == 1


def test_wrong_password_is_explained(tmp_path, server, monkeypatch):
    monkeypatch.setenv("SMTP_PASSWORD", "my-normal-password")
    path = tmp_path / "bewerbung.md"
    path.write_text(format_application(MATCH, LETTER), encoding="utf-8")
    with pytest.raises(SendError, match="app password"):
        main([str(path), "hr@firma.de"], ask=lambda prompt: "ja")
    assert server == []
    assert SENT_MARK not in path.read_text(encoding="utf-8")
