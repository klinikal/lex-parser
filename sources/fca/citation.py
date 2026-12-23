"""Derive an FCA Handbook chapter_id from a citation string — no I/O.

chapter_id is not opaque: it's sourcebook.lower() + chapter_number, no
separator, letter suffix kept. Confirmed live against four sourcebooks
2026-09-08: COBS 4.12A.1 -> cobs4, PRIN 1.1.1 -> prin1, SYSC 4.1.1 ->
sysc4, COBS 9A.2.1 -> cobs9a. This means a single-citation lookup never
needs a tree fetch — see sources.fca.lookup.
"""

import re

# A citation names a chapter by sourcebook, an optional App/Sch/Schedule/TP part and a chapter token. A chapter
# number never starts with 0 (that keeps another register's ids, BWBR0020368, out); it may start with "-" (RFCCBS -1)
# and carry a letter suffix (9A) or a hyphenated one (5-A). An Annex follows the chapter ("SECN 11 Annex 1").
KIND_RE = r"(?:App|Sch|Schedule|TP)"
CHAPTER_TOKEN_RE = r"-?[1-9]\d*(?:-?[A-Za-z]+)?"
_CITATION_RE = re.compile(
    rf"^([A-Za-z]+(?:-[A-Za-z]+)?)(?:\s+({KIND_RE})\s+|\s*)({CHAPTER_TOKEN_RE})(?:\.(.*)|(\s+Annex\b.*))?$",
    re.IGNORECASE,
)
_KIND_NAME = {"app": "App", "sch": "Sch", "schedule": "Schedule", "tp": "TP"}
# the chapter id spells every kind "sch" for a Schedule
_KIND_ID = {"app": "app", "sch": "sch", "schedule": "sch", "tp": "tp"}


class UnparsableCitation(Exception):
    """The given string doesn't look like an FCA Handbook citation."""


def derive_chapter_id(citation: str) -> tuple[str, str]:
    """('COBS 4.12A.1') -> ('cobs4', 'COBS 4.12A.1'); ('DISP App 5.1') -> ('dispapp5', 'DISP App 5.1')

    Returns (chapter_id, normalized_provision_name): the name keeps the Handbook's own casing of the parts
    (`App`, `Sch`, `TP`, `Annex`). The id is the rule's best guess: a few chapters cannot be derived (`MAR 5-A`
    is `mar5a2`, `EMPS Ann 1` is in `emps2`), so a caller holding the cache confirms it with
    `sources.fca.chapters.locate`.
    """
    match = _CITATION_RE.match(re.sub(r"\s+", " ", citation.strip()))
    if not match:
        raise UnparsableCitation(f"{citation!r} (expected e.g. 'COBS 4.12A.1', 'DISP App 5.1', 'SECN 11 Annex 1')")
    sourcebook, kind, chapter, rest, annex = match.groups()
    kind_key = kind.lower() if kind else ""
    chapter_id = f"{sourcebook.lower().replace('-', '')}{_KIND_ID.get(kind_key, '')}{chapter.lower().replace('-', '') if chapter[0] != '-' else chapter.lower()}"
    name = f"{sourcebook.upper()} " + (f"{_KIND_NAME[kind_key]} " if kind else "") + chapter.upper()
    if rest is not None:
        name += f".{rest.upper()}"
    elif annex:
        name += " Annex" + annex.strip()[len("Annex"):]
    return chapter_id, name


def sourcebook_of(chapter_id: str) -> str:
    """('cobs4') -> 'cobs' — the sourcebook prefix, for output/fca/<sourcebook>/ paths."""
    match = re.match(r"^([a-z]+)-?\d", chapter_id)
    if not match:
        raise UnparsableCitation(f"chapter_id {chapter_id!r} doesn't start with letters+digit")
    return match.group(1)
