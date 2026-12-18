"""Daily job digest: load new ads, match them to your CV and send yourself a summary.

Usage: python -m app.digest <CV as text, PDF or photo> [--city Potsdam] [--pages 1]
                            [--drafts 2] [--min-score 0.35] [--email] [--no-fetch]

One run does five steps:
1. Loads the newest ads from Arbeitnow (app/ingest.py).
2. Takes the ads that were added since the last digest.
3. Scores them against the CV (app/match.py) and keeps the ones above --min-score.
4. Writes cover letter drafts for the best few (app/apply.py).
5. Saves the digest in private/digests/ and, with --email, sends it to your own
   address (DIGEST_TO, or else SMTP_USER).

Nothing is ever sent to a company: you read the digest and decide yourself.
Windows Task Scheduler can start it every morning (see the README).
"""

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

import psycopg

from app.apply import write_drafts
from app.cv_reader import CVReadError, read_cv_file
from app.db import connect
from app.ingest import ingest
from app.match import Match, match_jobs
from app.send_application import EMAIL_ADDRESS, SendError, send

FOLDER = Path("private/digests")
# Remembers the newest ad of the last digest, so each ad is reported only once.
STATE_FILE = FOLDER / "state.json"
MIN_SCORE = 0.35   # the best real ads for the sample CV score about 0.45
MAX_LISTED = 10    # jobs listed in one digest
DRAFTS = 2         # cover letter drafts, about a minute each
FIRST_RUN_DAYS = 7  # without a state file: ads published in the last 7 days count as new


def read_last_id(path: Path = STATE_FILE) -> int | None:
    """The id of the newest ad in the last digest, or None before the first one."""
    if not path.is_file():
        return None
    return json.loads(path.read_text("utf-8"))["last_job_id"]


def save_last_id(last_id: int, path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"last_job_id": last_id}), encoding="utf-8")


def new_job_ids(conn: psycopg.Connection, last_id: int | None, now: datetime) -> list[int]:
    """The ads added since the last digest.

    The ids count up, so a larger id means the ad was stored later. That also
    covers ads loaded by hand between two digests.
    """
    if last_id is None:
        rows = conn.execute("SELECT id FROM jobs WHERE published_at >= %s",
                            (now - timedelta(days=FIRST_RUN_DAYS),)).fetchall()
    else:
        rows = conn.execute("SELECT id FROM jobs WHERE id > %s", (last_id,)).fetchall()
    return [job_id for (job_id,) in rows]


def format_digest(today: date, new_count: int, matches: list[Match], drafts: dict[str, Path],
                  min_score: float) -> str:
    """The digest as plain text, readable in a file and in an email."""
    lines = [f"Stellen-Digest vom {today:%d.%m.%Y}", "",
             f"Neue Anzeigen: {new_count}. Davon passend (Passung ab {min_score:.2f}): {len(matches)}."]
    if not matches:
        lines += ["", "Heute ist keine neue Anzeige dabei, die gut zum Lebenslauf passt."]
    for number, match in enumerate(matches, 1):
        lines += [
            "",
            f"{number}. {match.title} – {match.company} ({match.location})",
            f"   Passung {match.score:.2f}"
            f" | passend: {', '.join(match.shared_skills) or '-'}"
            f" | fehlt: {', '.join(match.missing_skills) or '-'}",
            f"   {match.url}",
        ]
        if match.url in drafts:
            lines.append(f"   Entwurf: {drafts[match.url].as_posix()}")
    lines += ["", "Nichts wurde an Firmen gesendet. Prüfe jeden Entwurf, bevor du dich bewirbst.",
              "Anzeigen von Arbeitnow: https://www.arbeitnow.com"]
    return "\n".join(lines) + "\n"


def build_email(sender: str, recipient: str, today: date, match_count: int,
                body: str) -> EmailMessage:
    """An email from you to yourself."""
    if not EMAIL_ADDRESS.fullmatch(recipient):
        raise SendError(f"Not one valid email address: {recipient!r}")
    message = EmailMessage()
    message["From"] = formataddr(("Stellen-Digest", sender))
    message["To"] = recipient
    message["Subject"] = f"Stellen-Digest {today:%d.%m.}: {match_count} passende neue Stellen"
    message.set_content(body)
    return message


def run(profile: str, city: str = "", pages: int = 1, drafts: int = DRAFTS,
        min_score: float = MIN_SCORE, email: bool = False, fetch: bool = True,
        folder: Path = FOLDER, today: date | None = None) -> Path:
    """Run all steps and return the digest file."""
    today = today or date.today()
    if email:
        # Checked first, so a missing setting doesn't cost a whole run.
        user, password = os.environ.get("SMTP_USER", ""), os.environ.get("SMTP_PASSWORD", "")
        if not user or not password:
            raise SendError("SMTP_USER or SMTP_PASSWORD is missing in .env (see .env.example).")
        recipient = os.environ.get("DIGEST_TO", "").strip() or user

    if fetch:
        ingest(pages)
    with connect() as conn:
        state_file = folder / STATE_FILE.name
        new_ids = new_job_ids(conn, read_last_id(state_file), datetime.now(timezone.utc))
        matches = [match for match in match_jobs(conn, profile, city, MAX_LISTED, new_ids)
                   if match.score >= min_score] if new_ids else []
        descriptions = {
            match.url: conn.execute("SELECT description FROM jobs WHERE url = %s LIMIT 1",
                                    (match.url,)).fetchone()[0]
            for match in matches[:drafts]
        }
        newest_id = conn.execute("SELECT coalesce(max(id), 0) FROM jobs").fetchone()[0]

    print(f"New ads: {len(new_ids)}, fitting: {len(matches)}")
    if descriptions:
        print("Writing cover letter drafts. This takes about a minute per job.")
    try:
        files = write_drafts(profile, matches[:drafts], descriptions,
                             progress=lambda line: print(line, flush=True))
        problem = ""
    except OSError as error:  # the language model isn't reachable: send the digest anyway
        files, problem = [], f"Keine Entwürfe: Das Sprachmodell war nicht erreichbar ({error})."
        print(problem)
    body = format_digest(today, len(new_ids), matches,
                         {match.url: path for match, path in zip(matches, files)}, min_score)
    if problem:
        body += f"\n{problem}\n"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{today.isoformat()}.md"
    path.write_text(body, encoding="utf-8")

    if email:
        send(build_email(user, recipient, today, len(matches), body), user, password)
        print(f"Digest sent to {recipient}.")
    # Saved last: if something failed above, the next run reports the same ads again.
    save_last_id(newest_id, state_file)
    return path


def main(arguments: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.digest", description=__doc__.split("\n")[0])
    parser.add_argument("cv", type=Path, help="CV as text, PDF or photo")
    parser.add_argument("--city", default=os.environ.get("DIGEST_CITY", ""),
                        help="adds points for jobs in this city or remote")
    parser.add_argument("--pages", type=int, default=1, help="pages of ads to load (300 each)")
    parser.add_argument("--drafts", type=int, default=DRAFTS, help="cover letter drafts to write")
    parser.add_argument("--min-score", type=float, default=MIN_SCORE)
    parser.add_argument("--email", action="store_true", help="send the digest to your own address")
    parser.add_argument("--no-fetch", dest="fetch", action="store_false",
                        help="don't load new ads, only use the stored ones")
    options = parser.parse_args(arguments)
    profile = read_cv_file(options.cv)
    path = run(profile, options.city, options.pages, options.drafts, options.min_score,
               options.email, options.fetch)
    print(f"\n{path.read_text('utf-8')}\nSaved in {path}")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (CVReadError, SendError, FileNotFoundError) as error:
        sys.exit(f"Error: {error}")
