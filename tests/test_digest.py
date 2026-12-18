"""Tests for the daily digest, with a fake database, email server and model."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import app.digest
from app.digest import format_digest, new_job_ids, read_last_id, run, save_last_id
from app.send_application import SendError
from tests.test_apply import MATCH
from tests.test_send_application import server  # noqa: F401 (a fixture used below)

TODAY = date(2026, 12, 18)
WEAK = MATCH._replace(title="Koch", url="https://example.com/2", score=0.20)
SECOND = MATCH._replace(title="ML Engineer", url="https://example.com/3", score=0.50)


class FakeConnection:
    """Answers the few queries the digest makes. New ads have the ids 41 and 42."""

    def __init__(self):
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *details):
        return False

    def execute(self, query, parameters=()):
        self.queries.append((query, parameters))
        self.query = query
        return self

    def fetchone(self):
        return (42,) if "max(id)" in self.query else ("Wir suchen eine KI-Person.",)

    def fetchall(self):
        return [(41,), (42,)]


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    """Replace loading, matching and writing drafts. Returns what was called."""
    calls = {"ingest": 0, "drafts": [], "job_ids": None}

    def fake_ingest(pages):
        calls["ingest"] += 1

    def fake_match(conn, profile, city, limit, job_ids):
        calls["job_ids"] = job_ids
        return [SECOND, MATCH, WEAK]

    def fake_drafts(profile, matches, descriptions, progress):
        calls["drafts"] = [match.url for match in matches]
        return [tmp_path / f"draft-{number}.md" for number, _ in enumerate(matches, 1)]

    monkeypatch.setattr(app.digest, "ingest", fake_ingest)
    monkeypatch.setattr(app.digest, "connect", FakeConnection)
    monkeypatch.setattr(app.digest, "match_jobs", fake_match)
    monkeypatch.setattr(app.digest, "write_drafts", fake_drafts)
    monkeypatch.delenv("DIGEST_TO", raising=False)
    return calls


def test_state_is_remembered(tmp_path):
    path = tmp_path / "state.json"
    assert read_last_id(path) is None
    save_last_id(42, path)
    assert read_last_id(path) == 42


def test_new_ads_are_the_ones_after_the_last_digest():
    conn = FakeConnection()
    assert new_job_ids(conn, 40, datetime(2026, 12, 18, tzinfo=timezone.utc)) == [41, 42]
    assert "id > %s" in conn.queries[-1][0] and conn.queries[-1][1] == (40,)
    # Before the first digest: the ads of the last 7 days.
    new_job_ids(conn, None, datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert conn.queries[-1][1] == (datetime(2026, 12, 11, tzinfo=timezone.utc),)


def test_digest_lists_jobs_with_link_and_draft():
    text = format_digest(TODAY, 7, [MATCH], {MATCH.url: Path("private/applications/a.md")}, 0.35)
    assert text.startswith("Stellen-Digest vom 18.12.2026")
    assert "Neue Anzeigen: 7. Davon passend (Passung ab 0.35): 1." in text
    assert "1. AI Engineer (m/w/d) – Beispiel GmbH (Berlin)" in text
    assert "passend: python, docker | fehlt: kubernetes" in text
    assert "https://example.com/1" in text and "Entwurf: private/applications/a.md" in text
    assert "keine neue Anzeige" in format_digest(TODAY, 7, [], {}, 0.35)


def test_run_emails_the_digest_to_yourself(pipeline, server, tmp_path):
    path = run("Mein Lebenslauf", drafts=1, email=True, folder=tmp_path, today=TODAY)

    assert pipeline["ingest"] == 1 and pipeline["job_ids"] == [41, 42]
    # Weak matches are left out, and only the best job gets a draft.
    assert pipeline["drafts"] == [SECOND.url]
    text = path.read_text("utf-8")
    assert path.name == "2026-12-18.md"
    assert "ML Engineer" in text and "AI Engineer" in text and "Koch" not in text
    assert "Entwurf:" in text.split("2. AI Engineer")[0]
    assert "Entwurf:" not in text.split("2. AI Engineer")[1]

    [email] = server
    assert email["To"] == "me@gmail.com"  # your own address, never a company's
    assert email["Subject"] == "Stellen-Digest 18.12.: 2 passende neue Stellen"
    assert email.get_content().strip() == text.strip()
    assert read_last_id(tmp_path / "state.json") == 42


def test_digest_can_go_to_another_own_address(pipeline, server, tmp_path, monkeypatch):
    monkeypatch.setenv("DIGEST_TO", "me.private@example.com")
    run("CV", drafts=0, email=True, folder=tmp_path, today=TODAY)
    assert server[0]["To"] == "me.private@example.com"


def test_failed_email_reports_the_same_ads_again(pipeline, server, tmp_path, monkeypatch):
    monkeypatch.setenv("SMTP_PASSWORD", "wrong")
    with pytest.raises(SendError):
        run("CV", email=True, folder=tmp_path, today=TODAY)
    assert read_last_id(tmp_path / "state.json") is None


def test_missing_email_settings_stop_before_any_work(pipeline, monkeypatch, tmp_path):
    monkeypatch.delenv("SMTP_USER", raising=False)
    with pytest.raises(SendError, match="SMTP_USER"):
        run("CV", email=True, folder=tmp_path)
    assert pipeline["ingest"] == 0


def test_digest_is_saved_without_drafts_when_the_model_is_off(pipeline, monkeypatch, tmp_path):
    def unreachable(*arguments, **options):
        raise ConnectionRefusedError("Connection refused")

    monkeypatch.setattr(app.digest, "write_drafts", unreachable)
    text = run("CV", fetch=False, folder=tmp_path, today=TODAY).read_text("utf-8")
    assert pipeline["ingest"] == 0
    assert "ML Engineer" in text and "Entwurf:" not in text
    assert "Sprachmodell war nicht erreichbar" in text
    assert read_last_id(tmp_path / "state.json") == 42
