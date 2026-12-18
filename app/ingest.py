"""Load German job ads from the Arbeitnow API, split them into chunks and store them.

Arbeitnow asks for a link back to https://www.arbeitnow.com wherever its ads are shown.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser

from app.db import connect, insert_job, job_exists
from app.embeddings import model

API_URL = "https://www.arbeitnow.com/api/job-board-api"

# The model ignores everything after max_seq_length tokens. Two of them are
# reserved for the special start and end tokens.
MAX_TOKENS = model.max_seq_length - 2

# Common words that appear in nearly every German text.
GERMAN_WORDS = {"und", "für", "wir", "mit", "der", "das", "ist", "oder", "auf", "eine"}


def fetch_page(page: int) -> list[dict]:
    """Download one page of job ads (up to 300)."""
    request = urllib.request.Request(
        f"{API_URL}?page={page}", headers={"User-Agent": "job-ingest/1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)["data"]
    except urllib.error.HTTPError as error:
        # 429: too many requests in a short time. Wait once, then try again.
        if error.code != 429:
            raise
    print("  The API asks to slow down. Waiting a minute.")
    time.sleep(60)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)["data"]


class TextExtractor(HTMLParser):
    """Collects the text of an HTML document, with a line break at each block tag."""

    BLOCK_TAGS = {"p", "li", "ul", "ol", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(html: str) -> str:
    """Remove the HTML tags and empty lines."""
    # Some ads arrive with their tags escaped, as "&lt;p&gt;" instead of "<p>".
    if re.search(r"&lt;/?(p|li|ul|div|br|strong|h\d)\b", html):
        html = unescape(html)
    extractor = TextExtractor()
    extractor.feed(html)
    extractor.close()
    lines = (" ".join(line.split()) for line in "".join(extractor.parts).splitlines())
    return "\n".join(line for line in lines if line)


def is_german(text: str) -> bool:
    """Guess the language: at least 5% of the words are common German ones."""
    words = re.findall(r"\w+", text.lower())
    return sum(word in GERMAN_WORDS for word in words) >= 0.05 * max(len(words), 1)


def count_tokens(text: str) -> int:
    return len(model.tokenizer.tokenize(text))


def split_into_chunks(header: str, text: str) -> list[str]:
    """Split a text into passages that fit the model, each starting with the header.

    The header (job title and location) tells the model which job a passage
    belongs to, even if the passage itself only lists benefits, for example.
    """
    budget = MAX_TOKENS - count_tokens(header)

    # Split at line breaks and sentence ends. A sentence that is too long on
    # its own is split into words instead.
    pieces: list[str] = []
    for sentence in re.split(r"\n|(?<=[.!?])\s+", text):
        pieces.extend([sentence] if count_tokens(sentence) <= budget else sentence.split())

    # Fill each chunk with as many pieces as fit.
    chunks: list[str] = []
    current: list[str] = []
    used = 0
    for piece in pieces:
        size = count_tokens(piece)
        if current and used + size > budget:
            chunks.append(f"{header}\n{' '.join(current)}")
            current, used = [], 0
        current.append(piece)
        used += size
    if current:
        chunks.append(f"{header}\n{' '.join(current)}")
    return chunks


def ingest(pages: int) -> None:
    """Load the newest pages of ads. Ads that are already stored are skipped."""
    added = known = not_german = 0
    with connect() as conn:
        for page in range(1, pages + 1):
            if page > 1:
                time.sleep(1)  # be polite to a free API
            jobs = fetch_page(page)
            print(f"Page {page}: {len(jobs)} ads")

            for job in jobs:
                description = html_to_text(job["description"])
                if not is_german(description):
                    not_german += 1
                    continue
                if job_exists(conn, job["url"]):
                    known += 1
                    # Ads stored before tags were saved get them now.
                    conn.execute("UPDATE jobs SET tags = %s WHERE url = %s AND tags = '{}'",
                                 (job["tags"], job["url"]))
                    conn.commit()
                    continue

                location = job["location"] or "Ort nicht angegeben"
                insert_job(
                    conn,
                    url=job["url"],
                    title=job["title"],
                    company=job["company_name"],
                    location=location,
                    description=description,
                    published_at=datetime.fromtimestamp(job["created_at"], timezone.utc),
                    chunks=split_into_chunks(f"{job['title']} ({location})", description),
                    tags=job["tags"],
                )
                # Saved ad by ad, so an interrupted run keeps its progress.
                conn.commit()
                added += 1
                if added % 25 == 0:
                    print(f"  {added} ads stored")

    print(f"Added: {added}, already stored: {known}, not German: {not_german}")


if __name__ == "__main__":
    # Optional argument: the number of pages to load (default 1).
    ingest(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
