"""Web page and API: send a question, get an answer with links to the job ads."""

import logging
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from app.rag import answer

INDEX_PAGE = Path(__file__).parent / "static" / "index.html"

logger = logging.getLogger("uvicorn.error")

app = FastAPI(
    title="RAG Job Market",
    description="Answers questions about German job ads. Ads from https://www.arbeitnow.com.",
)


class AskRequest(BaseModel):
    """What the client sends. FastAPI rejects anything else with status 422."""

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ]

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


class AskResponse(BaseModel):
    """What the client gets back."""

    answer: str
    sources: list[Source]


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Show the web page."""
    return FileResponse(INDEX_PAGE)


# A normal function instead of "async def": FastAPI then runs it in a separate
# thread, so a slow answer doesn't block other requests.
@app.post("/ask")
def ask(request: AskRequest) -> AskResponse:
    """Answer a question with the stored job ads."""
    try:
        text, jobs = answer(request.question)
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
    )
