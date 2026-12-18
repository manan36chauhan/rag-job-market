"""Create docs/demo-data.json, the data behind the static demo page in docs/.

A static page has no server, so everything it needs is prepared here: the
made-up ads with their vectors, the settings of the search, and recorded answers
to the evaluation questions. Run this again after changing one of them.
"""

import json
import sys
from datetime import date
from pathlib import Path

from app import hybrid, match
from app.db import COUNTRIES, GERMAN_CITY_NAMES, REMOTE_LOCATIONS
from app.embeddings import embed
from app.evaluate import DATA, load_ads, use_eval_database
from app.ingest import MAX_TOKENS, split_into_chunks
from app.rag import NO_ANSWER, answer

OUTPUT = Path("docs/demo-data.json")


def export_settings() -> dict:
    """Return the values that docs/search.js shares with the Python code."""
    return {
        "maxTokens": MAX_TOKENS,
        "bestPassages": match.BEST_PASSAGES,
        "similarityWeight": match.SIMILARITY_WEIGHT,
        "skillWeight": match.SKILL_WEIGHT,
        "locationWeight": match.LOCATION_WEIGHT,
        "skills": sorted(match.SKILLS),
        "cityNames": GERMAN_CITY_NAMES,
        "countries": sorted(COUNTRIES),
        "remoteLocations": REMOTE_LOCATIONS,
        "bm25": {"k1": hybrid.K1, "b": hybrid.B},
        "rrfK": hybrid.RRF_K,
        "fusionDepth": hybrid.FUSION_DEPTH,
    }


def export_ads() -> list[dict]:
    """Return the made-up ads, each with the vectors of its passages."""
    ads = []
    for ad in DATA["ads"]:
        chunks = split_into_chunks(f"{ad['title']} ({ad['location']})", ad["description"])
        # Four decimals are precise enough and keep the file small.
        vectors = [[round(float(value), 4) for value in vector] for vector in embed(chunks)]
        ads.append({**ad, "vectors": vectors})
    return ads


def record_answers() -> list[dict]:
    """Ask the language model every evaluation question and keep its answers."""
    use_eval_database()
    load_ads()
    recorded = []
    for case in DATA["questions"]:
        text, jobs = answer(case["question"])
        if text == NO_ANSWER:
            # The web page asks visitors to try again in this case.
            print("  No answer, asking once more:")
            text, jobs = answer(case["question"])
        # In the evaluation database, the url of an ad is its id.
        recorded.append(
            {"question": case["question"], "answer": text, "ads": [job[3] for job in jobs]}
        )
        print(f"  {case['question']}", flush=True)
    return recorded


# Usage: python -m app.export_demo [--keep-answers]
if __name__ == "__main__":
    if "--keep-answers" in sys.argv:
        old = json.loads(OUTPUT.read_text(encoding="utf-8"))
        recorded_on, answers = old["recordedOn"], old["answers"]
    else:
        recorded_on, answers = date.today().isoformat(), record_answers()
    data = {
        "settings": export_settings(),
        "ads": export_ads(),
        "profiles": [{"profile": p["profile"], "city": p["city"]} for p in DATA["profiles"]],
        "recordedOn": recorded_on,
        "answers": answers,
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {OUTPUT} ({OUTPUT.stat().st_size / 1000:.0f} kB)")
