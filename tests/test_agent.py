"""Tests for the agent, with a scripted model and without a database."""

from contextlib import nullcontext

import app.agent
from app.agent import TOOLS, Toolbox
from app.rag import NO_ANSWER

JOB = ("Koch", "Beispiel GmbH", "Berlin", "https://example.com/1", "Du kochst gerne.", 0.7)


def tool_call(name, **arguments):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": name, "arguments": arguments}}]}


def use_script(monkeypatch, replies):
    """Make the model give these replies and the search find one job."""
    seen = []

    def chat(messages, tools):
        seen[:] = messages
        return replies.pop(0) if len(replies) > 1 else replies[0]

    monkeypatch.setattr(app.agent, "chat", chat)
    monkeypatch.setattr(app.agent, "connect", lambda: nullcontext())
    monkeypatch.setattr(app.agent, "search_jobs", lambda conn, query, limit, locations: [JOB])
    return seen


def test_agent_runs_the_tool_and_sends_back_the_result(monkeypatch):
    seen = use_script(monkeypatch, [
        tool_call("search_jobs", query="Koch"),
        {"role": "assistant", "content": "Es gibt eine Stelle [1]."},
    ])
    assert app.agent.answer("Gibt es Stellen als Koch?") == ("Es gibt eine Stelle [1].", [JOB])
    result = next(message for message in seen if message["role"] == "tool")
    assert "Du kochst gerne." in result["content"]


def test_agent_stops_if_the_model_never_answers(monkeypatch):
    use_script(monkeypatch, [tool_call("search_jobs", query="Koch")])
    # The same ad is found every time, but listed only once.
    assert app.agent.answer("Frage") == (NO_ANSWER, [JOB])


def test_remote_jobs_are_only_searched_on_request(monkeypatch):
    searched = []
    monkeypatch.setattr(
        app.agent, "find_locations", lambda conn, city: ["Nuremberg"] if city == "Nürnberg" else [])
    monkeypatch.setattr(
        app.agent, "search_jobs",
        lambda conn, query, limit, locations: searched.append(locations) or [JOB])
    toolbox = Toolbox(conn=None)

    toolbox.run("search_jobs", {"query": "Jobs", "city": "Nürnberg"})
    toolbox.run("search_jobs", {"query": "Jobs", "city": "Nürnberg", "include_remote": True})
    toolbox.run("search_jobs", {"query": "Jobs"})
    assert searched == [["Nuremberg"], ["Nuremberg", "Homeoffice", "Remote"], None]

    # No ads in the city, so nothing is searched.
    assert "keine Anzeigen" in toolbox.run("search_jobs", {"query": "Jobs", "city": "Leipzig"})
    assert len(searched) == 3


def test_mistakes_are_reported_to_the_model():
    toolbox = Toolbox(conn=None)
    assert toolbox.run("search_jobs", {"query": "x", "include_remote": "false"}).startswith("Fehler")
    assert toolbox.run("delete_jobs", {}).startswith("Fehler")
    assert toolbox.run("read_job", {"number": 5}).startswith("Fehler")
    assert toolbox.run("read_job", {"wrong": 1}).startswith("Fehler")


def test_every_described_tool_exists():
    for tool in TOOLS:
        assert callable(getattr(Toolbox, tool["function"]["name"]))
