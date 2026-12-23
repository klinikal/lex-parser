"""Shared fetch helpers: check a download before it is cached, retry a transient failure.

A cache that trusts whatever arrived turns one bad download (a cut connection, a WAF page, an error page
served with 200) into a permanent fault, so each source validates the bytes first. Each check raises
`BadPayload` (a ValueError); the source turns that into its own FetchFailed.
"""

import http.client
import io
import time
import urllib.error
import xml.etree.ElementTree as ET
import zipfile

TRANSIENT_HTTP = frozenset({429, 500, 502, 503, 504})
_ZIP_MAGIC = b"PK\x03\x04"


class BadPayload(ValueError):
    """The downloaded bytes are not the document that was asked for."""


def is_transient(error: BaseException) -> bool:
    """A failure worth retrying: a timeout, a reset or cut connection, a connect error, 429 or 5xx.
    A 404 or any other 4xx is an answer, never retried."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code in TRANSIENT_HTTP
    return isinstance(error, (urllib.error.URLError, http.client.HTTPException, OSError))


def _sleep(seconds):
    """The pause between retries; the test suite replaces this one name (see the root conftest)."""
    time.sleep(seconds)


def with_retry(call, attempts: int = 3, base_delay: float = 1.0, sleep=None, retry_on=is_transient):
    """Call `call()`; on a failure `retry_on` calls transient wait base, 4*base... seconds and try again, up
    to `attempts` calls in all. Anything else, and the last transient error, propagates. `sleep` is
    injectable for tests (default: `_sleep`, looked up at call time)."""
    for attempt in range(attempts):
        try:
            return call()
        except Exception as error:
            if attempt == attempts - 1 or not retry_on(error):
                raise
            (sleep or _sleep)(base_delay * 4**attempt)


def check_nonempty(payload: bytes, what: str = "response") -> None:
    if not payload or not payload.strip():
        raise BadPayload(f"{what} is empty")


def check_xml(payload: bytes, what: str = "response") -> None:
    """Non-empty and well-formed XML (a truncated or HTML-error body fails)."""
    check_nonempty(payload, what)
    try:
        ET.fromstring(payload)
    except ET.ParseError as error:
        raise BadPayload(f"{what} is not well-formed XML ({len(payload)} bytes): {error}") from error


def check_html(payload: bytes, what: str = "response", must_contain: bytes = b"</html>") -> None:
    """Non-empty and ends like a complete page (a cut-off download has no closing tag)."""
    check_nonempty(payload, what)
    if must_contain.lower() not in payload[-4096:].lower():
        raise BadPayload(f"{what} looks truncated: no {must_contain.decode()} at the end ({len(payload)} bytes)")


def check_pdf(payload: bytes, what: str = "response") -> None:
    check_nonempty(payload, what)
    if not payload.startswith(b"%PDF"):
        raise BadPayload(f"{what} is not a PDF ({len(payload)} bytes)")
    if b"%%EOF" not in payload[-2048:]:
        raise BadPayload(f"{what} looks truncated: no %%EOF at the end ({len(payload)} bytes)")


def check_docx(payload: bytes, what: str = "response") -> None:
    """A complete zip (central directory present) holding word/document.xml."""
    check_nonempty(payload, what)
    if not payload.startswith(_ZIP_MAGIC):
        raise BadPayload(f"{what} is not a Word file ({len(payload)} bytes)")
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise BadPayload(f"{what} has no word/document.xml")
    except zipfile.BadZipFile as error:
        raise BadPayload(f"{what} is a truncated or corrupt zip: {error}") from error


def validate_cached(path, check, fail):
    """Run `check` on a cached file before it is trusted. A file that fails (cut short by a crash, or a page
    cached by mistake) raises `fail(message)` telling the caller to re-fetch, instead of being parsed."""
    from pathlib import Path

    path = Path(path)
    try:
        check(path.read_bytes(), f"cached {path.name}")
    except BadPayload as error:
        raise fail(f"{error}; delete it or re-fetch with force to download it again") from error
