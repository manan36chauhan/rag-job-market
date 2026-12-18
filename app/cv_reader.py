"""Read the text of a CV from a PDF or a photo.

A PDF made from a text document contains the text, so it is read directly.
A scanned PDF or a photo only contains pixels. Then optical character
recognition (OCR) is needed: the image is cleaned up, and Tesseract
recognises the letters. The CV is only read in memory and never stored.
"""

import io
import re
import sys
from pathlib import Path

import pypdf
import pypdfium2
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 5
# A PDF with less text than this is treated as scanned, and read with OCR.
MIN_TEXT_CHARS = 100
# German and English, the languages of most CVs here.
OCR_LANGUAGES = "deu+eng"
# PDF pages are measured in points (72 per inch). Tesseract works best at
# about 300 dots per inch, so pages are rendered at that resolution.
PDF_SCALE = 300 / 72
# Smaller images are enlarged, because Tesseract misses small letters.
MIN_WIDTH = 1600


class CVReadError(Exception):
    """The file can't be read. The message says why."""


def prepare(image: Image.Image) -> Image.Image:
    """Clean up an image for OCR."""
    # Phones often store a photo sideways, with a note on how to turn it.
    image = ImageOps.exif_transpose(image)
    # Colour doesn't help to recognise letters, and grey is faster.
    image = ImageOps.grayscale(image)
    if image.width < MIN_WIDTH:
        factor = MIN_WIDTH / image.width
        image = image.resize((MIN_WIDTH, round(image.height * factor)), Image.Resampling.LANCZOS)
    # Stretches the brightness, so that grey text on grey paper becomes black on white.
    return ImageOps.autocontrast(image, cutoff=1)


def recognise(image: Image.Image) -> str:
    """Return the text in an image."""
    return pytesseract.image_to_string(prepare(image), lang=OCR_LANGUAGES)


def read_pdf(data: bytes) -> str:
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise CVReadError("The PDF is password-protected.")
        if len(reader.pages) > MAX_PAGES:
            raise CVReadError(f"The PDF has more than {MAX_PAGES} pages.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        if len(text.strip()) >= MIN_TEXT_CHARS:
            return text
        # Hardly any text, so the pages are probably scanned images.
        document = pypdfium2.PdfDocument(data)
        return "\n".join(recognise(page.render(scale=PDF_SCALE).to_pil()) for page in document)
    except (pypdf.errors.PyPdfError, pypdfium2.PdfiumError) as error:
        raise CVReadError("The PDF can't be read.") from error


def read_image(data: bytes) -> str:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    # DecompressionBombError: a small file that would unpack into a huge image.
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise CVReadError("The file is neither a PDF nor an image.") from error
    return recognise(image)


def clean(text: str) -> str:
    """Remove extra spaces and empty lines that PDFs and OCR leave behind."""
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def read_cv(data: bytes) -> str:
    """Return the text of a CV given as PDF or image file content."""
    if len(data) > MAX_BYTES:
        raise CVReadError("The file is larger than 10 MB.")
    # The first bytes say what a file is. The file name could be wrong.
    text = clean(read_pdf(data) if data.startswith(b"%PDF") else read_image(data))
    if not text:
        raise CVReadError("No text was found in the file.")
    return text


def read_cv_file(path: Path) -> str:
    """Read a CV from a text file, a PDF or an image."""
    if path.suffix.lower() in {".txt", ".md"}:
        return path.read_text("utf-8-sig")
    return read_cv(path.read_bytes())


# Shows the text that was found: python -m app.cv_reader private/cv.pdf
if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m app.cv_reader <CV file>")
    try:
        print(read_cv_file(Path(sys.argv[1])))
    except CVReadError as error:
        sys.exit(f"Error: {error}")
