"""Tests for cleaning, filtering and splitting the ads."""

from app.embeddings import model
from app.ingest import html_to_text, is_german, split_into_chunks


def test_html_to_text_removes_tags_and_keeps_line_breaks():
    html = "<h2>Aufgaben</h2><ul><li>Kochen &amp; Backen</li><li><b>Planen</b></li></ul>"
    assert html_to_text(html) == "Aufgaben\nKochen & Backen\nPlanen"


def test_html_to_text_handles_escaped_tags():
    # Some real ads arrived like this, and the tags ended up in the text.
    assert html_to_text("&lt;p&gt;Wir suchen dich&lt;/p&gt;") == "Wir suchen dich"


def test_is_german():
    assert is_german("Wir suchen eine Person für das Team und freuen uns auf dich.")
    assert not is_german("We are looking for a person to join the team in Berlin.")
    assert not is_german("Wij zoeken een collega voor het team in Rotterdam.")
    assert not is_german("")


def test_chunks_fit_the_model_and_start_with_the_header():
    header = "Koch (m/w/d) (Berlin)"
    text = "Du bereitest warme und kalte Speisen in unserer Küche zu. " * 40
    chunks = split_into_chunks(header, text)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.startswith(header + "\n")
        assert len(model.tokenizer(chunk)["input_ids"]) <= model.max_seq_length


def test_chunks_keep_every_word():
    # One sentence that is too long for a chunk, so it must be split into words.
    words = [f"Wort{number}" for number in range(200)]
    chunks = split_into_chunks("Titel", " ".join(words))
    assert " ".join(chunk.removeprefix("Titel\n") for chunk in chunks).split() == words
