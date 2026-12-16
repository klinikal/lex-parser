"""Download an ESMA guideline PDF and cache it under source_documents/esma/.

The download, PDF check and sidecar are exactly the EBA ones (sources/eba/fetch.py
takes the target directory as a parameter); only the directory differs.
www.esma.europa.eu serves the PDF with a plain 200 (checked 2026-11-21).
"""

from pathlib import Path

from common.paths import SOURCE_DIR
from sources.eba import fetch as _eba_fetch
from sources.eba.fetch import FetchFailed, FetchNotFound, check_is_pdf  # noqa: F401  (re-exported)

ESMA_SOURCE_DIR = SOURCE_DIR / "esma"


def pdf_path(doc, directory: Path | None = None) -> Path:
    return _eba_fetch.pdf_path(doc, directory or ESMA_SOURCE_DIR)


def read_meta(doc, directory: Path | None = None) -> dict:
    return _eba_fetch.read_meta(doc, directory or ESMA_SOURCE_DIR)


def fetch(doc, force: bool = False, directory: Path | None = None) -> Path:
    return _eba_fetch.fetch(doc, force=force, directory=directory or ESMA_SOURCE_DIR)
