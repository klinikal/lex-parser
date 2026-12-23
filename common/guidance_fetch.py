"""Download a regulator guidance PDF and cache it: the part every guidance publisher shares.

Plain urllib. The response is verified to BE a PDF before it is cached: a 200 carrying an HTML error or consent
page must not be saved as the source (the same class as the EUR-Lex outage page), because it would parse to
nothing and look like a parser bug later. Next to the PDF a `<slug>.meta.json` records when and from where it was
fetched, so a later rebuild from the cached file reproduces the same `retrieved_at` instead of inventing a new one.

Each publisher's `fetch.py` is a thin module that supplies its cache directory and its own `_download` and
`hashlib` (tests patch those on the publisher's module, so they are passed in at call time). Both files are
written through `common.atomic`.
"""

import hashlib
import http.client
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from common.atomic import write_bytes_atomic, write_text_atomic

_TIMEOUT = 60
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class FetchNotFound(Exception):
    """The document is not at the registered URL (HTTP 404)."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that is not a PDF."""


def download(url: str) -> bytes:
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


def pdf_path(doc, directory: Path) -> Path:
    return directory / f"{doc.slug}.pdf"


def meta_path(doc, directory: Path) -> Path:
    return directory / f"{doc.slug}.meta.json"


def read_meta(doc, directory: Path, sha256=hashlib.sha256) -> dict:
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
    if not isinstance(meta, dict) or meta.get("sha256") != sha256(pdf.read_bytes()).hexdigest():
        return {}
    return meta


def store(doc, payload: bytes, directory: Path, sha256=hashlib.sha256, **extra) -> Path:
    """Write the PDF and its sidecar atomically; `extra` keys are appended to the sidecar."""
    target = pdf_path(doc, directory)
    write_bytes_atomic(target, payload)
    write_text_atomic(
        meta_path(doc, directory),
        json.dumps(
            {
                "source_url": doc.pdf_url,
                "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": sha256(payload).hexdigest(),
                **extra,
            },
            indent=2,
        )
        + "\n",
    )
    return target


def fetch(doc, force: bool, directory: Path, download=download, sha256=hashlib.sha256, forbidden: str | None = None) -> Path:
    """Return the cached PDF's path, downloading it first if absent. `forbidden`, if given, is the
    explanation appended to the error for an HTTP 403."""
    target = pdf_path(doc, directory)
    if target.exists() and not force:
        return target
    try:
        payload = download(doc.pdf_url)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{doc.pdf_url} returned 404") from error
        if error.code == 403 and forbidden:
            raise FetchFailed(f"{doc.pdf_url} returned 403 {forbidden}") from error
        raise FetchFailed(f"{doc.pdf_url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{doc.pdf_url} could not be reached: {error.reason}") from error
    except (OSError, http.client.HTTPException) as error:
        # a timeout or a body cut short (IncompleteRead) while reading
        raise FetchFailed(f"{doc.pdf_url} failed while reading: {type(error).__name__}: {error}") from error
    check_is_pdf(payload, doc.pdf_url)
    return store(doc, payload, directory, sha256)
