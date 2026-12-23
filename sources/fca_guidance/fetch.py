"""Download an FCA guidance PDF and cache it. www.fca.org.uk serves the PDF with a normal 200 (checked 2026-11-21).

The download, PDF check and sidecar are shared (common/guidance_fetch.py); this module supplies the cache
directory and the `_download` / `hashlib` the tests patch.
"""

import hashlib
from pathlib import Path

from common import guidance_fetch
from common.guidance_fetch import FetchFailed, FetchNotFound, check_is_pdf  # noqa: F401  (re-exported)
from common.paths import SOURCE_DIR
from sources.fca_guidance.documents import GuidanceDocument

FCA_SOURCE_DIR = SOURCE_DIR / "fca_guidance"


def _download(url: str) -> bytes:
    return guidance_fetch.download(url)


def pdf_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return guidance_fetch.pdf_path(doc, directory or FCA_SOURCE_DIR)


def meta_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return guidance_fetch.meta_path(doc, directory or FCA_SOURCE_DIR)


def read_meta(doc: GuidanceDocument, directory: Path | None = None) -> dict:
    """The fetch record, or {} if there is none worth trusting (see common.guidance_fetch.read_meta)."""
    return guidance_fetch.read_meta(doc, directory or FCA_SOURCE_DIR, hashlib.sha256)


def fetch(doc: GuidanceDocument, force: bool = False, directory: Path | None = None) -> Path:
    """Return the cached PDF's path, downloading it first if absent."""
    return guidance_fetch.fetch(doc, force, directory or FCA_SOURCE_DIR, _download, hashlib.sha256)
