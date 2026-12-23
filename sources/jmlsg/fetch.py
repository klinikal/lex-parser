"""Cache a JMLSG guidance PDF.

www.jmlsg.org.uk's Akamai edge answers scripted requests with 403 "Access
Denied" (checked 2026-11-21, plain urllib and curl), and this module does not
try to get past that. The PDF is downloaded by a person in a browser and
placed at the cache path (`place()` verifies it and writes the sidecar);
`fetch()` returns the cached file and only attempts the download when none is
there, failing loudly with that instruction on a 403. The response is verified to BE a PDF before it is
cached — a 200 carrying an HTML error or consent page must not be saved as
the source (the same class as the EUR-Lex outage page): it would
parse to nothing and look like a parser bug later.

Next to the PDF a `<slug>.meta.json` records when and from where it was
fetched, so a later rebuild from the cached file reproduces the same
`retrieved_at` instead of inventing a new one.
"""

import hashlib
from pathlib import Path

from common import guidance_fetch
from common.guidance_fetch import FetchFailed, FetchNotFound, check_is_pdf  # noqa: F401  (re-exported)
from common.paths import SOURCE_DIR
from sources.jmlsg.documents import GuidanceDocument

JMLSG_SOURCE_DIR = SOURCE_DIR / "jmlsg"

_FORBIDDEN = (
    "(the publisher's edge blocks scripted downloads): download it in a "
    "browser and place it with sources.jmlsg.fetch.place(doc, <file>)"
)


def _download(url: str) -> bytes:
    return guidance_fetch.download(url)


def pdf_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return guidance_fetch.pdf_path(doc, directory or JMLSG_SOURCE_DIR)


def meta_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return guidance_fetch.meta_path(doc, directory or JMLSG_SOURCE_DIR)


def read_meta(doc: GuidanceDocument, directory: Path | None = None) -> dict:
    """The fetch record, or {} if there is none worth trusting (see common.guidance_fetch.read_meta)."""
    return guidance_fetch.read_meta(doc, directory or JMLSG_SOURCE_DIR, hashlib.sha256)


def fetch(doc: GuidanceDocument, force: bool = False, directory: Path | None = None) -> Path:
    """Return the cached PDF's path, downloading it first if absent."""
    return guidance_fetch.fetch(doc, force, directory or JMLSG_SOURCE_DIR, _download, hashlib.sha256, _FORBIDDEN)


def place(doc: GuidanceDocument, source: Path, directory: Path | None = None) -> Path:
    """Cache a PDF a person downloaded by hand. Verified to be a PDF, then copied
    next to a sidecar that says so (`manual_download`); retrieved_at is when it was placed."""
    payload = Path(source).read_bytes()
    check_is_pdf(payload, str(source))
    return guidance_fetch.store(doc, payload, directory or JMLSG_SOURCE_DIR, hashlib.sha256, manual_download=True)
