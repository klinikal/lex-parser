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
import http.client
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from common.paths import SOURCE_DIR
from sources.jmlsg.documents import GuidanceDocument

JMLSG_SOURCE_DIR = SOURCE_DIR / "jmlsg"

_TIMEOUT = 60
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class FetchNotFound(Exception):
    """The document is not at the registered URL (HTTP 404)."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that is not a PDF."""


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return response.read()


def check_is_pdf(payload: bytes, url: str = "") -> None:
    if not payload.startswith(b"%PDF"):
        raise FetchFailed(
            f"{url} returned {len(payload)} bytes that are not a PDF "
            f"(starts {payload[:20]!r}); refusing to cache it as the source"
        )
    if b"%%EOF" not in payload[-2048:]:
        raise FetchFailed(f"{url} returned a truncated PDF ({len(payload)} bytes, no %%EOF trailer)")


def pdf_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return (directory or JMLSG_SOURCE_DIR) / f"{doc.slug}.pdf"


def meta_path(doc: GuidanceDocument, directory: Path | None = None) -> Path:
    return (directory or JMLSG_SOURCE_DIR) / f"{doc.slug}.meta.json"


def read_meta(doc: GuidanceDocument, directory: Path | None = None) -> dict:
    """The fetch record, or {} if there is none worth trusting: a missing,
    unreadable or malformed sidecar, or one whose recorded sha256 is not the
    PDF's (the PDF was replaced; the old retrieved_at is not its)."""
    path, pdf = meta_path(doc, directory), pdf_path(doc, directory)
    if not path.exists() or not pdf.exists():
        return {}
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(meta, dict) or meta.get("sha256") != hashlib.sha256(pdf.read_bytes()).hexdigest():
        return {}
    return meta


def fetch(doc: GuidanceDocument, force: bool = False, directory: Path | None = None) -> Path:
    """Return the cached PDF's path, downloading it first if absent."""
    target = pdf_path(doc, directory)
    if target.exists() and not force:
        return target
    try:
        payload = _download(doc.pdf_url)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{doc.pdf_url} returned 404") from error
        if error.code == 403:
            raise FetchFailed(
                f"{doc.pdf_url} returned 403 (the publisher's edge blocks scripted downloads): download it in a "
                f"browser and place it with sources.jmlsg.fetch.place(doc, <file>)"
            ) from error
        raise FetchFailed(f"{doc.pdf_url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{doc.pdf_url} could not be reached: {error.reason}") from error
    except (OSError, http.client.HTTPException) as error:
        # a timeout or a body cut short (IncompleteRead) while reading
        raise FetchFailed(f"{doc.pdf_url} failed while reading: {type(error).__name__}: {error}") from error
    check_is_pdf(payload, doc.pdf_url)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    meta_path(doc, directory).write_text(
        json.dumps(
            {
                "source_url": doc.pdf_url,
                "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": hashlib.sha256(payload).hexdigest(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def place(doc: GuidanceDocument, source: Path, directory: Path | None = None) -> Path:
    """Cache a PDF a person downloaded by hand. Verified to be a PDF, then copied
    next to a sidecar that says so (`manual_download`); retrieved_at is when it was placed."""
    payload = Path(source).read_bytes()
    check_is_pdf(payload, str(source))
    target = pdf_path(doc, directory)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    meta_path(doc, directory).write_text(
        json.dumps(
            {
                "source_url": doc.pdf_url,
                "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "manual_download": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target
