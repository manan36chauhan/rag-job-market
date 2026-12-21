"""Store job ads in Postgres and find the ones that fit a question best."""

import os
import re
import sys
from collections.abc import Iterable
from datetime import datetime

import psycopg
from pgvector.psycopg import register_vector

from app.embeddings import embed
from app.hybrid import bm25_ranking, fuse_rankings, keyword_text
from app.rerank import CANDIDATES, rerank

# One row per ad. The url is unique, so the same ad can't be stored twice.
CREATE_JOBS = """
CREATE TABLE IF NOT EXISTS jobs (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url          text NOT NULL UNIQUE,
    title        text NOT NULL,
    company      text NOT NULL,
    location     text NOT NULL,
    description  text NOT NULL,
    published_at timestamptz NOT NULL
)
"""

# Added later: the categories the job board gives an ad, such as "Online
# Marketing". app/fields.py learns the job fields from them. Existing
# databases get the column with an empty list for each ad.
ADD_TAGS = "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS tags text[] NOT NULL DEFAULT '{}'"

# Several rows per ad: one for each passage, with its embedding.
# ON DELETE CASCADE removes the passages when their ad is deleted.
# 384 must match the output size of the model in embeddings.py.
CREATE_CHUNKS = """
CREATE TABLE IF NOT EXISTS chunks (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id    bigint NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
    content   text NOT NULL,
    embedding vector(384) NOT NULL
)
"""

# The ads mix English and German city names.
GERMAN_CITY_NAMES = {
    "Cologne": "Köln",
    "Dusseldorf": "Düsseldorf",
    "Hanover": "Hannover",
    "Munich": "München",
    "Nuremberg": "Nürnberg",
    "Zurich": "Zürich",
}
ENGLISH_CITY_NAMES = {german: english for english, german in GERMAN_CITY_NAMES.items()}
COUNTRIES = {"Deutschland", "Germany", "Schweiz", "Switzerland", "Österreich", "Austria"}
REMOTE_LOCATIONS = ["Homeoffice", "Remote"]


def connect() -> psycopg.Connection:
    """Open a connection and make sure the extension and the tables exist."""
    # DATABASE_URL is set in docker-compose.yml.
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(CREATE_JOBS)
    conn.execute(ADD_TAGS)
    conn.execute(CREATE_CHUNKS)
    conn.commit()
    # Lets us pass numpy arrays as vectors. Needs the extension to exist.
    register_vector(conn)
    return conn


def job_exists(conn: psycopg.Connection, url: str) -> bool:
    """Check whether an ad is already stored."""
    return conn.execute("SELECT 1 FROM jobs WHERE url = %s", (url,)).fetchone() is not None


def insert_job(
    conn: psycopg.Connection,
    *,
    url: str,
    title: str,
    company: str,
    location: str,
    description: str,
    published_at: datetime,
    chunks: list[str],
    tags: list[str] = (),
) -> None:
    """Store one ad and its embedded passages. The caller commits."""
    # The %s placeholders keep the values separate from the SQL, which
    # prevents SQL injection.
    job_id = conn.execute(
        """
        INSERT INTO jobs (url, title, company, location, description, published_at, tags)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (url, title, company, location, description, published_at, list(tags)),
    ).fetchone()[0]

    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO chunks (job_id, content, embedding) VALUES (%s, %s, %s)",
            [(job_id, chunk, vector) for chunk, vector in zip(chunks, embed(chunks))],
        )


def city_names(location: str) -> set[str]:
    """Return the names a question may use for a location.

    "Frankfurt am Main, Hessen, Deutschland" becomes {"Frankfurt"}, and both
    "Munich" and "München" become {"Munich", "München"}, for questions in
    German and in English. Some ads name several places, such as
    "Cologne; Dusseldorf" or "Berlin/Remote": then all their cities count.
    """
    names = set()
    for place in re.split(r"[;/]", location):
        parts = [part.strip() for part in re.split(r"[,|]", place)]
        cities = [part for part in parts if part and part not in COUNTRIES]
        if cities and cities[0] not in REMOTE_LOCATIONS:
            city = re.split(r" am | an der | bei ", cities[0])[0]
            names |= {city, GERMAN_CITY_NAMES.get(city, city), ENGLISH_CITY_NAMES.get(city, city)}
    return names


def filter_locations(locations: Iterable[str], question: str) -> list[str]:
    """Return the locations whose city is named in the question."""
    return [
        location
        for location in locations
        if location not in REMOTE_LOCATIONS
        # Whole words only, so that "Baden" doesn't match "Baden-Württemberg".
        and any(
            re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", question, re.IGNORECASE)
            for name in city_names(location)
        )
    ]


def find_locations(conn: psycopg.Connection, question: str) -> list[str]:
    """Return the stored locations whose city is named in the question."""
    rows = conn.execute("SELECT DISTINCT location FROM jobs").fetchall()
    return filter_locations([location for (location,) in rows], question)


def rank_ads(
    conn: psycopg.Connection, question: str, locations: list[str] | None = None
) -> tuple[dict[str, tuple], list[str]]:
    """Rank the ads with both searches, before their results are merged.

    Returns the ads by url, sorted by meaning (vector search), and the urls of
    the ads with a word of the question, sorted by keywords. The rows and the
    locations are explained in search_jobs.
    """
    vector = embed([question])[0]
    if locations is None and (in_city := find_locations(conn, question)):
        locations = in_city + REMOTE_LOCATIONS
    # If locations is still None, the location filter is off.
    # "<=>" is pgvector's cosine distance, so 1 - distance is the similarity.
    # DISTINCT ON keeps only the closest passage per company and title, so a
    # job posted for several cities appears once. title_key ignores emojis and
    # punctuation, which can differ between copies. The outer query then sorts
    # the ads by that distance. All ads are loaded, because the keyword search
    # below needs them. That is fast for thousands of ads; for millions, the
    # keyword search would need an index in the database.
    ads = conn.execute(
        """
        SELECT title, company, location, url, description, 1 - distance AS similarity
        FROM (
            SELECT DISTINCT ON (company, title_key)
                   title, company, location, url, description,
                   regexp_replace(lower(title), '[^[:alnum:]]', '', 'g') AS title_key,
                   embedding <=> %(vector)s AS distance
            FROM chunks
            JOIN jobs ON jobs.id = chunks.job_id
            WHERE %(locations)s::text[] IS NULL OR location = ANY(%(locations)s::text[])
            ORDER BY company, title_key, distance
        ) AS best_passages
        ORDER BY distance
        """,
        {"vector": vector, "locations": locations},
    ).fetchall()
    by_url = {ad[3]: ad for ad in ads}
    keyword = bm25_ranking({url: keyword_text(ad[0], ad[4]) for url, ad in by_url.items()}, question)
    return by_url, keyword


def search_jobs(
    conn: psycopg.Connection,
    question: str,
    limit: int = 5,
    locations: list[str] | None = None,
) -> list[tuple]:
    """Return the ads that fit the question best, by meaning and by keywords,
    with the best candidates sorted again by the reranker.

    Only ads with one of the given locations are searched. Without locations, a
    city named in the question is used, plus remote ads. Each row is
    (title, company, location, url, description, similarity), where similarity
    comes from the vector search alone.
    """
    by_url, keyword = rank_ads(conn, question, locations)
    candidates = [by_url[url] for url in fuse_rankings(list(by_url), keyword)[:max(limit, CANDIDATES)]]
    passages = conn.execute(
        "SELECT url, content FROM chunks JOIN jobs ON jobs.id = chunks.job_id WHERE url = ANY(%s)",
        ([ad[3] for ad in candidates],),
    ).fetchall()
    return rerank(question, candidates, passages)[:limit]


# Searches the stored ads: python -m app.db "your question"
if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "Stelle als Softwareentwickler"

    with connect() as conn:
        count = conn.execute("SELECT count(*) FROM jobs").fetchone()[0]
        print(f"Ads stored: {count}")
        print(f"Question: {question}\n")
        for title, company, location, url, _, similarity in search_jobs(conn, question):
            print(f"{similarity:.3f}  {title} | {company} | {location}")
            print(f"       {url}")
