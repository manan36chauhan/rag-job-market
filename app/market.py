"""Numbers about the stored job ads, for the dashboard on the web page.

Which skills are asked for most, where the jobs are, how many allow home
office, which career level they are for, and how many ads were published per
day. The same function also prepares the numbers for the online demo.

Usage: python -m app.market   (prints the numbers for the stored ads)
"""

import json
import re
from collections import Counter
from collections.abc import Iterable
from datetime import date

import psycopg

from app import fields
from app.db import GERMAN_CITY_NAMES, REMOTE_LOCATIONS, city_names, connect
from app.match import extract_skills

TOP_SKILLS = 12
TOP_CITIES = 10
DAYS = 30  # the chart of new ads shows at most the last 30 days

# Ads whose text mentions some work from home, also part-time. "Remote" and
# "hybrid" also appear in technical terms such as "Remote Monitoring" or
# "hybride IT-Infrastruktur", so those don't count. It is still only a word
# search: "not for you if you want to work remotely" counts too.
REMOTE_WORDS = re.compile(
    r"home[- ]?office|mobile[sn]? arbeit|(remote|hybrid\w*)\b"
    r"(?![- ]?(monitoring|management|support|zugriff|zugang|wartung|access|desktop|admin"
    r"|it\b|cloud|infrastruk|system|hr\b|antrieb|fahrzeug|modell))",
    re.IGNORECASE)

# Career levels, recognised from the job title. Checked in this order, so a
# "Senior Werkstudent" would count as a student job. The keys are stable ids;
# the web page shows them in German or English.
LEVELS = {
    "student": r"werkstudent|praktik|intern(ship)?\b|azubi|ausbildung|trainee|duales studium",
    "junior": r"junior|berufseinsteig|einsteiger|graduate|absolvent",
    "senior": r"senior|lead\b|head of|leitung|leiter|principal|teamleit|director",
}
LEVEL_ORDER = ["student", "junior", "none", "senior"]

# How the skills of app/match.py are written. The others start with a capital.
SKILL_NAMES = {
    "aws": "AWS", "c++": "C++", "datev": "DATEV", "dbt": "dbt", "etl": "ETL", "fastapi": "FastAPI",
    "gcp": "GCP", "javascript": "JavaScript", "llm": "LLM", "numpy": "NumPy", "pandas": "pandas",
    "php": "PHP", "postgresql": "PostgreSQL", "power bi": "Power BI", "pytorch": "PyTorch",
    "rag": "RAG", "sap": "SAP", "seo": "SEO", "spring boot": "Spring Boot", "sql": "SQL",
    "tensorflow": "TensorFlow", "typescript": "TypeScript",
}
REMOTE = "remote"  # the city id of ads that are fully remote


def job_level(title: str) -> str:
    """The career level named in a job title, or "none"."""
    for level, pattern in LEVELS.items():
        if re.search(pattern, title, re.IGNORECASE):
            return level
    return "none"


def city_of(location: str) -> str:
    """One name per city, so "Munich" and "München, Bayern" count together.

    German names are used, as most ads use them. Fully remote ads get "remote".
    An ad with several places counts for the first one.
    """
    if location in REMOTE_LOCATIONS:
        return REMOTE
    names = city_names(re.split(r"[;/]", location)[0])
    if not names:
        return location
    # city_names returns the city as written plus its German and English names.
    return next((name for name in names if name in GERMAN_CITY_NAMES.values()),
                min(names, key=len))


def market_stats(ads: Iterable[dict]) -> dict:
    """The numbers for the dashboard.

    Each ad has title, company, location, description and, if known, published
    (a date). Counts are numbers of ads; lists are sorted, largest first.
    """
    ads = list(ads)
    skills, cities, levels, days = Counter(), Counter(), Counter(), Counter()
    remote = 0
    for ad in ads:
        text = f"{ad['title']}\n{ad['description']}"
        skills.update(SKILL_NAMES.get(skill, skill.capitalize()) for skill in extract_skills(text))
        cities[city_of(ad["location"])] += 1
        levels[job_level(ad["title"])] += 1
        remote += ad["location"] in REMOTE_LOCATIONS or bool(REMOTE_WORDS.search(text))
        if ad.get("published"):
            days[ad["published"]] += 1

    by_count = lambda counter, limit: sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:limit]
    newest = max(days, default=None)
    return {
        "ads": len(ads),
        "companies": len({ad["company"] for ad in ads}),
        "remote": remote,
        "skills": by_count(skills, TOP_SKILLS),
        "cities": by_count(cities, TOP_CITIES),
        "levels": [[level, levels[level]] for level in LEVEL_ORDER],
        # Every day from the first to the newest ad, also days without ads,
        # so that the chart's gaps are real. Only the last DAYS days.
        "days": [
            [day.isoformat(), days[day]]
            for day in (date.fromordinal(number) for number in range(
                max(min(days).toordinal(), newest.toordinal() - DAYS + 1), newest.toordinal() + 1))
        ] if newest else [],
    }


def field_stats(pairs: list, saved: dict | None = None) -> dict:
    """The job fields predicted by the classifier (app/fields.py), if it was trained.

    Returns the number of ads per field, largest first, and how often the
    classifier was right on test ads when it was sure enough to name a field,
    so that the page can say how reliable the chart is. field_report is the
    whole test report of app/fields.py (methods, F1 per field, confusion
    matrix), for the "How good is the classifier?" part of the dashboard.
    """
    saved = saved or fields.load()
    if saved is None:
        return {"fields": [], "field_accuracy": None, "field_report": None}
    counts = Counter(fields.predict(saved["model"], pairs))
    return {"fields": sorted(counts.items(), key=lambda item: (-item[1], item[0])),
            "field_accuracy": saved["report"]["confident"]["accuracy"],
            "field_report": saved["report"]}


def stored_market_stats(conn: psycopg.Connection) -> dict:
    """The numbers for the ads in the database."""
    rows = conn.execute(
        "SELECT title, company, location, description, published_at::date FROM jobs").fetchall()
    stats = market_stats(
        {"title": title, "company": company, "location": location,
         "description": description, "published": published}
        for title, company, location, description, published in rows)
    ads = fields.load_ads(conn) if fields.MODEL_FILE.is_file() else []
    return {**stats, **field_stats(fields.pairs_of(ads))}


if __name__ == "__main__":
    with connect() as conn:
        print(json.dumps(stored_market_stats(conn), ensure_ascii=False, indent=1))
