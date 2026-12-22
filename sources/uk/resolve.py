"""Resolve a legislation.gov.uk URL or bare id to its data.xml endpoint.

No network calls — pure string/regex logic, fully unit-testable, mirroring
sources/eu/resolve.py.

UK legislation ids are {type}/{year}/{number}, e.g. uksi/2017/752 (a
statutory instrument) or ukpga/2000/8 (a public general act). Everything
after that in a URL is a fragment path (/regulation/2, /schedule/1,
/contents) and is discarded: we always fetch the whole instrument. Fetching
a fragment would silently produce incomplete JSON, which is worse than
refusing.

A point-in-time date (YYYY-MM-DD) is kept, from a URL segment or the `date`
argument, and selects the version in force on that day. No date means the
current text. A date in the future is refused: legislation.gov.uk answers it
with 200 and today's text, which would be recorded as a version that does not
exist yet.

`/enacted` and `/made` select an original version that is not modelled here,
so they are refused rather than discarded like other fragment paths (which
would hand back today's text). Dates are strictly YYYY-MM-DD: any other
date-like URL segment is refused for the same reason.
"""

import re
from datetime import date as _date
from urllib.parse import urlsplit

BASE = "https://www.legislation.gov.uk"
_ALLOWED_HOSTS = {"legislation.gov.uk", "www.legislation.gov.uk"}

# Document classes published on legislation.gov.uk. Not exhaustive by design
# — only classes we are willing to claim support for. v0.2 is validated
# against uksi and ukpga only (see the spec); the rest are accepted because
# they share the CLML body structure, but are unclaimed and untested.
_TYPES = (
    "ukpga|ukla|uksi|ukcm|ukmo|uksro|"      # UK-wide
    "eur|eudr|eudn|"                        # retained EU law (UK GDPR is eur/2016/679)
    "asp|ssi|asc|anaw|mwa|wsi|"             # Scotland, Wales
    "nia|aosp|aep|apgb|aip|nisi|nisr|nir|mnia"  # NI, historic
)

_REF_RE = re.compile(
    r"(?:^|/)(?P<type>" + _TYPES + r")/(?P<year>\d{4})/(?P<number>\d+)(?=/|$)",
    re.IGNORECASE,
)

# The bare "type/year/number" id form — nothing before or after. Anything
# that does NOT fully match this is, by definition, URL-shaped (it has a
# scheme, a "//" or "www." host prefix, a bare host with no scheme, extra
# path segments, etc.) and MUST clear the host check below. These two
# categories are exhaustive by construction — there is no third shape that
# skips both the bare-id fullmatch and the URL host check.
_BARE_ID_RE = re.compile(
    r"^(?P<type>" + _TYPES + r")/(?P<year>\d{4})/(?P<number>\d+)(?:@(?P<date>\S*))?$",
    re.IGNORECASE,
)


# How an instrument is cited in writing: "SI 2026/1219", "S.I. 2026/1219", "SI 2026 No. 1219". The series names the
# type: SI is the UK-wide uksi; SSI, WSI and SR (Northern Ireland Statutory Rules) are their own types, never uksi.
_WRITTEN_TYPES = {"si": "uksi", "ssi": "ssi", "wsi": "wsi", "sr": "nisr"}
_WRITTEN_RE = re.compile(
    r"^(?P<series>s\.?\s?s\.?\s?i|w\.?\s?s\.?\s?i|s\.?\s?r|s\.?\s?i)\.?\s*"
    r"(?P<year>(?:19|20)\d{2})\s*(?:/|no\.?\s*)\s*(?P<number>\d+)$",
    re.IGNORECASE,
)


class UnresolvableReference(Exception):
    """Raised when a reference/URL doesn't look like UK legislation."""


def _valid_date(value: str) -> str:
    try:
        # fromisoformat alone also accepts 20200101 and 2020-W01-1.
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(value)
        parsed = _date.fromisoformat(value)
    except (TypeError, ValueError):
        raise UnresolvableReference(f"{value!r} is not a YYYY-MM-DD date") from None
    if parsed > _date.today():
        raise UnresolvableReference(
            f"{value} is in the future — there is no such version yet "
            "(legislation.gov.uk would answer with the current text)"
        )
    return value


# Each numbered fragment needs at least one argument, even in a chain
# such as /schedule/1/paragraph/2. Preserve empty segments so // fails.
_NUMBERED_FRAGMENT = (
    r"/(?:regulation|section|article|rule|schedule|part|chapter|paragraph)"
    r"(?:/(?:\d{1,4}[a-z]{0,2}|[a-z]))+"
)
_PATH_RE = re.compile(
    rf"(?:/contents|/introduction|(?:{_NUMBERED_FRAGMENT})+)?"
    r"(?:/(?P<date>\d{4}-\d{2}-\d{2}))?(?:/data\.xml)?/?",
    re.IGNORECASE,
)


def _path_date(reference: str, path: str) -> str | None:
    """Validate what follows the type/year/number id; return its date, if any.

    Fails closed: only `[fragment] [YYYY-MM-DD] [data.xml]` is accepted, where
    a fragment is a known word with arguments (regulation/5/1, schedule/1).
    Anything else — a version word (enacted, made, prospective), a malformed
    or second date — would otherwise be discarded and the current text
    recorded as if it were what the caller asked for.
    """
    match = _PATH_RE.fullmatch(path)
    if match:
        levels = [part for part in path.lower().split("/") if part.isalpha() and len(part) > 1]
        if len(set(levels)) != len(levels):
            raise UnresolvableReference(f"{reference!r}: repeated fragment level")
        return match.group("date")
    for segment in path.split("/"):
        if segment.lower() in ("enacted", "made"):
            raise UnresolvableReference(
                f"{reference!r} asks for the original ({segment}) version, which is "
                "not supported — it would otherwise be recorded as the current text"
            )
    raise UnresolvableReference(
        f"{reference!r}: unrecognised path {path!r} — expected a "
        "fragment (regulation/5, schedule/1) and/or one YYYY-MM-DD date"
    )


def resolve(reference: str, date: str | None = None) -> tuple[str, str]:
    """Return (data_url, slug) for a UK legislation reference.

    Accepts a full URL (with or without scheme, www, trailing slash, or a
    fragment path), or a bare "type/year/number" id. `date` (YYYY-MM-DD), or
    a date segment in the URL, selects the version in force on that day; the
    slug then carries it as "<type>-<year>-<number>@<date>".
    """
    if not reference or not reference.strip():
        raise UnresolvableReference("empty reference")

    ref = reference.strip()
    written = _WRITTEN_RE.match(ref)
    if written:
        series = re.sub(r"[.\s]", "", written.group("series")).lower()
        ref = f"{_WRITTEN_TYPES[series]}/{written.group('year')}/{int(written.group('number'))}"
    bare_match = _BARE_ID_RE.match(ref)
    if bare_match:
        match = bare_match
        ref_date = match.group("date")
    else:
        # Not a bare id, so this is URL-shaped input by construction (see
        # _BARE_ID_RE above) and must actually be on legislation.gov.uk —
        # otherwise the type/year/number pattern could match anywhere
        # inside an unrelated URL (a product page, a protocol-relative
        # link, a bare host with no scheme) and silently fetch the wrong
        # document.
        if ref.startswith("//"):
            candidate = f"https:{ref}"
        elif re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", ref):
            candidate = ref
        else:
            candidate = f"https://{ref}"

        try:
            parsed = urlsplit(candidate)
            host = parsed.hostname
            _ = parsed.port  # Invalid ports raise only when accessed.
        except ValueError:
            raise UnresolvableReference(f"{reference!r} is a malformed URL") from None
        if host == "eur-lex.europa.eu":
            raise UnresolvableReference(
                f"{reference!r} is a EUR-Lex reference — use sources.eu.resolve instead"
            )
        if parsed.scheme.lower() not in ("http", "https") or host not in _ALLOWED_HOSTS:
            raise UnresolvableReference(
                f"{reference!r} is not a legislation.gov.uk URL"
            )

        # Other parameters could request a different version of the text.
        if parsed.query not in ("", "view=plain"):
            raise UnresolvableReference(f"{reference!r} has an unsupported query string")

        match = _REF_RE.search(parsed.path)
        if not match:
            raise UnresolvableReference(
                f"{reference!r} is not a recognised UK legislation reference "
                "(expected e.g. 'uksi/2017/752' or a legislation.gov.uk URL)"
            )

        ref_date = _path_date(reference, parsed.path[match.end():])

    doc_type = match.group("type").lower()
    year = match.group("year")
    number = match.group("number")

    slug = f"{doc_type}-{year}-{number}"
    if ref_date and date and ref_date != date:
        raise UnresolvableReference(
            f"{reference!r} names {ref_date} but date={date!r} was also given"
        )
    date = date or ref_date
    if date is None:
        return f"{BASE}/{doc_type}/{year}/{number}/data.xml", slug
    date = _valid_date(date)
    return f"{BASE}/{doc_type}/{year}/{number}/{date}/data.xml", f"{slug}@{date}"
