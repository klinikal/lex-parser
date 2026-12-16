"""Compare a tracked document's live upstream text against its last-known
hash, without ever re-parsing or writing to ``output/``.

**Manifest.** A freshness check needs something to compare against: a
per-document ``{source_url, fetched_at, source_sha256}`` baseline recorded
the last time the document was known-good. That baseline lives in a small
JSON file at ``MANIFEST_PATH`` (``common/freshness_manifest.json``).

The manifest ships unseeded. Populating it means fetching every tracked
document once to record an initial hash, which is a deliberate, reviewable
one-off rather than something this module should do on its own — so it is
left to a separate baseline-recording script. Until that runs, an absent or
empty manifest is handled cleanly (zero tracked documents, not an error —
see ``load_manifest``) and a check over it reports nothing. Read a clean
run as "nothing is tracked yet", not "nothing has drifted".

**Statuses.** Exactly three:
``current`` (live hash matches the recorded baseline), ``drifted`` (live
hash differs), ``unreachable`` (the live fetch itself failed). An
unreachable document is never reported as current — that distinction is
the entire point of this module.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sources.fca.fetch import FcaApiError
from sources.uk.resolve import resolve as resolve_uk

log = logging.getLogger(__name__)

MANIFEST_PATH = Path(__file__).resolve().parent / "freshness_manifest.json"

VALID_SOURCES = frozenset({"uk", "eu", "fca"})
_REQUIRED_FIELDS = frozenset({"source", "name", "source_url", "fetched_at", "source_sha256"})

_HTTP_TIMEOUT = 30
_UK_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class ManifestError(Exception):
    """The manifest file exists but its shape can't be trusted.

    Raised for an unknown *shape* (missing fields, not an object) — never
    for an unknown *value*, which is a warn-and-skip case handled inline in
    load_manifest instead.
    """


class LiveFetchFailed(Exception):
    """The live upstream fetch failed. Caught only here, deliberately
    narrow — anything else a fetcher raises is a bug, not a reachability
    result, and must propagate rather than being reported as "unreachable".
    """


@dataclass(frozen=True)
class ManifestEntry:
    doc_id: str
    source: str  # "uk" | "eu" | "fca"
    name: str
    source_url: str
    fetched_at: str  # ISO 8601, when source_sha256 was last confirmed
    source_sha256: str


@dataclass(frozen=True)
class FreshnessResult:
    doc_id: str
    source: str
    name: str
    status: str  # "current" | "drifted" | "unreachable"
    source_url: str
    fetched_at: str
    baseline_sha256: str
    checked_sha256: str | None
    detail: str


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, ManifestEntry]:
    """Load the freshness manifest. A missing file means zero tracked
    documents, not an error — this is the expected state until the
    backfill migration described in freshness.py's module docstring runs.
    """
    if not path.exists():
        return {}

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ManifestError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(raw, dict):
        raise ManifestError(f"{path} must contain a JSON object, got {type(raw).__name__}")

    entries: dict[str, ManifestEntry] = {}
    for doc_id, fields in raw.items():
        if not isinstance(fields, dict) or not _REQUIRED_FIELDS.issubset(fields):
            # Unknown/malformed *shape* -> explicit error, never silent.
            present = set(fields) if isinstance(fields, dict) else set()
            raise ManifestError(
                f"manifest entry {doc_id!r} is missing required field(s) "
                f"{sorted(_REQUIRED_FIELDS - present)}"
            )
        if fields["source"] not in VALID_SOURCES:
            # Unknown enum *value* -> log and skip, never fatal.
            log.warning(
                "freshness manifest: skipping %r — unknown source %r (expected one of %s)",
                doc_id, fields["source"], sorted(VALID_SOURCES),
            )
            continue
        entries[doc_id] = ManifestEntry(doc_id=doc_id, **{k: fields[k] for k in _REQUIRED_FIELDS})
    return entries


def _http_get(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": _UK_USER_AGENT})
    try:
        with urlopen(request, timeout=_HTTP_TIMEOUT) as response:  # noqa: S310 (fixed http(s) URL)
            return response.read()
    except (HTTPError, URLError) as error:
        raise LiveFetchFailed(f"{url}: {error}") from error


def fetch_uk_live(entry: ManifestEntry, get: Callable[[str], bytes] = _http_get) -> bytes:
    """Fetch live bytes for a UK entry.

    Tries the manifest's recorded source_url first — exactly what was
    hashed at baseline time. If that fails, falls back to re-resolving the
    canonical data.xml URL from the document id (legislation.gov.uk has
    restructured paths before) and retries once. Both failing raises
    LiveFetchFailed with both reasons; the caller reports "unreachable".
    """
    try:
        return get(entry.source_url)
    except LiveFetchFailed as primary_error:
        try:
            fallback_url, _slug = resolve_uk(entry.doc_id)
        except Exception as resolve_error:
            raise LiveFetchFailed(
                f"primary fetch failed ({primary_error}); "
                f"fallback URL could not be resolved ({resolve_error})"
            ) from resolve_error
        try:
            return get(fallback_url)
        except LiveFetchFailed as fallback_error:
            raise LiveFetchFailed(
                f"primary fetch failed ({primary_error}); "
                f"fallback fetch also failed ({fallback_error})"
            ) from fallback_error


def fetch_fca_live(entry: ManifestEntry) -> bytes:
    """Fetch live bytes for an FCA entry. entry.doc_id is the chapter_id
    (e.g. "cobs4"). Uses the existing crawl_chapter with cache=False so
    this stays read-only — no output/fca/ write.

    _meta.fetched_at is a wall-clock timestamp stamped fresh on every call;
    it is excluded from the hashed payload, otherwise every single run
    would report spurious drift regardless of whether the provisions
    themselves changed.
    """
    from sources.fca.crawl import crawl_chapter  # local import: avoids a hard

    # dependency on sources/fca at module import time for callers that only
    # ever check uk/eu.
    try:
        data = crawl_chapter(entry.doc_id, cache=False)
    except FcaApiError as error:
        raise LiveFetchFailed(f"{entry.doc_id}: {error}") from error
    payload = {"chapter_id": data["chapter_id"], "provision": data["provision"]}
    return json.dumps(payload, sort_keys=True).encode("utf-8")


def fetch_eu_live(entry: ManifestEntry) -> bytes:
    """Fetch live bytes for an EU entry via a real browser (the AWS WAF
    challenge needs one — see sources/eu/fetch.py). Deliberately does not
    write to source_documents/: this is a read-only hash check, not an
    ingest.
    """
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:  # pragma: no cover - environment issue, not a fetch outcome
        raise LiveFetchFailed(f"playwright not available: {error}") from error

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                response = page.goto(
                    entry.source_url, timeout=30_000, wait_until="networkidle"
                )
                if response is None:
                    raise LiveFetchFailed(f"{entry.source_url}: no response")
                if response.status != 200:
                    # A WAF challenge (HTTP 202, empty body), a 404 or a 5xx
                    # all render as a perfectly valid page. Hashing one would
                    # report "drifted" — the document changed — when what
                    # actually happened is we could not read it. Those are
                    # different facts and must not collapse into each other.
                    raise LiveFetchFailed(
                        f"{entry.source_url}: HTTP {response.status}"
                    )
                # response.body(), not page.content(): the latter is the
                # serialised post-JavaScript DOM, which the browser
                # normalises and scripts mutate, so it drifts against a
                # raw-byte baseline for reasons that have nothing to do
                # with the legal text changing.
                return response.body()
            finally:
                browser.close()
    except PlaywrightError as error:
        raise LiveFetchFailed(f"{entry.source_url}: {error}") from error


FETCHERS: dict[str, Callable[[ManifestEntry], bytes]] = {
    "uk": fetch_uk_live,
    "fca": fetch_fca_live,
    "eu": fetch_eu_live,
}


def check_one(entry: ManifestEntry) -> FreshnessResult:
    """Check one document. Only LiveFetchFailed is caught here — any other
    exception a fetcher raises is a bug and must propagate, not be
    misreported as "unreachable" (the wrong-exception-caught branch).
    """
    fetch = FETCHERS.get(entry.source)
    if fetch is None:
        raise ManifestError(f"no fetcher registered for source {entry.source!r}")

    try:
        live_bytes = fetch(entry)
    except LiveFetchFailed as error:
        return FreshnessResult(
            doc_id=entry.doc_id, source=entry.source, name=entry.name,
            status="unreachable", source_url=entry.source_url,
            fetched_at=entry.fetched_at, baseline_sha256=entry.source_sha256,
            checked_sha256=None, detail=str(error),
        )

    live_hash = sha256_hex(live_bytes)
    if live_hash == entry.source_sha256:
        status, detail = "current", "live hash matches recorded baseline"
    else:
        status, detail = "drifted", "live hash differs from recorded baseline"
    return FreshnessResult(
        doc_id=entry.doc_id, source=entry.source, name=entry.name,
        status=status, source_url=entry.source_url, fetched_at=entry.fetched_at,
        baseline_sha256=entry.source_sha256, checked_sha256=live_hash, detail=detail,
    )
