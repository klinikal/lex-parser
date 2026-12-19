"""Resolve a Federal Register reference to a title and one version of it.

`parse_reference` is pure string logic (no network, unit-testable). `resolve`
adds the API calls needed to turn a name or a register id into a title and to
choose the version.

Accepted references:

* a title id, "C2006A00169" (Act), "F2025L01026" (instrument), "C1959A00006";
* a title id with a date, "C2006A00169@2024-06-01" (the slug of a dated version);
* a compilation register id, "C2026C00520", which PINS that compilation;
* a legislation.gov.au URL (".../C2006A00169/latest/text",
  ".../C2006A00169/2024-06-01/text", ".../Details/C2026C00520");
* a title name, "Corporations Act 2001" (exact match first, else a unique
  substring; an ambiguous name is refused with the candidates listed).

A point-in-time date (YYYY-MM-DD, from `date=` or a URL segment) selects the
compilation in force on that day; no date means the current compilation. The
slug is "<titleId>" for current text and "<titleId>@<date>" for any other
version, so a dated version can never overwrite or stand in for the current
one (the same convention as sources/uk). A pinned register id is dated by that
compilation's start date.
"""

import re
from dataclasses import dataclass, field
from datetime import date as _date
from urllib.parse import urlsplit

from sources.au import fetch

# Letter, four-digit year, a type letter (A Act as made, B/L instrument,
# C compilation, N notifiable instrument ...), five digits.
_ID_RE = re.compile(r"^[A-Z]\d{4}[A-Z]\d{5}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HOSTS = {"legislation.gov.au", "www.legislation.gov.au"}
_FOREIGN_HOSTS = {"legislation.gov.uk", "www.legislation.gov.uk", "eur-lex.europa.eu"}


class UnresolvableReference(Exception):
    """The reference is not one this source can resolve (never a network fault)."""


class AmbiguousReference(UnresolvableReference):
    """A name matched several titles; `candidates` lists (id, name)."""

    def __init__(self, message, candidates):
        super().__init__(message)
        self.candidates = candidates


class MissingVolume(Exception):
    """A multi-volume compilation does not list volumes 1..N, or lacks a file for one.

    Raised rather than returning a shorter document."""


@dataclass(frozen=True)
class Reference:
    kind: str  # "title_id" | "register_id" | "name"
    value: str
    date: str | None = None


def is_compilation_id(value: str) -> bool:
    return bool(_ID_RE.match(value)) and value[5] == "C"


def valid_date(value: str) -> str:
    try:
        if not _DATE_RE.match(value):
            raise ValueError(value)
        parsed = _date.fromisoformat(value)
    except ValueError:
        raise UnresolvableReference(f"{value!r} is not a YYYY-MM-DD date") from None
    if parsed > _date.today():
        raise UnresolvableReference(
            f"{value} is in the future; there is no such version yet"
        )
    return value


def parse_reference(reference: str, date: str | None = None) -> Reference:
    if not reference or not reference.strip():
        raise UnresolvableReference("empty reference")
    ref = reference.strip()
    # "<titleId>@<date>" is the slug a dated version is stored and served under
    slug = re.match(r"^([A-Z]\d{4}[A-Z]\d{5})@(\S+)$", ref)
    if slug:
        if date and date != slug.group(2):
            raise UnresolvableReference(f"{reference!r} names {slug.group(2)} but date={date!r} was also given")
        ref, date = slug.group(1), slug.group(2)
    url_date = None
    if "/" in ref or ref.lower().startswith(("http:", "https:")) or "legislation.gov" in ref:
        candidate = ref if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", ref) else f"https://{ref.lstrip('/')}"
        parsed = urlsplit(candidate)
        host = (parsed.hostname or "").lower()
        if host in _FOREIGN_HOSTS:
            raise UnresolvableReference(f"{reference!r} is not a Federal Register URL")
        if host not in _HOSTS:
            raise UnresolvableReference(f"{reference!r} is not a legislation.gov.au URL")
        segments = [s for s in parsed.path.split("/") if s]
        if segments and segments[0].lower() == "details":
            segments = segments[1:]
        if not segments or not _ID_RE.match(segments[0]):
            raise UnresolvableReference(f"{reference!r} has no register id in its path")
        ref_id = segments[0]
        for seg in segments[1:]:
            low = seg.lower()
            if _DATE_RE.match(seg):
                url_date = seg
            elif low in ("asmade", "as-made"):
                raise UnresolvableReference(
                    f"{reference!r} asks for the as-made version, which is not supported "
                    "(it would otherwise be recorded as the current text)"
                )
            elif low in ("latest", "text", "downloads", "details", "versions", "authorised", "authorized"):
                continue
            else:
                continue  # a fragment path (/text/1): the whole instrument is always fetched
        if url_date and date and url_date != date:
            raise UnresolvableReference(f"{reference!r} names {url_date} but date={date!r} was also given")
        date = date or url_date
        value, kind = ref_id, ("register_id" if is_compilation_id(ref_id) else "title_id")
    elif _ID_RE.match(ref.upper()) and ref == ref.upper():
        value = ref
        kind = "register_id" if is_compilation_id(ref) else "title_id"
    else:
        value, kind = ref, "name"
    if date is not None:
        date = valid_date(date)
    if kind == "register_id" and date:
        raise UnresolvableReference(
            f"{reference!r} is a compilation register id, which already pins a version; drop the date"
        )
    return Reference(kind, value, date)


def slug_for(title_id: str, date: str | None) -> str:
    return title_id if date is None else f"{title_id}@{date}"


def split_slug(slug: str) -> tuple[str, str | None]:
    title_id, _, date = slug.partition("@")
    return title_id, (date or None)


@dataclass
class Version:
    """One (registerId, rectification) of a title: its Word volumes and PDF rows."""

    register_id: str
    rectification: int
    start: str  # YYYY-MM-DD
    compilation_number: str
    word: list = field(default_factory=list)  # rows, ordered by volume
    pdf: list = field(default_factory=list)

    @property
    def volumes(self) -> int:
        return len({r.get("volumeNumber", 0) for r in self.word})

    @property
    def is_authorised(self) -> bool:
        return bool(self.word) and all(r.get("isAuthorised") for r in self.word)

    @property
    def pdf_is_authorised(self) -> bool:
        return bool(self.pdf) and all(r.get("isAuthorised") for r in self.pdf)

    @property
    def sort_key(self):
        number = int(self.compilation_number) if str(self.compilation_number).isdigit() else -1
        return (self.start, number, self.rectification)


def group_versions(rows: list[dict]) -> list[Version]:
    """Group Primary Word/Pdf document rows into versions, oldest first."""
    by_key: dict[tuple, Version] = {}
    for row in rows:
        if row.get("type", "Primary") != "Primary":
            continue
        key = (row["registerId"], row.get("rectificationVersionNumber", 0))
        version = by_key.get(key)
        if version is None:
            version = by_key[key] = Version(
                register_id=row["registerId"],
                rectification=row.get("rectificationVersionNumber", 0),
                start=row["start"][:10],
                compilation_number=str(row.get("compilationNumber") or ""),
            )
        if row["format"] == "Word":
            version.word.append(row)
        elif row["format"] == "Pdf":
            version.pdf.append(row)
    for version in by_key.values():
        version.word.sort(key=lambda r: r.get("volumeNumber", 0))
        version.pdf.sort(key=lambda r: r.get("volumeNumber", 0))
    return sorted((v for v in by_key.values() if v.word), key=lambda v: v.sort_key)


def select_version(versions: list[Version], date: str | None = None) -> Version:
    """The version in force on `date` (latest start <= date), or the current one.

    Among the (registerId, rectification) pairs sharing that start, the
    authorised one is preferred: a re-issue whose PDF is authorised beats one
    whose PDF is not, and the highest rectification wins within each class.
    """
    if not versions:
        raise UnresolvableReference("the title has no Word documents on the Register")
    eligible = versions if date is None else [v for v in versions if v.start <= date]
    if not eligible:
        raise UnresolvableReference(
            f"no version was in force on {date}; the earliest starts {versions[0].start}"
        )
    latest_start = max(v.start for v in eligible)
    same = [v for v in eligible if v.start == latest_start]
    best_number = max(v.sort_key[1] for v in same)
    same = [v for v in same if v.sort_key[1] == best_number]
    authorised = [v for v in same if v.pdf_is_authorised or v.is_authorised]
    pool = authorised or same
    return max(pool, key=lambda v: v.rectification)


@dataclass
class Resolved:
    title: dict
    version: Version
    slug: str
    requested_date: str | None


def _title_for_register_id(register_id: str) -> str:
    rows = fetch.documents_by_register_id(register_id)
    ids = {r["titleId"] for r in rows}
    if not ids:
        raise UnresolvableReference(f"{register_id}: no such register id on the Federal Register")
    return sorted(ids)[0]


def _title_from_name(name: str) -> dict:
    rows = fetch.find_titles_by_name(name)
    if not rows:
        raise UnresolvableReference(f"{name!r}: no title with that name on the Federal Register")
    exact = [r for r in rows if r["name"].lower() == name.lower()]
    rows = exact or rows
    if len(rows) > 1:
        candidates = sorted((r["id"], r["name"]) for r in rows)
        raise AmbiguousReference(
            f"{name!r} matches {len(rows)} titles; use a title id: "
            + "; ".join(f"{i} ({n})" for i, n in candidates[:8]),
            candidates,
        )
    return rows[0]


def check_volumes_listed(version: Version, title_id: str = "") -> None:
    """Loud failure unless the Word volumes are exactly 1..N, once each, and the PDF lists the same ones."""
    numbers = sorted({r.get("volumeNumber", 0) for r in version.word})
    where = f"{title_id} {version.register_id}".strip()
    if version.volumes > 1:
        if numbers != list(range(1, version.volumes + 1)) or len(version.word) != len(numbers):
            raise MissingVolume(f"{where}: the API lists Word volumes {[r.get('volumeNumber') for r in version.word]}, expected 1..{version.volumes}")
    pdf_numbers = sorted({r.get("volumeNumber", 0) for r in version.pdf})
    if version.pdf and pdf_numbers != numbers:
        raise MissingVolume(f"{where}: the API lists Word volumes {numbers} but PDF volumes {pdf_numbers}")


def resolve(reference: str, date: str | None = None) -> Resolved:
    """Network: title row + the chosen Version. Raises UnresolvableReference,
    MissingVolume or a fetch.AuApiError."""
    ref = parse_reference(reference, date)
    pinned = None
    if ref.kind == "register_id":
        title_id = _title_for_register_id(ref.value)
        pinned = ref.value
        title = _one_title(title_id)
    elif ref.kind == "title_id":
        title = _one_title(ref.value)
    else:
        title = _title_from_name(ref.value)
    versions = group_versions(fetch.primary_documents(title["id"]))
    if pinned:
        mine = [v for v in versions if v.register_id == pinned]
        if not mine:
            raise UnresolvableReference(f"{pinned} has no Word document on the Register")
        version = select_version(mine)
        slug = slug_for(title["id"], version.start)
    else:
        version = select_version(versions, ref.date)
        slug = slug_for(title["id"], ref.date)
    check_volumes_listed(version, title["id"])
    return Resolved(title, version, slug, ref.date)


def _one_title(title_id: str) -> dict:
    rows = fetch.find_titles_by_id(title_id)
    if not rows:
        raise UnresolvableReference(f"{title_id}: no such title on the Federal Register")
    return rows[0]
