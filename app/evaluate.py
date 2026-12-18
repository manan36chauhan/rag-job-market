"""Measure how good the search, the CV matching and the answers are.

The made-up ads, questions and CV profiles, and the ads each of them should
find, are in eval_data.json. They are loaded into a separate database, so the real ads are
never touched.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

from app import agent
from app.db import connect, insert_job, search_jobs
from app.ingest import split_into_chunks
from app.match import match_jobs
from app.rag import ADS_PER_QUESTION, NO_ANSWER, answer

EVAL_DATABASE = "rag_eval"
# The results of the current version. With --check, the evaluation fails if a
# change makes any of them worse, which GitHub runs on every push.
MINIMUMS = {
    "search top 3": 23,
    "search top 5": 25,
    "search top 10": 27,
    "CV best job first": 10,
    "CV best job in top 3": 10,
}
DATA = json.loads(Path(__file__).with_name("eval_data.json").read_text(encoding="utf-8"))


def use_eval_database() -> None:
    """Create the evaluation database if needed and use it from now on."""
    url = os.environ["DATABASE_URL"]
    # CREATE DATABASE isn't allowed inside a transaction, hence autocommit.
    with psycopg.connect(url, autocommit=True) as conn:
        query = "SELECT 1 FROM pg_database WHERE datname = %s"
        if conn.execute(query, (EVAL_DATABASE,)).fetchone() is None:
            conn.execute(f"CREATE DATABASE {EVAL_DATABASE}")
    # connect() in db.py reads this variable, so the search and the answers
    # now use the test ads. This only affects the current process.
    os.environ["DATABASE_URL"] = make_conninfo(url, dbname=EVAL_DATABASE)


def load_ads() -> None:
    """Replace the contents of the evaluation database with the test ads."""
    with connect() as conn:
        # Safety check before deleting anything.
        if conn.info.dbname != EVAL_DATABASE:
            raise RuntimeError(f"Refusing to delete ads from {conn.info.dbname}")
        conn.execute("DELETE FROM jobs")
        for ad in DATA["ads"]:
            header = f"{ad['title']} ({ad['location']})"
            insert_job(
                conn,
                url=ad["id"],  # used to recognize the ad in the results
                title=ad["title"],
                company=ad["company"],
                location=ad["location"],
                description=ad["description"],
                published_at=datetime.now(timezone.utc),
                chunks=split_into_chunks(header, ad["description"]),
            )


def evaluate_search() -> dict[str, int]:
    """Check how many of the expected ads are among the search results."""
    found_3 = found_5 = found_10 = total = 0
    print("SEARCH")
    with connect() as conn:
        for case in DATA["questions"]:
            expected = set(case["expected"])
            if not expected:
                continue  # the search always returns something
            ids = [job[3] for job in search_jobs(conn, case["question"], 10)]
            total += len(expected)
            found_3 += len(expected & set(ids[:3]))
            found_5 += len(expected & set(ids[:5]))
            found_10 += len(expected & set(ids))
            if missing := expected - set(ids):
                print(f"  Not in the top 10: {sorted(missing)} | {case['question']}")
    print(f"  Expected ads in the top 3:  {found_3}/{total} ({found_3 / total:.0%})")
    print(f"  Expected ads in the top 5:  {found_5}/{total} ({found_5 / total:.0%})")
    print(f"  Expected ads in the top 10: {found_10}/{total} ({found_10 / total:.0%})")
    return {"search top 3": found_3, "search top 5": found_5, "search top 10": found_10}


def evaluate_matching() -> dict[str, int]:
    """Check how high the best job for each CV profile is ranked."""
    ranks = []
    print("\nCV MATCHING")
    with connect() as conn:
        for case in DATA["profiles"]:
            matches = match_jobs(conn, case["profile"], case["city"], len(DATA["ads"]))
            rank = [match.url for match in matches].index(case["expected"]) + 1
            ranks.append(rank)
            if rank > 1:
                print(f"  Ranked {rank} instead of 1: {case['expected']}")
    first, top_3 = sum(rank == 1 for rank in ranks), sum(rank <= 3 for rank in ranks)
    print(f"  Best job ranked first:    {first}/{len(ranks)}")
    print(f"  Best job in the top 3:    {top_3}/{len(ranks)}")
    return {"CV best job first": first, "CV best job in top 3": top_3}


def worse_than_minimums(results: dict[str, int]) -> list[str]:
    """Return a line for every result below its minimum."""
    return [f"{name}: {results[name]}, expected at least {minimum}"
            for name, minimum in MINIMUMS.items() if results[name] < minimum]


def cited_numbers(text: str) -> set[int]:
    """Return the ad numbers an answer cites, as in [1] or [2, 3]."""
    groups = re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text)
    return {int(number) for group in groups for number in group.split(",")}


def evaluate_answers(title: str, answer) -> None:
    """Check whether the answers cite exactly the expected ads."""
    perfect = correct = cited_total = expected_total = 0
    print(f"\n{title}")
    for case in DATA["questions"]:
        text, jobs = answer(case["question"])
        ids = {number: job[3] for number, job in enumerate(jobs, 1)}
        cited = {ids.get(number, f"unknown ad {number}") for number in cited_numbers(text)}
        expected = set(case["expected"])

        # An empty reply is a failure, even if no ad was expected.
        passed = cited == expected and text != NO_ANSWER

        correct += len(cited & expected)
        cited_total += len(cited)
        expected_total += len(expected)
        perfect += passed
        print(f"  {'ok  ' if passed else 'FAIL'} {case['question']}", flush=True)
        if not passed:
            print(f"       missing: {sorted(expected - cited)}, wrong: {sorted(cited - expected)}")
            print(f"       answer: {' '.join(text.split())[:300]}")

    print(f"  Questions answered exactly right: {perfect}/{len(DATA['questions'])}")
    print(f"  Expected ads that were named:     {correct}/{expected_total}")
    print(f"  Named ads that were correct:      {correct}/{cited_total}")


if __name__ == "__main__":
    use_eval_database()
    load_ads()
    results = evaluate_search() | evaluate_matching()
    # The answers take several minutes, so they are optional.
    if "--answers" in sys.argv:
        evaluate_answers(f"ANSWERS (one search, {ADS_PER_QUESTION} ads per question)", answer)
    if "--agent" in sys.argv:
        evaluate_answers("AGENT ANSWERS (the model chooses the tools)", agent.answer)
    if "--check" in sys.argv:
        if problems := worse_than_minimums(results):
            # print, not sys.exit(text): the GitHub summary only shows normal output.
            print("\nWORSE THAN BEFORE:\n  " + "\n  ".join(problems))
            sys.exit(1)
        print("\nAll results are at least as good as before.")
