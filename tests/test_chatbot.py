"""Tests for the chat, with a scripted model and without a database."""

import json

import pytest

import app.chatbot
from app.chatbot import MAX_TURNS, Route, Turn, conversation, reply, route

JOB = ("Koch", "Beispiel GmbH", "Berlin", "https://example.com/1", "Du kochst gerne.", 0.7)
HISTORY = [Turn("Welche Stellen gibt es im Marketing?", "Zwei Stellen [1, 2].")]


def sorts_as(kind, question="", language="de"):
    return {"content": json.dumps({"kind": kind, "question": question, "language": language})}


@pytest.fixture
def model(monkeypatch):
    """Gives the prepared replies in turn and notes what the model was sent."""
    class Model:
        replies, seen = [], []

        def __call__(self, messages, **options):
            self.seen.append((messages, options))
            return self.replies.pop(0)

    fake = Model()
    fake.replies, fake.seen = [], []
    monkeypatch.setattr(app.chatbot, "chat", fake)
    return fake


@pytest.fixture
def searches(monkeypatch):
    """Replaces both ways to search, and notes which one ran with which question."""
    ran = []
    monkeypatch.setattr(app.chatbot.rag, "answer", lambda question, language, listen:
                        ran.append(("rag", question, language)) or ("Ja [1].", [JOB]))
    monkeypatch.setattr(app.chatbot.agent, "answer", lambda question, web_pages, language, listen:
                        ran.append(("agent", question, language)) or ("Ja [W1].", []))
    return ran


def test_small_talk_is_answered_without_a_search(model, searches):
    model.replies = [sorts_as("chat", "hi"), {"content": " Hallo! "}]
    assert reply("hi") == ("Hallo!", [], "")
    assert searches == []


def test_questions_about_jobs_are_searched(model, searches):
    model.replies = [sorts_as("jobs", "Anders formuliert")]
    # Without an earlier turn, the visitor's own words are searched.
    assert reply("Gibt es Stellen als Koch?") == ("Ja [1].", [JOB], "Gibt es Stellen als Koch?")
    assert searches == [("rag", "Gibt es Stellen als Koch?", "de")]


def test_follow_ups_are_searched_as_a_complete_question(model, searches):
    model.replies = [sorts_as("jobs", "Welche Stellen im Marketing gibt es in Berlin?")]
    assert reply("und in Berlin?", HISTORY).searched == "Welche Stellen im Marketing gibt es in Berlin?"
    assert "Welche Stellen gibt es im Marketing?" in model.seen[0][0][1]["content"]


def test_the_answer_has_the_language_of_the_question(model, searches):
    model.replies = [sorts_as("jobs", language="en"), sorts_as("jobs", language="other")]
    reply("Any jobs as a cook?", language="de")
    reply("¿Hay trabajo?", language="de")
    assert [language for _, _, language in searches] == ["en", "de"]


def test_web_search_only_if_allowed(model, searches):
    model.replies = [sorts_as("web"), sorts_as("jobs"), sorts_as("web")]
    reply("Was verdient ein Koch?", web_pages=[])
    reply("Gibt es Stellen?", web_pages=[])
    reply("Was verdient ein Koch?")  # not allowed: the model's "web" counts as "jobs"
    assert [name for name, _, _ in searches] == ["agent", "agent", "rag"]
    kinds = [options["schema"]["properties"]["kind"]["enum"] for _, options in model.seen]
    assert "web" in kinds[0] and "web" not in kinds[2]


@pytest.mark.parametrize("content", ["", "kein JSON", "[]", '{"kind": "jobs"}', '{"kind": 1, "question": 2, "language": 3}'])
def test_unusable_routes_count_as_job_questions(model, content):
    model.replies = [{"content": content}]
    assert route("Frage", HISTORY) == Route("jobs", "Frage", "de")


def test_the_chat_remembers_the_last_turns_without_citations(model):
    messages = conversation([Turn(f"Frage {n}", "Eine Stelle [1], eine Seite [W2, 3].") for n in range(20)])
    assert len(messages) == 2 * MAX_TURNS
    assert messages[-2]["content"] == "Frage 19"
    assert messages[-1]["content"] == "Eine Stelle, eine Seite."


def test_an_empty_reply_is_explained(model):
    model.replies = [sorts_as("chat"), {"content": ""}]
    assert "no answer" in reply("hi", language="en").text
