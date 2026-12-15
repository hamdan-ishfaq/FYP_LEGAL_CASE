"""Text from uploaded case papers: PDF, DOCX or plain text, read on this laptop (FR-27).

Scanned pages carry no text and are reported rather than silently read as empty (OCR is
not included).
"""

from __future__ import annotations

import html
import io
import re
import zipfile

import pymupdf

MAX_BYTES = 10_000_000  # an uploaded file, and the text part of a DOCX once unpacked
MAX_CHARS = 400_000


def paper_text(name: str, data: bytes) -> str:
    """The file's text, or ValueError with a message for the user."""
    if len(data) > MAX_BYTES:
        raise ValueError("the file is larger than 10 MB")
    kind = name.lower().rsplit(".", 1)[-1]
    try:
        if kind == "pdf":
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                text = "\n".join(page.get_text() for page in doc)
        elif kind == "docx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if z.getinfo("word/document.xml").file_size > MAX_BYTES:
                    raise ValueError("the document is too large")
                xml = z.read("word/document.xml").decode("utf-8", errors="replace")
            xml = re.sub(r"</w:p>|<w:br/>", "\n", xml)
            text = html.unescape(re.sub(r"<[^>]+>", "", xml))
        elif kind == "txt":
            text = data.decode("utf-8", errors="replace")
        else:
            raise ValueError("upload a .pdf, .docx or .txt file")
    except (pymupdf.FileDataError, zipfile.BadZipFile, KeyError) as e:
        raise ValueError(f"the file could not be read as {kind.upper()}") from e
    text = text.strip()
    if not text:
        raise ValueError("no text found: a scanned file needs OCR, which is not included yet")
    return text[:MAX_CHARS]
