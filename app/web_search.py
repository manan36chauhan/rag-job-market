"""Search the web for job ads with the Tavily search API.

This is meant for questions that the stored ads can't answer. Tavily is a
search service for programs, so this doesn't scrape any search engine or job
board. The free plan includes 1,000 credits a month, and one search costs one.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from typing import NamedTuple

API_URL = "https://api.tavily.com/search"
MAX_RESULTS = 5
# The text of a result is a few short passages of the page, not the whole ad.
MAX_TEXT_CHARS = 1500

# What the API's error codes mean, in words that help to fix the problem.
ERRORS = {
    401: "The Tavily key is wrong. Check TAVILY_API_KEY in .env.",
    429: "Too many searches at once. Wait a moment and try again.",
    432: "The Tavily credits for this month are used up.",
    433: "The pay-as-you-go limit set in your Tavily account is reached.",
}


class WebResult(NamedTuple):
    title: str
    url: str
    text: str


class WebSearchError(Exception):
    """The search didn't work. The message says why."""


def search_web(query: str, max_results: int = MAX_RESULTS) -> list[WebResult]:
    """Return the web pages that fit the query best."""
    # The key is read here and not at import, so the rest of the project works without it.
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not key:
        raise WebSearchError("TAVILY_API_KEY is missing. Add it to .env (see .env.example).")
    body = {
        "query": query,
        "max_results": max_results,
        "search_depth": "basic",  # costs 1 credit, "advanced" costs 2
        "country": "germany",  # prefers German pages, but doesn't exclude others
    }
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            results = json.load(response)["results"]
    except urllib.error.HTTPError as error:
        raise WebSearchError(ERRORS.get(error.code, f"Tavily answered with error {error.code}.")) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise WebSearchError(f"Tavily can't be reached: {error}") from error

    return [
        WebResult(
            title=result.get("title") or result["url"],
            url=result["url"],
            text=" ".join((result.get("content") or "").split())[:MAX_TEXT_CHARS],
        )
        for result in results
        # Only real web pages, so that a link can never run code in the browser.
        if result.get("url", "").startswith(("https://", "http://"))
    ]


# Searches the web once: python -m app.web_search "your search"
if __name__ == "__main__":
    query = sys.argv[1] if len(sys.argv) > 1 else "AI Engineer Stellenangebot Potsdam"
    try:
        found = search_web(query)
    except WebSearchError as error:
        sys.exit(f"Error: {error}")
    print(f"Search: {query}\nResults: {len(found)}\n")
    for number, result in enumerate(found, 1):
        print(f"[{number}] {result.title}\n    {result.url}\n    {result.text[:200]}\n")
