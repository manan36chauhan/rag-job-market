"""Send one prepared application by email, but only after you confirm it.

Usage: python -m app.send_application <application file> <email address> [attachments ...]

The file comes from app/apply.py. This shows the complete email first and sends
it only if you type "ja". It refuses letters that still contain placeholders
such as [Name], and files that were already sent. It sends through your own
email account, so the email also appears in your Sent folder.
"""

import mimetypes
import os
import re
import smtplib
import sys
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from app.rag import NO_ANSWER

LETTER_START = "## Anschreiben (Entwurf)"
LETTER_END = "## Vor dem Absenden prüfen"
SENT_MARK = "Gesendet am"
# Text in square brackets, such as [Name] or [Datum], that still has to be replaced.
PLACEHOLDER = re.compile(r"\[[^\]\n]{1,40}\]")
# One plain address. Commas or line breaks could add more recipients.
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


class SendError(Exception):
    """The email can't be sent. The message says why."""


def read_application(text: str) -> tuple[str, str]:
    """Return the subject and the letter, or say what still has to be fixed."""
    if SENT_MARK in text:
        raise SendError("This application was already sent (see the end of the file).")
    if LETTER_START not in text or LETTER_END not in text:
        raise SendError("The file has no letter. Create it with app/apply.py.")
    letter = text.split(LETTER_START, 1)[1].split(LETTER_END, 1)[0].strip()
    if not letter or letter == NO_ANSWER:
        raise SendError("The letter is empty.")
    placeholders = sorted(set(PLACEHOLDER.findall(letter)))
    if placeholders:
        raise SendError(f"Replace these placeholders first: {', '.join(placeholders)}")
    # The first line is "# <job title> – <company>".
    title = text.splitlines()[0].removeprefix("# ").split(" – ")[0].strip()
    return f"Bewerbung als {title}", letter


def build_email(sender: str, recipient: str, subject: str, letter: str,
                attachments: list[Path]) -> EmailMessage:
    """Put the email together, with the attachments."""
    if not EMAIL_ADDRESS.fullmatch(recipient):
        raise SendError(f"Not one valid email address: {recipient!r}")
    message = EmailMessage()
    message["From"] = formataddr((os.environ.get("SENDER_NAME", ""), sender))
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(letter)
    for path in attachments:
        if not path.is_file():
            raise SendError(f"Attachment not found: {path}")
        if path.stat().st_size > MAX_ATTACHMENT_BYTES:
            raise SendError(f"Attachment larger than 10 MB: {path}")
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        main_type, sub_type = kind.split("/")
        message.add_attachment(path.read_bytes(), maintype=main_type, subtype=sub_type,
                               filename=path.name)
    return message


def preview(message: EmailMessage, attachments: list[Path]) -> str:
    """Everything that will be sent, as you will check it."""
    files = ", ".join(f"{path.name} ({path.stat().st_size // 1024} KB)" for path in attachments)
    return (
        f"From:    {message['From']}\nTo:      {message['To']}\n"
        f"Subject: {message['Subject']}\nFiles:   {files or '-'}\n"
        f"{'-' * 60}\n{message.get_body().get_content().strip()}\n{'-' * 60}"
    )


def send(message: EmailMessage, user: str, password: str) -> None:
    """Send through the email account's SMTP server, encrypted."""
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    try:
        with smtplib.SMTP_SSL(host, port, timeout=30) as server:
            try:
                server.login(user, password)
            # Gmail sometimes just hangs up instead of refusing the login.
            except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected):
                raise SendError(
                    f"{host} refused the login. Check SMTP_USER. For Gmail, SMTP_PASSWORD "
                    "must be an app password, not your normal password.") from None
            server.send_message(message)
    except (smtplib.SMTPException, OSError) as error:
        raise SendError(f"Sending failed: {error}") from None


def main(arguments: list[str], ask=input) -> None:
    if len(arguments) < 2:
        raise SendError(__doc__.split("\n\n")[1])
    path, recipient = Path(arguments[0]), arguments[1].strip()
    attachments = [Path(name) for name in arguments[2:]]
    user, password = os.environ.get("SMTP_USER", ""), os.environ.get("SMTP_PASSWORD", "")
    if not user or not password:
        raise SendError("SMTP_USER or SMTP_PASSWORD is missing. Add them to .env "
                        "(see .env.example).")

    text = path.read_text("utf-8")
    subject, letter = read_application(text)
    message = build_email(user, recipient, subject, letter, attachments)
    print(preview(message, attachments))
    try:
        reply = ask('Type "ja" to send this email. Anything else cancels: ')
    except EOFError:  # no keyboard, for example in a script
        reply = ""
    if reply.strip().lower() != "ja":
        print("Cancelled. Nothing was sent.")
        return

    send(message, user, password)
    # Recorded in the file, so the same application can't be sent twice by mistake.
    with path.open("a", encoding="utf-8") as file:
        file.write(f"\n{SENT_MARK} {datetime.now():%Y-%m-%d %H:%M} an {recipient}\n")
    print(f"Sent to {recipient}.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except SendError as error:
        sys.exit(f"Error: {error}")
