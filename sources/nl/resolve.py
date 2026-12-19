"""Resolve a reference to a Dutch regulation (BWBR id), a date and a pinpoint.

No network: string/regex logic only, fully unit-testable, like sources/uk/resolve.py.

Accepted shapes:
    BWBR0020368                         bare id, optionally "@2025-01-01"
    https://wetten.overheid.nl/BWBR0020368/2025-01-01/0/...   (also the repository host)
    jci1.3:c:BWBR0020368&artikel=3:17a&lid=2&g=2025-01-01   (juriconnect)
    Wft | Wft 3:17a | artikel 3:17a, tweede lid, onderdeel b Wft | Wet op het financieel toezicht

Names (abbreviations and titles) resolve only for the instruments in
sources/nl/scope.py; any other name needs the live SRU search in fetch.py.
`date` selects the toestand valid on that day (geldigheidsdatum). It is not
checked against today: BWB holds future-dated toestanden, and fetch refuses a
date for which the source has none.
"""

import re
from datetime import date as _date
from urllib.parse import parse_qs, urlsplit

from sources.nl import labels, scope

HOSTS = {"wetten.overheid.nl", "repository.officiele-overheidspublicaties.nl"}
_BWBR = re.compile(r"BWBR\d{7}", re.IGNORECASE)
_BARE = re.compile(r"^(BWBR\d{7})(?:@([^\s,]+))?(?:[\s,]+(?P<pin>\S.*))?$", re.IGNORECASE)
_JCI = re.compile(r"^jci1\.\d:c:(BWBR\d{7})((?:&[^&\s]+)*)$", re.IGNORECASE)
# An article number as BWB prints it: digits, then letters and digits, with ":" or "." joining parts
# ("3:17a", "2:3.0b", "3a:93", "5:25kbis", "3:288i1", "4:62o.a"). Derived from every number in the five documents,
# not from a count of letters; the cached document decides whether the number exists.
_ARTICLE = r"\d+[a-z0-9]*(?:[:.][a-z0-9]+)*\*?"  # a trailing * is BWB's own mark (BGfo 38n*)
_ORD = "|".join(labels.ORDINAL_WORDS)
_PINPOINT = re.compile(
    rf"^(?:art(?:ikel|\.)?\s*)?(?P<art>{_ARTICLE})"
    rf"(?:\s*,?\s*(?:(?P<lidw>{_ORD})\s+lid|lid\s+(?P<lidn>\d+[a-z]*)))?"
    r"(?:\s*,?\s*onderde(?:el|len)\s+(?P<od>[a-z0-9°]+))?"
    r"(?:\s*,?\s*onder\s+(?P<on>[a-z0-9°]+))?$",
    re.IGNORECASE,
)
# What else a citation can start with: the labels the parser emits for headings, bijlagen, footnotes and the
# unnumbered regions (`sources/nl/labels.py`, `bwb.py`). The text after it is looked up among the document's labels.
_OTHER_HEAD = re.compile(
    r"^(?:(?:titeldeel|hoofdstuk|afdeling|paragraaf|sub-paragraaf|deel|bijlage|noot|intitul[ée]|aanhef|slotformulering)\b|§(?=\s|\d|$))",
    re.IGNORECASE,
)


class UnresolvableReference(Exception):
    """Raised when a reference does not look like Dutch legislation."""


def valid_date(value):
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(value)
        _date.fromisoformat(value)
    except (TypeError, ValueError):
        raise UnresolvableReference(f"{value!r} is not a YYYY-MM-DD date") from None
    return value


def slug_for(bwbr, date=None):
    return f"{bwbr}@{date}" if date else bwbr


def pinpoint_label(text):
    """The label (as sources/nl/bwb.py builds it) for 'artikel 3:17a, tweede lid, onderdeel b'. A citation of any
    other shape that starts like a label ('artikel 4:8, zevende lid (herhaald nummer, 2e)', 'Hoofdstuk 3.2',
    'bijlage 2, Deel ...') is returned as typed, whitespace-normalised: the adapter resolves it against the labels of the
    cached document (`labels.fold`). Anything that starts like neither is not a Dutch citation."""
    clean = " ".join(text.strip().rstrip(".").split())
    match = _PINPOINT.match(clean)
    if match:
        label = labels.article_label(match.group("art"))
        lid = match.group("lidn") or (str(labels.ORDINAL_WORDS[match.group("lidw").lower()]) if match.group("lidw") else None)
        if lid:
            label = labels.lid_label(label, lid)
        if match.group("od"):
            label = labels.point_label(label, match.group("od"), 0, 0)
        if match.group("on"):
            label = labels.point_label(label, match.group("on"), 1, 0)
        return label
    head = re.match(rf"^(?:art(?:ikel|\.)?\s*)?{_ARTICLE}(?=$|[\s,])", clean, re.IGNORECASE)
    if head:
        return clean if clean.lower().startswith("art") else f"artikel {clean}"
    if _OTHER_HEAD.match(clean):
        return clean
    raise UnresolvableReference(f"cannot read {text!r} as a citation of a Dutch provision")


def resolve(reference, date=None):
    """Return (bwbr, slug, pinpoint_label_or_None)."""
    if not reference or not reference.strip():
        raise UnresolvableReference("empty reference")
    ref = reference.strip()
    bwbr = ref_date = pin = None

    bare = _BARE.match(ref)
    jci = _JCI.match(ref)
    if bare:
        bwbr, ref_date = bare.group(1), bare.group(2)
        if bare.group("pin"):  # "BWBR0020537 artikel 1" : an instrument with no abbreviation, cited by id
            pin = pinpoint_label(bare.group("pin"))
    elif jci:
        bwbr = jci.group(1)
        params = parse_qs(jci.group(2).lstrip("&"))
        unknown = set(params) - {"artikel", "lid", "onderdeel", "g"}
        if unknown:
            raise UnresolvableReference(f"{reference!r}: unsupported juriconnect parameter(s) {sorted(unknown)}")
        ref_date = (params.get("g") or [None])[0]
        if "artikel" in params:
            text = f"artikel {params['artikel'][0]}"
            if "lid" in params:
                text += f", lid {params['lid'][0]}"
            if "onderdeel" in params:
                text += f", onderdeel {params['onderdeel'][0]}"
            pin = pinpoint_label(text)
    elif "://" in ref or ref.lower().startswith(tuple(h + "/" for h in HOSTS)):
        parsed = urlsplit(ref if "://" in ref else f"https://{ref}")
        if parsed.hostname not in HOSTS:
            raise UnresolvableReference(f"{reference!r} is not a wetten.overheid.nl URL")
        found = _BWBR.search(parsed.path)
        if not found:
            raise UnresolvableReference(f"{reference!r} names no BWBR id")
        bwbr = found.group(0).upper()
        rest = parsed.path[found.end():]
        dated = re.match(r"/(\d{4}-\d{2}-\d{2})(?:_\d+|/\d+)?(?=/|$)", rest)
        if dated:
            ref_date = dated.group(1)
        art = re.search(r"/Artikel([^/]+)", rest)
        if art:
            pin = pinpoint_label(f"artikel {art.group(1)}")
    else:
        for name, candidate in scope.names():
            head = ref[: len(name)]
            tail = ref[len(name):]
            if head.casefold() == name.casefold() and (not tail or not tail[0].isalnum()):
                bwbr, remainder = candidate, tail.strip(" ,")
                break
            if ref.casefold().endswith(name.casefold()) and ref.casefold() != name.casefold():
                before = ref[: -len(name)]
                if before and not before[-1].isalnum():
                    bwbr, remainder = candidate, before.strip(" ,")
                    break
        if bwbr is None:
            raise UnresolvableReference(
                f"{reference!r} is not a known Dutch reference (BWBR id, wetten.overheid.nl URL, "
                "or an abbreviation/title listed in sources/nl/scope.py)"
            )
        if remainder:
            pin = pinpoint_label(remainder)

    if ref_date and date and ref_date != date:
        raise UnresolvableReference(f"{reference!r} names {ref_date} but date={date!r} was also given")
    date = date or ref_date
    if date:
        valid_date(date)
    return bwbr.upper(), slug_for(bwbr.upper(), date), pin
