"""Get the text and the logo out of a tender file.

Input: the bytes of a .pdf, .txt or .md file. Output: plain text that the agent can read.
"""

import logging
from functools import lru_cache
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

log = logging.getLogger("fursa")

NEW_PAGE = "\f"  # this character marks where a new page starts in the text
SHORTEST_DOCUMENT = 100  # characters
LOGO_SIZE = (600, 600)  # we make big logos smaller


@lru_cache(maxsize=16)  # reading a big PDF takes a second or two, so we remember the last files
def read_file(name: str, content: bytes) -> tuple[str, str]:
    """Return the title and the text of a file. The title is empty if the file has none."""
    name = name.lower()
    if not name.endswith((".pdf", ".txt", ".md")):
        raise ValueError("Please use a .pdf, .txt or .md file.")

    try:
        if name.endswith(".pdf"):
            title, text = _read_pdf(content)
        else:
            title, text = "", content.decode("utf-8-sig")
    except Exception as error:
        raise ValueError("I can't open this file. It may be damaged or locked.") from error

    # PostgreSQL can't save the character \x00, and some PDF files have it
    title = title.replace("\x00", "").strip()
    text = text.replace("\x00", "").replace("\r\n", "\n").strip()
    if len(text) < SHORTEST_DOCUMENT:
        raise ValueError("I can't find enough text in this file. A scanned picture does not work.")
    return title, text


def _read_pdf(content: bytes) -> tuple[str, str]:
    pdf = PdfReader(BytesIO(content))
    title = ""
    if pdf.metadata and pdf.metadata.title:
        title = pdf.metadata.title
    pages = [page.extract_text() + "\n" for page in pdf.pages]
    return title, NEW_PAGE.join(pages)


@lru_cache(maxsize=16)
def read_logo(content: bytes) -> bytes | None:
    """The logo of the organisation as a PNG: the first picture on page 1 that has the shape of a logo."""
    try:
        first_page = PdfReader(BytesIO(content)).pages[0]
        for picture in first_page.images:
            if picture.image and _looks_like_a_logo(picture.image):
                return _to_small_png(picture.image)
    except Exception:  # noqa: BLE001 - a strange picture must never stop an upload
        log.warning("could not read a logo from this file")
    return None


def _looks_like_a_logo(image: Image.Image) -> bool:
    """Not too small (an icon), and not too long (a line or a banner)."""
    shorter_side = min(image.size)
    longer_side = max(image.size)
    return shorter_side >= 100 and longer_side <= 5 * shorter_side


def _to_small_png(image: Image.Image) -> bytes:
    image = image.convert("RGBA")
    image.thumbnail(LOGO_SIZE, Image.Resampling.LANCZOS)
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()
