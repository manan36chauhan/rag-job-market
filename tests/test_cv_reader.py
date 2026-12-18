"""Tests for reading CVs. The files are made in memory, so no real CV is needed."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.cv_reader import CVReadError, MAX_BYTES, prepare, read_cv

LINES = ["Lebenslauf Maria Beispiel", "Python Entwicklerin in Berlin", "Kenntnisse: Docker und SQL"]


def text_pdf(lines: list[str]) -> bytes:
    """A minimal PDF that contains the lines as text, as a word processor makes it."""
    content = "BT /F1 14 Tf 72 720 Td " + " ".join(f"({line}) Tj 0 -24 Td" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    pdf += "".join(f"{offset:010} 00000 n \n" for offset in offsets).encode()
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return pdf


def picture(lines: list[str]) -> Image.Image:
    """An image of the lines, like a scan or a photo of a printed CV."""
    image = Image.new("RGB", (1400, 400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=48)
    for number, line in enumerate(lines):
        draw.text((60, 60 + number * 100), line, fill=(40, 40, 40), font=font)
    return image


def file_bytes(image: Image.Image, kind: str) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, kind)
    return buffer.getvalue()


def test_text_pdf_is_read_directly():
    lines = LINES + ["Berufserfahrung: vier Jahre Webentwicklung mit FastAPI"]
    text = read_cv(text_pdf(lines))
    assert text.splitlines() == lines


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "PDF"])
def test_photos_and_scans_are_read_with_ocr(kind):
    # Saved as PDF, the image becomes a scanned PDF without any text in it.
    text = read_cv(file_bytes(picture(LINES), kind))
    for word in ["Lebenslauf", "Python", "Entwicklerin", "Berlin", "Docker", "SQL"]:
        assert word in text


def test_sideways_phone_photo_is_turned():
    image = Image.new("RGB", (400, 200), "white")
    exif = image.getexif()
    exif[0x0112] = 6  # "turn 90 degrees to show it", as phones write it
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    prepared = prepare(Image.open(buffer))
    assert prepared.height > prepared.width
    assert prepared.mode == "L"  # grey


@pytest.mark.parametrize("data, problem", [
    (b"Hello, this is not a CV file", "neither"),
    (b"%PDF-1.4 broken", "can't be read"),
    (b"x" * (MAX_BYTES + 1), "10 MB"),
    (file_bytes(Image.new("RGB", (800, 600), "white"), "PNG"), "No text"),
])
def test_unreadable_files_are_explained(data, problem):
    with pytest.raises(CVReadError, match=problem):
        read_cv(data)
