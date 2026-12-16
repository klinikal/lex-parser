"""Cheap, cacheable plain-text extraction from the ground-truth PDF.

Used to check parsed JSON against the PDF (the Official Journal's own
typeset text) as independent ground truth, without re-reading page images
every time — extract once, cache to a .txt file alongside the PDF, then
read/search the cache.
"""

import re
from pathlib import Path

from pypdf import PdfReader

_WHITESPACE_RE = re.compile(r"[ \t]+")
_PAGE_BREAK = "\f"  # form feed, marks page boundaries in the cached text


def get_pdf_text(pdf_path, cache=True):
    """Return the PDF's plain text, using a cached .txt file if present.

    pdfminer.six was tried first and returns almost nothing for this PDF
    (only headings like "Article N" survive — the body text vanishes,
    likely an embedded-font/ToUnicode quirk in how EUR-Lex generates these
    print PDFs). pypdf extracts the full text cleanly, so that's used here.
    """
    pdf_path = Path(pdf_path)
    txt_path = pdf_path.with_suffix(".txt")
    if cache and txt_path.exists() and txt_path.stat().st_mtime >= pdf_path.stat().st_mtime:
        return txt_path.read_text(encoding="utf-8")

    reader = PdfReader(str(pdf_path))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        text = "\n".join(_WHITESPACE_RE.sub(" ", line).strip() for line in text.split("\n"))
        pages.append(text)
    text = _PAGE_BREAK.join(pages)
    if cache:
        txt_path.write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    import sys

    for path in sys.argv[1:]:
        get_pdf_text(path)
        print(f"cached: {Path(path).with_suffix('.txt')}")
