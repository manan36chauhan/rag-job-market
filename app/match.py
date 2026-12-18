"""Match a CV to the stored job ads and explain each score.

Based on my earlier project https://github.com/manan36chauhan/ai-job-matcher.
The CV is only used in memory and never stored.
"""

import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

import numpy as np
import psycopg

from app.cv_reader import read_cv_file
from app.db import REMOTE_LOCATIONS, connect, find_locations
from app.embeddings import embed
from app.ingest import split_into_chunks

# How much each part counts. The weights come from the earlier project.
SIMILARITY_WEIGHT = 0.55
SKILL_WEIGHT = 0.35
LOCATION_WEIGHT = 0.10

# A CV covers many topics, and a job needs only some of them. So only the CV
# passages that fit a job best count.
BEST_PASSAGES = 3

SKILLS = {
    "airflow", "angular", "aws", "azure", "c++", "datev", "dbt", "docker", "etl", "excel",
    "fastapi", "gcp", "git", "java", "javascript", "kubernetes", "linux", "llm", "numpy",
    "pandas", "php", "postgresql", "power bi", "python", "pytorch", "rag", "react", "sap",
    "scikit-learn", "seo", "spark", "spring boot", "sql", "tensorflow", "terraform",
    "typescript",
}


class Match(NamedTuple):
    title: str
    company: str
    location: str
    url: str
    score: float
    similarity: float
    shared_skills: list[str]
    missing_skills: list[str]
    location_fits: bool


def extract_skills(text: str) -> set[str]:
    """Return the known skills that appear in a text as whole words."""
    text = text.lower()
    # \b would not work for "c++", because "+" is not a word character.
    return {skill for skill in SKILLS if re.search(rf"(?<!\w){re.escape(skill)}(?![\w+])", text)}


def profile_similarities(profile: str, job_ids: np.ndarray, vectors: np.ndarray) -> dict[int, float]:
    """Return how similar each job is to the profile.

    job_ids and vectors have one entry per stored passage.
    """
    passages = embed(split_into_chunks("Profil", profile))
    # One row per CV passage, one column per job passage.
    all_similarities = passages @ vectors.T
    result = {}
    for job_id in np.unique(job_ids):
        # For each CV passage, the passage of this job that fits best ...
        best = all_similarities[:, job_ids == job_id].max(axis=1)
        # ... and then the average of the strongest ones.
        result[int(job_id)] = float(np.sort(best)[-BEST_PASSAGES:].mean())
    return result


def rank_jobs(
    profile: str, jobs: Iterable[tuple], similarities: dict[int, float], good_locations: set[str]
) -> list[Match]:
    """Score the jobs for a profile and sort them, best first.

    Each job is (id, title, company, location, url, description).
    """
    profile_skills = extract_skills(profile)
    matches = {}
    for job_id, title, company, location, url, description in jobs:
        if job_id not in similarities:
            continue
        job_skills = extract_skills(f"{title}\n{description}")
        shared = job_skills & profile_skills
        skill_score = len(shared) / len(job_skills) if job_skills else 0.0
        location_fits = location in good_locations
        match = Match(
            title, company, location, url,
            score=SIMILARITY_WEIGHT * similarities[job_id]
            + SKILL_WEIGHT * skill_score
            + LOCATION_WEIGHT * location_fits,
            similarity=similarities[job_id],
            shared_skills=sorted(shared),
            missing_skills=sorted(job_skills - profile_skills),
            location_fits=location_fits,
        )
        # Keep only the best copy of a job that was posted several times.
        key = (company, re.sub(r"\W", "", title.lower()))
        if key not in matches or match.score > matches[key].score:
            matches[key] = match
    return sorted(matches.values(), key=lambda match: match.score, reverse=True)


def match_jobs(
    conn: psycopg.Connection, profile: str, city: str = "", limit: int = 10,
    job_ids: list[int] | None = None,
) -> list[Match]:
    """Return the stored jobs that fit the profile best.

    With job_ids, only those jobs are scored, for example the new ones.
    """
    chunks = conn.execute(
        "SELECT job_id, embedding FROM chunks"
        " WHERE %(ids)s::bigint[] IS NULL OR job_id = ANY(%(ids)s::bigint[])",
        {"ids": job_ids},
    ).fetchall()
    if not chunks or not profile.strip():
        return []
    similarities = profile_similarities(
        profile,
        np.array([job_id for job_id, _ in chunks]),
        np.array([vector.to_numpy() for _, vector in chunks]),
    )
    good_locations = {*find_locations(conn, city), *REMOTE_LOCATIONS} if city else set()
    jobs = conn.execute("SELECT id, title, company, location, url, description FROM jobs")
    return rank_jobs(profile, jobs, similarities, good_locations)[:limit]


SAMPLE_PROFILE = """\
Masterabschluss in Informatik. Masterarbeit über Objekterkennung in Bildern mit PyTorch.
Projekt: Fragesystem mit RAG, Python, FastAPI, PostgreSQL und Docker.
Ich suche eine Stelle als AI Engineer oder Machine Learning Engineer."""

# Usage: python -m app.match [CV as text, PDF or photo] [city]
if __name__ == "__main__":
    profile = read_cv_file(Path(sys.argv[1])) if len(sys.argv) > 1 else SAMPLE_PROFILE
    city = sys.argv[2] if len(sys.argv) > 2 else ""
    with connect() as conn:
        for match in match_jobs(conn, profile, city):
            print(f"{match.score:.3f}  {match.title} | {match.company} | {match.location}")
            print(f"       similarity {match.similarity:.2f}"
                  f" | shared: {', '.join(match.shared_skills) or '-'}"
                  f" | missing: {', '.join(match.missing_skills) or '-'}"
                  f"{' | location fits' if match.location_fits else ''}")
            print(f"       {match.url}")
