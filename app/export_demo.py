"""Create docs/demo-data.json, the data behind the static demo page in docs/.

A static page has no server, so everything it needs is prepared here: the
made-up ads with their vectors, the settings of the search, and recorded answers
to the evaluation questions. Run this again after changing one of them.
"""

import json
import re
import sys

import numpy as np
from datetime import date
from pathlib import Path

from app import agent, digest, hybrid, match
from app.apply import OUTPUT_FOLDER, file_name
from app.db import COUNTRIES, GERMAN_CITY_NAMES, REMOTE_LOCATIONS, connect
from app.embeddings import embed
from app.evaluate import DATA, cited_numbers, load_ads, use_eval_database
from app.market import field_stats, market_stats
from app.ingest import MAX_TOKENS, split_into_chunks
from app.rag import NO_ANSWERS, answer
from app.web_search import WebResult

OUTPUT = Path("docs/demo-data.json")
# The look, the scripts and the charts, shared by the web page and the demo.
SHARED = Path("app/static")
SHARED_FILES = ["chat.js", "dashboard.js", "favicon.svg", "theme.css", "ui.js"]

# Made-up web pages and questions for the web search examples. The demo shows no
# real search results: the key must stay private, and like the ads, the pages
# are invented so that nobody's texts are published.
WEB_DATA = json.loads(Path(__file__).with_name("web_demo.json").read_text(encoding="utf-8"))

# The evaluation questions in English, for the English version of the demo.
QUESTIONS_EN = {
    "Welche Stellen verlangen Python-Kenntnisse?": "Which jobs require Python skills?",
    "Gibt es Jobs mit Homeoffice in Berlin?": "Are there jobs with home office in Berlin?",
    "Welche Stellen gibt es für Pflegekräfte?": "Which jobs are there for nurses?",
    "Gibt es Ausbildungsplätze?": "Are there apprenticeships?",
    "Welche Jobs im Gesundheitswesen gibt es in Köln?": "Which healthcare jobs are there in Cologne?",
    "Gibt es IT-Stellen in München?": "Are there IT jobs in Munich?",
    "Welche Stelle in der Softwareentwicklung eignet sich für Berufseinsteiger mit "
    "abgeschlossenem Studium?":
        "Which software development job suits a graduate at the start of their career?",
    "Bei welcher Stelle arbeite ich mit Kubernetes?": "In which job would I work with Kubernetes?",
    "Ich habe einen Lkw-Führerschein. Welche Stelle passt zu mir?":
        "I have a truck driving licence. Which job suits me?",
    "Ich habe keine Berufsausbildung. Wo kann ich als Quereinsteiger arbeiten?":
        "I have no vocational training. Where can I work as a career changer?",
    "Gibt es Minijobs?": "Are there mini-jobs?",
    "Welche Stellen gibt es im Marketing?": "Which jobs are there in marketing?",
    "Welche Stellen gibt es in der Buchhaltung oder im Steuerwesen?":
        "Which jobs are there in accounting or tax?",
    "Gibt es handwerkliche Jobs mit Firmenwagen?": "Are there trade jobs with a company car?",
    "Ich möchte mit Kindern oder Jugendlichen arbeiten. Was passt?":
        "I would like to work with children or young people. What fits?",
    "Welche Stellen gibt es in Nürnberg?": "Which jobs are there in Nuremberg?",
    "Gibt es Stellen als Pilot?": "Are there jobs as a pilot?",
    "Gibt es Stellen für Softwareentwickler in Dresden?":
        "Are there jobs for software developers in Dresden?",
    "Gibt es Stellen als Rechtsanwalt?": "Are there jobs as a lawyer?",
    "Gibt es Stellen für Tierärzte?": "Are there jobs for vets?",
}


def copy_shared_files() -> None:
    for name in SHARED_FILES:
        (OUTPUT.parent / name).write_text((SHARED / name).read_text("utf-8"), encoding="utf-8")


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


def example_digest(today: date) -> dict:
    """The daily digest (app/digest.py) for one sample CV, as if all made-up ads were new.

    The demo can't run the digest itself, so it shows this example. The drafts
    are only named, because writing them needs the language model.
    """
    use_eval_database()
    load_ads()
    profile = DATA["profiles"][1]
    with connect() as conn:
        ids = [job_id for (job_id,) in conn.execute("SELECT id FROM jobs").fetchall()]
        found = match.match_jobs(conn, profile["profile"], profile["city"], digest.MAX_LISTED, ids)
    matches = [found_match for found_match in found if found_match.score >= digest.MIN_SCORE]
    drafts = {found_match.url: OUTPUT_FOLDER / file_name(number, found_match, today)
              for number, found_match in enumerate(matches[:digest.DRAFTS], 1)}
    text = digest.format_digest(today, len(ids), matches, drafts, digest.MIN_SCORE)
    # In the evaluation database, the url of an ad is its id, so there is no real link.
    for found_match in matches:
        text = text.replace(f"   {found_match.url}\n", "   (erfundene Anzeige, ohne Link)\n")
    text = text.replace("Anzeigen von Arbeitnow: https://www.arbeitnow.com\n", "")
    return {"profile": profile["profile"], "city": profile["city"], "text": text}


def ad_vectors(ads: list[dict]) -> np.ndarray:
    """One vector per ad, the average of its passages, as in app/fields.py."""
    vectors = np.array([np.mean(ad["vectors"], axis=0) for ad in ads])
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def record_answers(language: str) -> list[dict]:
    """Ask the language model every evaluation question and keep its answers.

    Prints for each question whether the answer cites exactly the expected ads.
    """
    use_eval_database()
    load_ads()
    recorded = []
    for case in DATA["questions"]:
        question = case["question"] if language == "de" else QUESTIONS_EN[case["question"]]
        text, jobs = answer(question, language)
        if text in NO_ANSWERS.values():
            # The web page asks visitors to try again in this case.
            print("  No answer, asking once more:")
            text, jobs = answer(question, language)
        # In the evaluation database, the url of an ad is its id.
        ids = [job[3] for job in jobs]
        recorded.append({"question": question, "answer": text, "ads": ids})
        cited = {ids[number - 1] for number in cited_numbers(text) if number <= len(ids)}
        print(f"  {'ok  ' if cited == set(case['expected']) else 'FAIL'} {question}", flush=True)
    return recorded


def search_made_up_web(query: str, max_results: int = 5) -> list[WebResult]:
    """Stands in for app/web_search.py: the made-up pages closest in meaning."""
    pages = [WebResult(page["title"], page["url"], page["text"]) for page in WEB_DATA["pages"]]
    similarities = embed([f"{page.title}\n{page.text}" for page in pages]) @ embed([query])[0]
    return [pages[index] for index in np.argsort(-similarities)[:max_results]]


def web_problem(text: str, pages: list[WebResult], expected: list[str]) -> str:
    """What is wrong with a web search answer, or "" if it is good."""
    if text in NO_ANSWERS.values():
        return "no answer"
    cited = {int(number) for number in re.findall(r"\bW(\d+)\b", text)}
    if any(not 1 <= number <= len(pages) for number in cited):
        return "cites a page that was never fetched"
    if missing := set(expected) - {pages[number - 1].url for number in cited}:
        return f"doesn't cite {', '.join(sorted(missing))}"
    if pages and not expected:
        return "searched the web although the ads were enough"
    return ""


def record_web_answers(language: str) -> list[dict]:
    """Let the agent (app/agent.py) answer with the made-up ads and web pages.

    Keeps the answer, the tools it chose and what it found, and prints whether
    the answer is as expected. A failure is recorded too, not hidden.
    """
    use_eval_database()
    load_ads()
    agent.search_web = search_made_up_web  # only in this process
    recorded = []
    for case in WEB_DATA["questions"]:
        pages, steps = [], []
        text, jobs = agent.answer(case[language], trace=lambda line: steps.append(line.split(" -> ")[0]),
                                  web_pages=pages, language=language)
        recorded.append({"question": case[language], "answer": text, "steps": steps,
                         "ads": [job[3] for job in jobs], "pages": [page._asdict() for page in pages]})
        problem = web_problem(text, pages, case["expected"])
        print(f"  {'FAIL ' + problem + ':' if problem else 'ok  '} {case[language]}", flush=True)
    return recorded


# Usage: python -m app.export_demo [--keep-answers | --only-files]
if __name__ == "__main__":
    if "--only-files" in sys.argv:  # after a change to the look or the scripts
        copy_shared_files()
        print("Copied " + ", ".join(SHARED_FILES))
        sys.exit()
    if "--keep-answers" in sys.argv:
        old = json.loads(OUTPUT.read_text(encoding="utf-8"))
        recorded_on, answers = old["recordedOn"], old["answers"]
        web = old.get("web")
    else:
        recorded_on = date.today().isoformat()
        answers = {language: record_answers(language) for language in ("de", "en")}
        web = None
    if web is None:
        web = {"recordedOn": date.today().isoformat(),
               "answers": {language: record_web_answers(language) for language in ("de", "en")}}
    data = {
        "settings": export_settings(),
        "ads": (ads := export_ads()),
        "profiles": [{"profile": p["profile"], "city": p["city"]} for p in DATA["profiles"]],
        "recordedOn": recorded_on,
        "answers": answers,
        "web": web,
        "exampleDigest": example_digest(date.today()),
        # The made-up ads have no dates, so the demo has no chart of new ads per day.
        # The fields come from the classifier trained on the real ads, if it was trained.
        "market": {**market_stats(DATA["ads"]), **field_stats(list(zip(
            [f"{ad['title']}\n{ad['description']}" for ad in ads], ad_vectors(ads))))},
    }
    copy_shared_files()
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {OUTPUT} ({OUTPUT.stat().st_size / 1000:.0f} kB)")
