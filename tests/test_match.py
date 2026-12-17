"""Tests for the CV matching."""

import numpy as np

from app.embeddings import embed
from app.match import extract_skills, profile_similarities


def test_extract_skills_finds_whole_words_only():
    assert extract_skills("Erfahrung mit C++, SQL und Spring Boot.") == {"c++", "sql", "spring boot"}
    # "Java" is part of "JavaScript", and "Git" is part of "Digital".
    assert extract_skills("JavaScript für digitale Produkte") == {"javascript"}


def test_profile_is_closest_to_the_related_job():
    job_ids = np.array([1, 1, 2])
    vectors = embed(
        ["Koch in einem Restaurant", "Zubereitung von Speisen", "Entwicklung von Software in Python"]
    )
    similarities = profile_similarities("Ich programmiere Anwendungen.", job_ids, vectors)
    assert similarities[2] > similarities[1]
