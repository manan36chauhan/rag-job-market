"""Web page and API: ask questions about the job ads, or match a CV to them."""

import json
import logging
import os
import queue
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from app.chatbot import Turn, reply
from app.cv_reader import MAX_BYTES, CVReadError, read_cv
from app.db import connect
from app.market import stored_market_stats
from app.match import match_jobs

STATIC = Path(__file__).parent / "static"
INDEX_PAGE = STATIC / "index.html"

logger = logging.getLogger("uvicorn.error")

app = FastAPI(
    title="RAG Job Market",
    description="Answers questions about German job ads. Ads from https://www.arbeitnow.com.",
)


class EarlierTurn(BaseModel):
    """An earlier question of the chat with its answer."""

    question: Annotated[str, StringConstraints(max_length=500)]
    answer: Annotated[str, StringConstraints(max_length=20000)]


class AskRequest(BaseModel):
    """What the client sends. FastAPI rejects anything else with status 422."""

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    # The chat so far, oldest first. The server stores no chats, so the page sends
    # it along. The model gets the last few turns (app/chatbot.py).
    history: Annotated[list[EarlierTurn], Field(max_length=20)] = []
    # The language of the page. Answers follow the language of the question.
    language: Literal["de", "en"] = "de"
    # Lets the agent search the web when the stored ads don't answer the
    # question (app/agent.py). Needs TAVILY_API_KEY and costs Tavily credits.
    web: bool = False

    # The example shown on the test page.
    model_config = {
        "json_schema_extra": {"examples": [{"question": "Gibt es Jobs mit Homeoffice in Berlin?"}]}
    }


class Source(BaseModel):
    """One ad given to the model. The number matches the [1] in the answer."""

    number: int
    title: str
    company: str
    location: str
    url: str
    similarity: float


class WebPage(BaseModel):
    """One web page found by the web search. The number matches the [W1] in the answer."""

    number: int
    title: str
    url: str


class AskResponse(BaseModel):
    """What the client gets back."""

    answer: str
    sources: list[Source]
    # Only filled when web search was allowed.
    web_pages: list[WebPage] = []
    # The question that was searched for: a follow-up is completed first. Empty
    # if the answer needed no search, as for a greeting.
    searched: str = ""


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Show the web page."""
    return FileResponse(INDEX_PAGE)


class MarketStats(BaseModel):
    """Numbers about the stored ads. Lists are [name, number of ads], largest first."""

    ads: int
    companies: int
    remote: int
    skills: list[tuple[str, int]]
    cities: list[tuple[str, int]]
    levels: list[tuple[str, int]]
    days: list[tuple[str, int]]
    # Empty until the classifier is trained with: python -m app.fields
    fields: list[tuple[str, int]] = []
    field_accuracy: float | None = None
    # The classifier's test report: see cross_validate() in app/fields.py.
    field_report: dict | None = None


@app.get("/market")
def market() -> MarketStats:
    """Which skills, places and career levels the stored ads ask for."""
    try:
        with connect() as conn:
            return MarketStats(**stored_market_stats(conn))
    except psycopg.OperationalError as error:
        logger.exception("Could not count the ads")
        raise HTTPException(503, "The database is not available.") from error


class MatchRequest(BaseModel):
    """A CV as plain text, and optionally the preferred city."""

    profile: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=30, max_length=20000)
    ]
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""


class JobMatch(BaseModel):
    """One job with its score from 0 to 1 and the reasons for it."""

    title: str
    company: str
    location: str
    url: str
    score: float
    similarity: float
    shared_skills: list[str]
    missing_skills: list[str]
    location_fits: bool


@app.post("/match")
def match(request: MatchRequest) -> list[JobMatch]:
    """Rank the stored jobs for a CV. The CV is not stored."""
    try:
        with connect() as conn:
            matches = match_jobs(conn, request.profile, request.city)
    except psycopg.OperationalError as error:
        logger.exception("Could not match the CV")
        raise HTTPException(503, "The database is not available.") from error
    return [JobMatch(**found._asdict()) for found in matches]


class CVText(BaseModel):
    """The text found in an uploaded CV."""

    text: str


@app.post("/cv-text")
def cv_text(file: UploadFile) -> CVText:
    """Read the text of a CV from a PDF or a photo. The file is not stored."""
    # One byte more than allowed, so that read_cv can tell that it is too large.
    data = file.file.read(MAX_BYTES + 1)
    try:
        text = read_cv(data)
    except CVReadError as error:
        raise HTTPException(422, str(error)) from error
    # The same limit as for the CV text in /match
    return CVText(text=text[:20000])


# A normal function instead of "async def": FastAPI then runs it in a separate
# thread, so a slow answer doesn't block other requests.
@app.post("/ask")
def ask(request: AskRequest) -> AskResponse:
    """Answer a message: with the job ads, with the web if allowed, or as a normal chat."""
    check_web_key(request)
    return create_answer(request)


def check_web_key(request: AskRequest) -> None:
    if request.web and not os.environ.get("TAVILY_API_KEY", "").strip():
        raise HTTPException(409, "Web search needs TAVILY_API_KEY in .env.")


def create_answer(request: AskRequest, listen=None) -> AskResponse:
    """The work behind /ask and /ask/stream. listen follows it, see app/rag.py."""
    pages = []
    try:
        text, jobs, searched = reply(
            request.question, [Turn(turn.question, turn.answer) for turn in request.history],
            request.language, web_pages=pages if request.web else None, listen=listen)
    except (OSError, psycopg.OperationalError) as error:
        # Ollama or the database can't be reached, or took too long. The
        # details go to the log, not to the client.
        logger.exception("Could not answer the question")
        raise HTTPException(503, "The database or the language model is not available.") from error

    return AskResponse(
        answer=text,
        sources=[
            Source(
                number=number,
                title=title,
                company=company,
                location=location,
                url=url,
                similarity=round(similarity, 3),
            )
            for number, (title, company, location, url, _, similarity) in enumerate(jobs, 1)
        ],
        web_pages=[WebPage(number=number, title=page.title, url=page.url)
                   for number, page in enumerate(pages, 1)],
        searched=searched,
    )


class Stopped(Exception):
    """The visitor stopped the answer or closed the page."""


@app.post("/ask/stream", response_class=StreamingResponse)
def ask_stream(request: AskRequest) -> StreamingResponse:
    """Like /ask, but sends the answer while it is written, as one JSON object per line.

    "status" says what is happening, "thinking" and "text" are the next pieces of the
    reasoning and of the answer, and "done" has the same fields as the reply of /ask. "error" ends a failed answer.
    """
    check_web_key(request)
    return StreamingResponse(answer_events(request), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store"})


def answer_events(request: AskRequest) -> Iterator[str]:
    """Run the work in a second thread and pass on its events as lines of JSON."""
    events: queue.Queue = queue.Queue()
    stopped = threading.Event()

    def listen(event: dict) -> None:
        if stopped.is_set():
            raise Stopped  # ends the work, and with it the connection to the model
        if event.get("text") != "":  # some pieces have no text
            events.put(event)

    def work() -> None:
        try:
            events.put({"type": "done", **create_answer(request, listen).model_dump()})
        except Stopped:
            pass
        except Exception as error:
            # The headers are already sent, so an error can't change the status
            # any more. As always, the details only go to the log.
            if not isinstance(error, HTTPException):  # that one is already logged
                logger.exception("Could not answer the question")
            events.put({"type": "error"})
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()
    try:
        while True:
            try:
                event = events.get(timeout=1)
            except queue.Empty:
                yield "\n"  # an empty line, to notice when the visitor has left
                continue
            if event is None:
                return
            yield json.dumps(event, ensure_ascii=False) + "\n"
    finally:
        stopped.set()


# The files the page loads, shared with the online demo. Only these are served.
SHARED_FILES = {
    "chat.js": "text/javascript",
    "dashboard.js": "text/javascript",
    "ui.js": "text/javascript",
    "theme.css": "text/css",
    "favicon.svg": "image/svg+xml",
}


@app.get("/{name}", include_in_schema=False)
def shared_file(name: str) -> FileResponse:
    """The look and the scripts of the page."""
    if name not in SHARED_FILES:
        raise HTTPException(404, "Not found")
    return FileResponse(STATIC / name, media_type=SHARED_FILES[name])
