"""Resolve a Swedish legal reference to a lagen.nu document id.

No network calls — pure string/regex logic, mirroring sources/uk/resolve.py.

Swedish instruments are numbered `year:number` within a series:

    SFS  2017:630      statutes and ordinances (Svensk författningssamling)
    FFFS 2017:2        Finansinspektionen's regulatory code

The colon is what makes this shape safe to claim. EU references carry a slash
("Regulation (EU) 2023/1114") or none at all (CELEX "32023R1114"), UK ids are
"type/year/number" ("uksi/2017/752"), and FCA citations are dotted
("COBS 4.12A.1"). None of them contain a `year:number` pair, and this module
requires one — see tests/test_lex_registry.py, where the non-overlap is
asserted rather than assumed.

A bare "2017:630" is taken as SFS: it is how Swedish statutes are cited in
running text, and the agency series always print their prefix.
"""

import re

# Agency regulatory codes (författningssamlingar) carried in the mirror. FFFS
# is the one in scope; the others resolve because they share the shape and the
# same dump, not because they have been validated.
SERIES = (
    "fffs|rbfs|rgkfs|kovfs|bolfs|skvfs|nfs|afs|tsfs|livsfs|sosfs|hslffs|"
    "dvfs|lvfs|sjvfs|skolfs|stafs|scbfs|rfs|rffs|fkfs|tfs|slvfs|aafs|rams"
)

_SERIES_RE = re.compile(rf"\b(?P<series>{SERIES})\b[\s:/]*(?P<year>\d{{4}}):(?P<number>\d+)", re.IGNORECASE)
# "SFS 2017:630", "lag (2017:630)", or a bare "2017:630". The year is bounded
# to 1600-2099 so a stray ratio or time-like token cannot masquerade as one.
_SFS_RE = re.compile(r"(?<!\d)(?P<year>1[6-9]\d{2}|20\d{2}):(?P<number>\d+)(?!\d)")
_LAGEN_NU_RE = re.compile(r"lagen\.nu/(?:(?P<series>[a-z]+)/)?(?P<year>\d{4}):(?P<number>\d+)", re.IGNORECASE)


# A pinpoint written before the instrument: "3 kap. 5 § lagen (2017:630)".
# The letter suffix ("8 a §") is part of the number, not a separate word.
_PINPOINT_RE = re.compile(
    r"(?:(?P<chapter>\d+)\s*kap\.?\s*)?(?P<number>\d+(?:\s+[a-zåäö])?)\s*§",
    re.IGNORECASE,
)


def normalise_label(text):
    """Lowercase and tidy a provision label: the letter is lowercase in the source ("8 a §"), and "8 A §" cites the same provision."""
    return re.sub(r"\s+", " ", text.strip()).lower()


def pinpoint(reference):
    """The provision label inside a reference, or None.

    Returns the label in the same form sources/se/artifact.py builds, so the
    gateway can match it against a provision without normalising either side.
    """
    match = _PINPOINT_RE.search(reference or "")
    if not match:
        return None
    number = normalise_label(match.group("number"))
    printed = f"{number} §"
    chapter = match.group("chapter")
    return f"{chapter} kap. {printed}" if chapter else printed


class UnresolvableReference(Exception):
    """Raised when a reference doesn't look like Swedish legislation."""


def resolve(reference):
    """Return (document_id, uri) for a Swedish reference.

    document_id is "2017:630" for a statute and "fffs/2017:2" for an agency
    regulation — the lagen.nu URI path, which is what a caller cites and what
    the mirror is keyed on.
    """
    if not reference or not reference.strip():
        raise UnresolvableReference("empty reference")
    ref = reference.strip()

    match = _LAGEN_NU_RE.search(ref)
    if match:
        series = (match.group("series") or "").lower()
        return _build(series, match.group("year"), match.group("number"))

    match = _SERIES_RE.search(ref)
    if match:
        return _build(match.group("series").lower(), match.group("year"), match.group("number"))

    # Reject anything carrying another source's shape before falling back to a
    # bare year:number, so "uksi/2017/752" can never be read as Swedish.
    if "/" in ref and "lagen.nu" not in ref.lower():
        raise UnresolvableReference(f"not a Swedish reference: {reference!r}")

    match = _SFS_RE.search(ref)
    if match:
        return _build("", match.group("year"), match.group("number"))

    raise UnresolvableReference(f"not a Swedish reference: {reference!r}")


def _build(series, year, number):
    if series and series != "sfs":
        return f"{series}/{year}:{number}", f"https://lagen.nu/{series}/{year}:{number}"
    return f"{year}:{number}", f"https://lagen.nu/{year}:{number}"


def slug(document_id):
    """'fffs/2017:2' -> 'fffs-2017-2'; '2017:630' -> 'sfs-2017-630'."""
    if "/" in document_id:
        series, rest = document_id.split("/", 1)
    else:
        series, rest = "sfs", document_id
    return f"{series}-{rest.replace(':', '-')}"
