"""Download Irish legislation from the Statute Book and cache it.

Plain urllib, no browser (checked 2026-12: both hosts answer with a normal 200).

    Act    revised  revisedacts.lawreform.ie/eli/Y/act/N/revised/en/xml   -> act-Y-N.revised.xml
           enacted  www.irishstatutebook.ie/eli/Y/act/N/enacted/en/xml    -> act-Y-N.enacted.xml
    S.I.   made     www.irishstatutebook.ie/eli/Y/si/N/made/en/{html,pdf} -> si-Y-N.made.{html,pdf}

An Act with no revised text (the Law Reform Commission revises a subset) falls back to the
enacted text; the parsed document records which one it is.
"""

import urllib.error
import http.client
import urllib.request
from pathlib import Path

from common.atomic import write_bytes_atomic, write_text_atomic
from common.fetching import BadPayload, check_html, check_pdf, check_xml, validate_cached
from common.paths import SOURCE_DIR
from sources.ie.resolve import Ref, resolve

IE_SOURCE_DIR = SOURCE_DIR / "ie"

_TIMEOUT = 90
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class FetchNotFound(Exception):
    """The document does not exist (HTTP 404)."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that is not the expected format."""


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return response.read()


_CHECKS = {"xml": check_xml, "html": check_html, "pdf": check_pdf}


def _get(url: str, fmt: str) -> bytes:
    try:
        payload = _download(url)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{url} returned 404: no such document") from error
        raise FetchFailed(f"{url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{url} could not be reached: {error.reason}") from error
    except (http.client.HTTPException, ConnectionError, TimeoutError) as error:
        # a connection dropped mid-body (IncompleteRead) or a read timeout: not a URLError
        raise FetchFailed(f"{url} could not be read: {error!r}") from error
    head = payload[:4000]
    # a 200 carrying an error page must not be cached as law: it would parse to an empty
    # document and look like a parser bug later
    ok = {
        "xml": b"<act" in head or b"<?xml" in head and b"<act" in payload[:20000],
        "html": b'id="act"' in payload,
        "pdf": payload.startswith(b"%PDF"),
    }[fmt]
    if not ok:
        raise FetchFailed(f"{url} returned {len(payload)} bytes that are not the expected {fmt}")
    try:
        _CHECKS[fmt](payload, url)  # whole and well formed, not a download cut short
    except BadPayload as error:
        raise FetchFailed(str(error)) from error
    return payload


def cache_path(ref: Ref, version: str, fmt: str) -> Path:
    return IE_SOURCE_DIR / f"{ref.kind}-{ref.year}-{ref.number}.{version}.{fmt}"


def _fetch_act_pdf_if_declared(ref: Ref, force: bool):
    """The enacted PDF of an Act whose XML has a declared defect that is filled from it
    (sources.ie.source_defects: pictures with text), which the gate checks the fill against."""
    from sources.ie import source_defects

    if not any(source_defects.defects_of(f"act-{ref.year}-{ref.number}", kind)
               for kind in ("image_text_from_pdf", "stray_gt_removed")):
        return
    pdf = cache_path(ref, "enacted", "pdf")
    if force or not pdf.exists():
        IE_SOURCE_DIR.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(pdf, _get(f"https://www.irishstatutebook.ie/eli/{ref.year}/act/{ref.number}/enacted/en/pdf", "pdf"))


def fetch(reference, force: bool = False) -> Path:
    """Fetch (or find cached) the source for a reference; returns the path to parse.

    For an S.I. that is the HTML, the PDF being fetched beside it (the gate needs both). A cached file
    that is empty, cut short or not the expected format raises FetchFailed rather than being parsed.
    """
    path = _fetch(reference, force)
    validate_cached(path, _CHECKS[path.suffix.lstrip(".")], FetchFailed)
    if path.suffix == ".html":
        validate_cached(path.with_suffix(".pdf"), check_pdf, FetchFailed)
    return path


def _fetch(reference, force: bool) -> Path:
    ref = reference if isinstance(reference, Ref) else resolve(reference)
    urls = ref.urls()
    IE_SOURCE_DIR.mkdir(parents=True, exist_ok=True)

    if ref.kind == "si":
        html, pdf = cache_path(ref, "made", "html"), cache_path(ref, "made", "pdf")
        if force or not html.exists():
            write_bytes_atomic(html, _get(urls["made"]["html"], "html"))
        if force or not pdf.exists():
            write_bytes_atomic(pdf, _get(urls["made"]["pdf"], "pdf"))
        return html

    if ref.version == "enacted":
        target = cache_path(ref, "enacted", "xml")
        if force or not target.exists():
            write_bytes_atomic(target, _get(urls["enacted"]["xml"], "xml"))
        _fetch_act_pdf_if_declared(ref, force)
        return target

    revised = cache_path(ref, "revised", "xml")
    enacted = cache_path(ref, "enacted", "xml")
    _fetch_act_pdf_if_declared(ref, force)
    if revised.exists() and not force:
        return revised
    # an explicit marker, because the enacted file also exists after a fetch of "@enacted"
    no_revision = revised.with_suffix(".norevision")
    if enacted.exists() and no_revision.exists() and not force:
        return enacted
    try:
        write_bytes_atomic(revised, _get(urls["revised"]["xml"], "xml"))
        no_revision.unlink(missing_ok=True)
        return revised
    except FetchNotFound:
        write_text_atomic(no_revision, "no revised text on the Statute Book\n")
    if force or not enacted.exists():
        write_bytes_atomic(enacted, _get(urls["enacted"]["xml"], "xml"))
    return enacted
