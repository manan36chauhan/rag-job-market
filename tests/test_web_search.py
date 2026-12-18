"""Tests for the web search, with a fake Tavily instead of the real one."""

import io
import json
import urllib.error

import pytest

import app.web_search
from app.web_search import WebResult, WebSearchError, search_web


class FakeResponse(io.BytesIO):
    """Stands in for the answer of urlopen. "with" works because BytesIO supports it."""


def fake_tavily(monkeypatch, results=None, status=None):
    """Make urlopen return these results, or fail with this HTTP status."""
    sent = {}

    def urlopen(request, timeout):
        sent["body"] = json.loads(request.data)
        sent["key"] = request.get_header("Authorization")
        if status:
            raise urllib.error.HTTPError(request.full_url, status, "error", {}, None)
        return FakeResponse(json.dumps({"results": results or []}).encode())

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setattr(app.web_search.urllib.request, "urlopen", urlopen)
    return sent


def test_results_are_cleaned(monkeypatch):
    sent = fake_tavily(monkeypatch, [
        {"title": "AI Engineer", "url": "https://example.com/job", "content": "Python\n\n  und  RAG"},
        {"title": "", "url": "https://example.com/2", "content": None},
        # A link like this could run code when someone clicks it, so it's dropped.
        {"title": "Trick", "url": "javascript:alert(1)", "content": "x"},
    ])
    assert search_web("AI Engineer Potsdam", max_results=3) == [
        WebResult("AI Engineer", "https://example.com/job", "Python und RAG"),
        WebResult("https://example.com/2", "https://example.com/2", ""),
    ]
    assert sent["key"] == "Bearer tvly-test"
    assert sent["body"]["query"] == "AI Engineer Potsdam"
    assert sent["body"]["max_results"] == 3


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(WebSearchError, match="TAVILY_API_KEY"):
        search_web("Jobs")


@pytest.mark.parametrize(("status", "message"), [(401, "key"), (432, "credits"), (500, "500")])
def test_api_errors_are_explained(monkeypatch, status, message):
    fake_tavily(monkeypatch, status=status)
    with pytest.raises(WebSearchError, match=message):
        search_web("Jobs")
