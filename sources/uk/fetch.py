"""Download CLML XML from legislation.gov.uk and cache it.

Deliberately plain urllib with no third-party HTTP client and no browser.
legislation.gov.uk serves {document}/data.xml with a normal 200 and no WAF
challenge (verified 2026-09-07 across uksi and ukpga documents) — unlike
EUR-Lex, which needs a real browser to clear an AWS WAF challenge. If you
find yourself reaching for playwright or requests here, re-read this.
"""

import http.client
import re
import urllib.error
import urllib.request
from pathlib import Path

from common.atomic import write_bytes_atomic
from common.fetching import BadPayload, check_xml, validate_cached, with_retry
from common.paths import SOURCE_DIR
from sources.uk.resolve import resolve

UK_SOURCE_DIR = SOURCE_DIR / "uk"

_TIMEOUT = 60
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class FetchNotFound(Exception):
    """The document does not exist on legislation.gov.uk (HTTP 404)."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that isn't CLML."""


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        body = response.read()
        if response.status == 202 and _is_waf_challenge(response.headers, body):
            raise FetchFailed(
                f"{url} returned 202 with a bot-challenge page (x-amzn-waf-action: challenge), not the document: "
                "the publisher is serving this address behind a bot challenge. Save the document's data.xml from a "
                f"browser into {UK_SOURCE_DIR} under its cache name instead; the challenge is not worked around here"
            )
        return body


def _is_waf_challenge(headers, body: bytes) -> bool:
    """An AWS WAF challenge answers 202 with `x-amzn-waf-action: challenge` and an empty or script body."""
    action = (headers.get("x-amzn-waf-action") or "").lower()
    return action == "challenge" or b"awswaf" in body[:4000].lower()


def fetch(reference: str, force: bool = False, date: str | None = None) -> Path:
    """Resolve a reference, download its CLML XML if not cached, return the path.

    A dated version caches under its own name (<slug>@<date>.xml), so it can
    never overwrite or be served in place of the current text.
    """
    url, slug = resolve(reference, date)
    target = UK_SOURCE_DIR / f"{slug}.xml"

    if target.exists() and not force:
        validate_cached(target, check_xml, FetchFailed)
        return target

    try:
        payload = with_retry(lambda: _download(url))
    except FetchFailed:
        raise
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{url} returned 404 — no such document") from error
        raise FetchFailed(f"{url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{url} could not be reached: {error.reason}") from error
    except (http.client.HTTPException, ConnectionError, TimeoutError) as error:
        raise FetchFailed(f"{url} could not be read: {error!r}") from error

    # A 200 carrying an HTML error page must not be cached as legislation:
    # it would parse to an empty document and look like a parser bug later.
    if b"<Legislation" not in payload[:2000]:
        raise FetchFailed(
            f"{url} returned {len(payload)} bytes that are not CLML "
            "(no <Legislation> root element in the first 2KB)"
        )

    # A body cut short (a close-delimited response raises nothing) must not be cached either.
    try:
        check_xml(payload, url)
    except BadPayload as error:
        raise FetchFailed(str(error)) from error

    # Refuse a dated request the source does not identify as that date (a
    # redirect to the current text) before anything reaches the cache.
    if "@" in slug:
        requested = slug.split("@", 1)[1]
        found = re.search(rb"<dc:identifier>\s*([^<]*?)\s*</dc:identifier>", payload)
        identifier = found.group(1).decode("utf-8", "replace") if found else None
        if not identifier or not identifier.endswith("/" + requested):
            raise FetchFailed(
                f"asked for the {requested} version but the source identifies itself as {identifier!r}"
            )

    write_bytes_atomic(target, payload)
    return target
