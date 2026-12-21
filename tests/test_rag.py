"""Tests for reading the model's answer while it is written."""

import json

import pytest

from app.rag import read_stream


def lines(*pieces):
    return [json.dumps(piece).encode() for piece in pieces]


def test_pieces_are_passed_on_and_put_together():
    call = {"function": {"name": "count_jobs", "arguments": {}}}
    heard = []
    message = read_stream(lines(
        {"message": {"content": "", "thinking": "Hm"}},
        {"message": {"content": "Hal"}}, {"message": {"content": "lo", "tool_calls": [call]}},
        {"message": {"content": ""}, "done": True}), heard.append)
    assert message == {"role": "assistant", "content": "Hallo", "thinking": "Hm", "tool_calls": [call]}
    # Also called for the piece without text, so that the model can always be stopped.
    assert [(event["type"], event["text"]) for event in heard] == [
        ("thinking", "Hm"), ("text", "Hal"), ("text", "lo"), ("text", "")]


@pytest.mark.parametrize("pieces", [
    [{"error": "out of memory"}], [{"message": {"content": "Halb"}}], []])
def test_a_broken_answer_is_an_error(pieces):
    with pytest.raises(OSError):
        read_stream(lines(*pieces), lambda event: None)
