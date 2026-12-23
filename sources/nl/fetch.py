"""Find and download a BWB toestand (consolidated text valid on one day).

stdlib urllib only; the Dutch government hosts serve plain 200s (no WAF, no
browser). Verified against the live service on 2026-12-17:

* SRU search at zoekservice.overheid.nl (x-connection=BWB). A record is one
  toestand. `overheidbwb.geldigheidsdatum=D` and `overheidbwb.zichtdatum=Z` are
  both mandatory to get exactly one toestand per regulation.
    geldigheidsdatum  the day the law is asked to be valid on
    zichtdatum        the day of knowledge: a toestand is "as BWB knew it on Z".
  We always ask with zichtdatum = today, so a retroactive amendment is reflected
  even for a past geldigheidsdatum.
* The record carries the toestand XML URL (`locatie_toestand`) and both periods.

What was served is recorded in `<slug>.meta.json` next to the XML and copied into
the output's `document.toestand`, so an output never silently stands for a
different version than the one asked for.
"""

import json
import urllib.error
import urllib.parse
import http.client
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date as _date
from pathlib import Path

from common.atomic import write_bytes_atomic, write_json_atomic
from common.fetching import BadPayload, check_xml, validate_cached
from common.paths import SOURCE_DIR
from sources.nl import resolve as nl_resolve

NL_SOURCE_DIR = SOURCE_DIR / "nl"
SRU = "https://zoekservice.overheid.nl/sru/Search"
_ALLOWED = {"repository.officiele-overheidspublicaties.nl", "zoekservice.overheid.nl"}
_TIMEOUT = 120
# An undated request means "the law as it is now". Its cached toestand is re-fetched once it is more than
# this many days old (a retroactive amendment, or a date that has since passed, changes what "now" says).
STALE_DAYS = 7
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


class FetchNotFound(Exception):
    """BWB has no such regulation, or no toestand valid on the asked date."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that is not a toestand."""


class FetchUnreachable(FetchFailed):
    """The failure was the network or the server (not what was served): a cached copy may stand in."""


def _download(url):
    if urllib.parse.urlsplit(url).hostname not in _ALLOWED:
        raise FetchFailed(f"refusing to fetch {url!r}: not a BWB host")
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{url} returned 404") from error
        raise FetchUnreachable(f"{url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchUnreachable(f"{url} could not be reached: {error.reason}") from error
    except (http.client.HTTPException, ConnectionError, TimeoutError) as error:
        # a connection dropped mid-body (IncompleteRead) or a read timeout: not a URLError
        raise FetchUnreachable(f"{url} could not be read: {error!r}") from error


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _records(payload):
    """SRU response -> list of flat dicts, one per toestand record."""
    root = ET.fromstring(payload)
    for el in root.iter():
        if _local(el.tag) == "diagnostic":
            message = next((c.text for c in el if _local(c.tag) == "message"), "")
            raise FetchFailed(f"SRU diagnostic: {message}")
    out = []
    for gzd in (e for e in root.iter() if _local(e.tag) == "gzd"):
        flat = {}
        for el in gzd.iter():
            if el.text and el.text.strip() and not len(el):
                flat.setdefault(_local(el.tag), el.text.strip())
        out.append(flat)
    return out


def search(query, maximum=100):
    url = SRU + "?" + urllib.parse.urlencode(
        {"version": "1.2", "operation": "searchRetrieve", "x-connection": "BWB",
         "query": query, "maximumRecords": str(maximum)}
    )
    return _records(_download(url))


def find_toestand(bwbr, geldigheidsdatum, zichtdatum):
    """The one toestand of `bwbr` valid on geldigheidsdatum as known on zichtdatum."""
    records = search(
        f"dcterms.identifier=={bwbr} AND overheidbwb.geldigheidsdatum={geldigheidsdatum} "
        f"AND overheidbwb.zichtdatum={zichtdatum}"
    )
    if not records:
        raise FetchNotFound(
            f"BWB has no toestand of {bwbr} valid on {geldigheidsdatum} (as known on {zichtdatum})"
        )
    if len(records) > 1:
        raise FetchFailed(f"{len(records)} toestanden of {bwbr} match {geldigheidsdatum}/{zichtdatum}")
    return records[0]


def lookup_name(name):
    """BWBR id for an abbreviation or exact title not in sources/nl/scope.py (live SRU)."""
    today = _date.today().isoformat()
    base = f"overheidbwb.geldigheidsdatum={today} AND overheidbwb.zichtdatum={today}"
    quoted = name.replace('"', "")
    for query in (f'overheidbwb.afkorting=="{quoted}" AND {base}', f'overheidbwb.titel="{quoted}" AND {base}'):
        hits = [r for r in search(query, 50) if r.get("title", "").casefold() == name.casefold() or "afkorting" in query]
        ids = sorted({r["identifier"] for r in hits})
        if len(ids) == 1:
            return ids[0]
        if len(ids) > 1:
            raise FetchFailed(f"{name!r} is ambiguous in BWB: {', '.join(ids)} — give the BWBR id")
    raise FetchNotFound(f"BWB has no regulation named {name!r}")


def meta_path(slug):
    return NL_SOURCE_DIR / f"{slug}.meta.json"


def cache_age_days(slug, today=None):
    """Days since the cached toestand of `slug` was fetched (its zichtdatum); None if there is no readable record."""
    try:
        meta = json.loads(meta_path(slug).read_text(encoding="utf-8"))
        return ((today or _date.today()) - _date.fromisoformat(meta["zichtdatum"])).days
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_stale(slug, today=None):
    """True for an undated cache older than STALE_DAYS (or with no readable fetch date). A dated slug
    (`<bwbr>@<date>`) names a fixed day and never goes stale."""
    if "@" in slug:
        return False
    age = cache_age_days(slug, today)
    return age is None or age > STALE_DAYS


def fetch(reference, force=False, date=None):
    """Resolve, find the toestand, download it if not cached or stale, return the XML path."""
    try:
        bwbr, slug, _pin = nl_resolve.resolve(reference, date)
    except nl_resolve.UnresolvableReference:
        bwbr = lookup_name(reference.strip())
        _b, slug, _pin = nl_resolve.resolve(bwbr, date)
    target = NL_SOURCE_DIR / f"{slug}.xml"
    if target.exists() and meta_path(slug).exists() and not force and not is_stale(slug):
        validate_cached(target, check_xml, FetchFailed)
        return target
    _b, _s, _p = nl_resolve.resolve(bwbr, date)
    ref_date = slug.split("@", 1)[1] if "@" in slug else None
    today = _date.today().isoformat()
    geld = ref_date or today
    try:
        record = find_toestand(bwbr, geld, today)
        payload = _download(record["locatie_toestand"])
    except FetchUnreachable:
        if target.exists() and meta_path(slug).exists() and not force:
            # BWB cannot be reached and the cache is only stale: use it (ingest says how old it is)
            validate_cached(target, check_xml, FetchFailed)
            return target
        raise
    head = payload[:3000]
    if b"<toestand" not in head or f'bwb-id="{bwbr}"'.encode() not in head:
        raise FetchFailed(f"{record['locatie_toestand']} is not a toestand of {bwbr}")
    try:
        check_xml(payload, record["locatie_toestand"])
    except BadPayload as error:
        raise FetchFailed(str(error)) from error
    write_bytes_atomic(target, payload)
    meta = {
        "bwbr": bwbr,
        "requested_geldigheidsdatum": geld,
        "dated_request": ref_date is not None,
        "zichtdatum": today,
        "toestand_id": record.get("toestand", ""),
        "toestand_url": record["locatie_toestand"],
        "geldigheid_start": record.get("geldigheidsperiode_startdatum", ""),
        "geldigheid_eind": record.get("geldigheidsperiode_einddatum", ""),
        "zicht_start": record.get("zichtperiode_startdatum", ""),
        "zicht_eind": record.get("zichtperiode_einddatum", ""),
        "title": record.get("title", ""),
        "type": record.get("type", ""),
    }
    write_json_atomic(meta_path(slug), meta)
    return target
