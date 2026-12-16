"""Resolve a EUR-Lex URL, CELEX number, or statutory reference to a CELEX
number. No network calls - pure string/regex logic, fully unit-testable.

CELEX construction: "3" (legislation sector) + 4-digit year + type letter
+ number zero-padded to at least 4 digits. Consolidated texts use sector
"0" and a "-YYYYMMDD" suffix naming the date that version took effect
(02015L0849-20240709); they are the same act with later amendments folded
in, and are only ever reached by an explicit consolidated CELEX or an ELI
URL carrying a date - a statutory reference always means the original. Two statutory citation styles
exist and are NOT interchangeable: new style is year-first with no "No"
("Regulation (EU) 2023/1114"), old style is number-first with "No"
("Regulation (EU) No 575/2013").
"""

import re


class UnresolvableReference(Exception):
    """Raised when a reference/URL doesn't match any supported format."""


_TYPE_LETTER = {
    "reg": "R", "regulation": "R",
    "dir": "L", "directive": "L",
    "dec": "D", "decision": "D",
}

_CELEX_RE = re.compile(r"^(?:3\d{4}[RLD]\d{4,}|0\d{4}[RLD]\d{4,}-\d{8})$")
_ELI_URL_RE = re.compile(
    r"eur-lex\.europa\.eu/eli/(?P<type>reg|dir|dec)/(?P<year>\d{4})/(?P<number>\d+)/oj",
    re.IGNORECASE,
)
# Dated ELI form of a consolidated version: /eli/dir/2015/849/2018-07-09
_ELI_CONSOLIDATED_URL_RE = re.compile(
    r"eur-lex\.europa\.eu/eli/(?P<type>reg|dir|dec)/(?P<year>\d{4})/(?P<number>\d+)/"
    r"(?P<date>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?:/|$|[?#])",
    re.IGNORECASE,
)
_LEGAL_CONTENT_CELEX_RE = re.compile(r"CELEX(?::|%3A)(?P<celex>\w+(?:-\d{8})?)", re.IGNORECASE)
_OLD_STYLE_REF_RE = re.compile(
    r"(?P<type>Regulation|Directive|Decision)\s*\((?:EU|EC|EEC)\)\s*No\s*(?P<number>\d+)/(?P<year>\d{4})",
    re.IGNORECASE,
)
_BARE_REF_RE = re.compile(
    r"(?P<type>Regulation|Directive|Decision)\s*\((?:EU|EC|EEC)\)\s*(?:No\s*)?(?P<a>\d{1,4})/(?P<b>\d{1,4})\b",
    re.IGNORECASE,
)
_NEW_STYLE_REF_RE = re.compile(
    r"(?P<type>Regulation|Directive|Decision)\s*\((?:EU|EC|EEC)\)\s*(?P<year>\d{4})/(?P<number>\d+)",
    re.IGNORECASE,
)
# The origin marker as a trailing suffix rather than a leading parenthetical
# — "Directive 2009/110/EC", not "Directive (EC) 2009/110" — is how almost
# every directive up to ~2015 is actually cited (the "(EU) YYYY/N" style is
# the newer convention). Not just a pre-Lisbon quirk: "Directive 2014/65/EU"
# (MiFID II) uses this same trailing form. GitHub issue #5.
_TRAILING_SUFFIX_REF_RE = re.compile(
    r"(?P<type>Regulation|Directive|Decision)\s+(?P<year>\d{4})/(?P<number>\d+)/(?:EC|EU|EEC|Euratom)\b",
    re.IGNORECASE,
)

_SUPPORTED_FORMATS_MSG = (
    "Supported formats: a bare CELEX number (32023R1114), a EUR-Lex "
    "legal-content URL with ?uri=CELEX:..., a EUR-Lex ELI URL "
    "(https://eur-lex.europa.eu/eli/dir/2015/2366/oj/eng), a consolidated "
    "CELEX (02015L0849-20240709) or dated ELI URL, or a statutory "
    'reference ("Regulation (EU) 2023/1114", "Regulation (EU) No 575/2013", '
    'or "Directive 2009/110/EC").'
)


def _build_celex(type_word, year, number):
    letter = _TYPE_LETTER[type_word.lower()]
    return f"3{year}{letter}{number.zfill(4)}"


def resolve(reference_or_url: str) -> str:
    text = reference_or_url.strip()

    if _CELEX_RE.match(text):
        return text

    m = _LEGAL_CONTENT_CELEX_RE.search(text)
    if m:
        return m.group("celex").upper()

    m = _ELI_CONSOLIDATED_URL_RE.search(text)
    if m:
        base = _build_celex(m.group("type"), m.group("year"), m.group("number"))
        return f"0{base[1:]}-{m.group('date')}{m.group('month')}{m.group('day')}"

    m = _ELI_URL_RE.search(text)
    if m:
        return _build_celex(m.group("type"), m.group("year"), m.group("number"))

    m = _OLD_STYLE_REF_RE.search(text)
    if m:
        return _build_celex(m.group("type"), m.group("year"), m.group("number"))

    m = _BARE_REF_RE.search(text)
    if m:
        # "Regulation (EU) 2023/1114" is year/number, "Regulation (EU) 910/2014" (no "No") is
        # number/year: the one that is a plausible year (1957-2100, four digits) is the year
        a, b = m.group("a"), m.group("b")
        if len(a) == 4 and 1957 <= int(a) <= 2100:
            return _build_celex(m.group("type"), a, b)
        if len(b) == 4 and 1957 <= int(b) <= 2100:
            return _build_celex(m.group("type"), b, a)

    m = _TRAILING_SUFFIX_REF_RE.search(text)
    if m:
        return _build_celex(m.group("type"), m.group("year"), m.group("number"))

    raise UnresolvableReference(
        f"could not resolve {reference_or_url!r} to a CELEX number. {_SUPPORTED_FORMATS_MSG}"
    )
