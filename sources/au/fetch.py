"""Client for the Federal Register of Legislation's public OData API.

Deliberately plain urllib, no third-party HTTP client, same discipline as
sources/uk/fetch.py and sources/fca/fetch.py. The API needs no auth:
https://api.prod.legislation.gov.au/v1/ (OpenAPI spec at /swagger/v1/swagger.json).

What it serves (probed 2026-12-17):

* `titles`: one row per title (id, name, collection, status,
  hasCommencedUnincorporatedAmendments, statusHistory).
* `documents`: one row per version x volume x format x type. `type` is
  Primary, ES (explanatory statement) or SupportingMaterial; only Primary is
  the law. `isAuthorised` is true for the PDF of almost every compilation and
  false for its Word and Epub renderings: the Word file is the parse target
  but the PDF is the authorised copy of the same registerId.
* `documents/find(...)`: the file itself.

There is no provision-level structure and no XML/HTML format in the API.

Errors are typed so a caller can tell "no such title" from "the service is
down" from "the answer was not what the API promised"; nothing here ever
returns an HTML error page as if it were a document.
"""

import json
import time
import urllib.error
import urllib.parse
import http.client
import urllib.request
from pathlib import Path

from common.atomic import write_bytes_atomic
from common.fetching import BadPayload, check_docx, check_pdf, validate_cached
from common.paths import SOURCE_DIR

BASE_URL = "https://api.prod.legislation.gov.au/v1"
WEBSITE = "https://www.legislation.gov.au"
AU_SOURCE_DIR = SOURCE_DIR / "au"

_TIMEOUT = 60
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"
_RETRY_STATUSES = (500, 502, 503, 504)

DOCX_MAGIC = b"PK\x03\x04"
PDF_MAGIC = b"%PDF"


class AuApiError(Exception):
    """Base class for Federal Register API errors."""


class AuNotFound(AuApiError):
    """404, or an empty answer where one row was required."""


class AuInvalidRequest(AuApiError):
    """400: the API rejected the query (a bad $filter, for instance)."""


class AuRateLimited(AuApiError):
    """429, still limited after the retries."""

    def __init__(self, message, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


class AuServerError(AuApiError):
    """5xx, or a network failure, still failing after the retries."""


class AuBadPayload(AuApiError):
    """200, but not what was asked for (an HTML page where a .docx was expected)."""


def _sleep(seconds):  # a seam, so tests need not wait
    time.sleep(seconds)


def _request(url: str, retries: int = 3, backoff: float = 1.0) -> tuple[bytes, dict]:
    """GET `url`; return (body, response headers). Retries 429 and 5xx with backoff."""
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    last = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
                return response.read(), dict(response.headers)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise AuNotFound(f"{url} returned 404") from error
            if error.code == 400:
                detail = error.read()[:500].decode("utf-8", "replace")
                raise AuInvalidRequest(f"{url} returned 400: {detail}") from error
            if error.code == 429:
                retry_after = float(error.headers.get("Retry-After") or backoff * (2**attempt))
                last = AuRateLimited(f"{url} returned 429", retry_after)
                if attempt < retries:
                    _sleep(retry_after)
                continue
            if error.code in _RETRY_STATUSES:
                last = AuServerError(f"{url} returned HTTP {error.code}: {error.reason}")
                if attempt < retries:
                    _sleep(backoff * (2**attempt))
                continue
            raise AuApiError(f"{url} returned HTTP {error.code}: {error.reason}") from error
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as error:
            reason = getattr(error, "reason", error)
            last = AuServerError(f"{url} could not be reached: {reason}")
            if attempt < retries:
                _sleep(backoff * (2**attempt))
    raise last


def get_json(path_and_query: str, retries: int = 3) -> dict:
    body, _headers = _request(f"{BASE_URL}/{path_and_query}", retries=retries)
    try:
        data = json.loads(body)
    except ValueError as error:
        raise AuBadPayload(f"{path_and_query}: not JSON ({body[:80]!r})") from error
    if not isinstance(data, dict):
        raise AuBadPayload(f"{path_and_query}: expected a JSON object")
    return data


def odata_rows(entity: str, filter_: str, select: str | None = None, retries: int = 3) -> list[dict]:
    """Every row of `entity` matching `filter_`, following @odata.nextLink."""
    query = {"$filter": filter_}
    if select:
        query["$select"] = select
    url = f"{entity}?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}"
    rows: list[dict] = []
    seen = set()
    while url:
        data = get_json(url, retries=retries)
        rows.extend(data.get("value", []))
        nxt = data.get("@odata.nextLink")
        if not nxt or nxt in seen:
            break
        seen.add(nxt)
        # nextLink is absolute and sometimes http://: re-anchor on our base.
        url = nxt.split("/v1/", 1)[1] if "/v1/" in nxt else None
    return rows


def _quote(value: str) -> str:
    return value.replace("'", "''")


def find_titles_by_id(title_id: str) -> list[dict]:
    return odata_rows("titles", f"id eq '{_quote(title_id)}'")


def find_titles_by_name(name: str) -> list[dict]:
    """Exact (case-insensitive) name matches first, else substring matches."""
    rows = odata_rows("titles", f"tolower(name) eq '{_quote(name.lower())}'")
    if rows:
        return rows
    return odata_rows("titles", f"contains(tolower(name),'{_quote(name.lower())}')")


def primary_documents(title_id: str, formats=("Word", "Pdf")) -> list[dict]:
    """Every Primary Word/Pdf row of a title, all versions and volumes."""
    wanted = " or ".join(f"format eq '{f}'" for f in formats)
    return odata_rows("documents", f"titleId eq '{_quote(title_id)}' and type eq 'Primary' and ({wanted})")


def documents_by_register_id(register_id: str) -> list[dict]:
    return odata_rows("documents", f"registerId eq '{_quote(register_id)}' and type eq 'Primary'")


def _find_url(row: dict, fmt: str) -> str:
    return (
        f"documents/find(registerId='{row['registerId']}',type='Primary',format='{fmt}',"
        f"uniqueTypeNumber={row.get('uniqueTypeNumber', 0)},volumeNumber={row.get('volumeNumber', 0)},"
        f"rectificationVersionNumber={row.get('rectificationVersionNumber', 0)})"
    )


def download(row: dict, fmt: str) -> bytes:
    """The file for one document row, refusing anything that is not that format."""
    body, _headers = _request(f"{BASE_URL}/{_find_url(row, fmt)}")
    magic = DOCX_MAGIC if fmt == "Word" else PDF_MAGIC
    if not body.startswith(magic):
        raise AuBadPayload(
            f"{row['registerId']} {fmt}: {len(body)} bytes that are not a {fmt} file ({body[:40]!r})"
        )
    try:
        (check_docx if fmt == "Word" else check_pdf)(body, f"{row['registerId']} {fmt}")  # whole, not cut short
    except BadPayload as error:
        raise AuBadPayload(str(error)) from error
    return body


def cache_stem(row: dict) -> str:
    """Cache key of a document row: register id + rectification (+ volume if any).

    A rectification re-issues the same compilation under the same registerId,
    so the rectification version is part of the key; otherwise a corrected
    text would be served as the old one.
    """
    stem = f"{row['registerId']}.r{row.get('rectificationVersionNumber', 0)}"
    if row.get("volumeNumber"):
        stem += f".v{row['volumeNumber']}"
    return stem


def fetch_files(row: dict, force: bool = False, want_pdf: bool = True) -> tuple[Path, Path | None]:
    """Download and cache the Word (and, if asked, the authorised PDF) for a row."""
    AU_SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    stem = cache_stem(row)
    docx = AU_SOURCE_DIR / f"{stem}.docx"
    if force or not docx.exists():
        write_bytes_atomic(docx, download(row, "Word"))
    else:
        validate_cached(docx, check_docx, AuBadPayload)
    pdf = None
    if want_pdf:
        pdf = AU_SOURCE_DIR / f"{stem}.pdf"
        if force or not pdf.exists():
            try:
                write_bytes_atomic(pdf, download({**row}, "Pdf"))
            except AuApiError:
                pdf = None  # the PDF is a cross-check, not the parse target
    return docx, pdf
