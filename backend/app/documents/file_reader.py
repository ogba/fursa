"""Get the text and the logo out of a tender file.

Input: the bytes of a .pdf, .txt or .md file. Output: plain text that the agent can read.
database/tender_store.py uses this file when it saves a tender.
"""

import logging
from functools import lru_cache
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

logger = logging.getLogger("fursa")

NEW_PAGE = "\f"  # this character marks where a new page starts in the text
MINIMUM_DOCUMENT_LENGTH = 100  # characters
MAXIMUM_LOGO_SIZE = (600, 600)  # we make big logos smaller


@lru_cache(maxsize=16)  # reading a big PDF takes a second or two, so we remember the last files
def read_tender_file(file_name: str, file_content: bytes) -> tuple[str, str]:
    """Return the title and the text of a file. The title is empty if the file has none."""
    # Step 1: Refuse files that we can't read
    file_name = file_name.lower()
    if not file_name.endswith((".pdf", ".txt", ".md")):
        raise ValueError("Please use a .pdf, .txt or .md file.")

    # Step 2: Get the text. A damaged file can fail in many ways, so we catch every kind of error
    try:
        if file_name.endswith(".pdf"):
            title, document_text = _read_pdf(file_content)
        else:
            title = ""
            document_text = file_content.decode("utf-8-sig")  # turns bytes into text, also for Arabic
    except Exception as error:
        raise ValueError("I can't open this file. It may be damaged or locked.") from error

    # Step 3: Clean the text. PostgreSQL can't save the character \x00, and some PDF files have it
    title = title.replace("\x00", "").strip()
    document_text = document_text.replace("\x00", "").replace("\r\n", "\n").strip()

    # Step 4: A scanned PDF is only a picture, so it gives almost no text
    if len(document_text) < MINIMUM_DOCUMENT_LENGTH:
        raise ValueError("I can't find enough text in this file. A scanned picture does not work.")
    return title, document_text


def _read_pdf(file_content: bytes) -> tuple[str, str]:
    """The title and the text of a PDF. BytesIO lets the library read our bytes like a file on the disk."""
    pdf_reader = PdfReader(BytesIO(file_content))
    title = ""
    if pdf_reader.metadata and pdf_reader.metadata.title:
        title = pdf_reader.metadata.title
    pages = [page.extract_text() + "\n" for page in pdf_reader.pages]
    return title, NEW_PAGE.join(pages)


@lru_cache(maxsize=16)
def read_logo(file_content: bytes) -> bytes | None:
    """The logo of the organisation as a PNG: the first picture on page 1 that has the shape of a logo."""
    try:
        first_page = PdfReader(BytesIO(file_content)).pages[0]
        for picture in first_page.images:
            if picture.image and _looks_like_a_logo(picture.image):
                return _convert_to_small_png(picture.image)
    except Exception:  # noqa: BLE001 - a strange picture must never stop an upload
        logger.warning("could not read a logo from this file")
    return None


def _looks_like_a_logo(image: Image.Image) -> bool:
    """Not too small (an icon), and not too long (a line or a banner)."""
    shorter_side = min(image.size)
    longer_side = max(image.size)
    return shorter_side >= 100 and longer_side <= 5 * shorter_side


def _convert_to_small_png(image: Image.Image) -> bytes:
    """Make a big picture smaller. All logos become PNG, so the screen needs only one format."""
    image = image.convert("RGBA")
    image.thumbnail(MAXIMUM_LOGO_SIZE, Image.Resampling.LANCZOS)
    png_output = BytesIO()
    image.save(png_output, "PNG")
    return png_output.getvalue()
