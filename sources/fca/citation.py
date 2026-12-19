"""Derive an FCA Handbook chapter_id from a citation string — no I/O.

chapter_id is not opaque: it's sourcebook.lower() + chapter_number, no
separator, letter suffix kept. Confirmed live against four sourcebooks
2026-09-08: COBS 4.12A.1 -> cobs4, PRIN 1.1.1 -> prin1, SYSC 4.1.1 ->
sysc4, COBS 9A.2.1 -> cobs9a. This means a single-citation lookup never
needs a tree fetch — see sources.fca.lookup.
"""

import re

# Chapter numbers never start with 0: that keeps another register's ids (BWBR0020368) out.
_CITATION_RE = re.compile(r"^([A-Za-z]+)\s*([1-9]\d*[A-Za-z]?)(?:\.(.*))?$")


class UnparsableCitation(Exception):
    """The given string doesn't look like an FCA Handbook citation."""


def derive_chapter_id(citation: str) -> tuple[str, str]:
    """('COBS 4.12A.1') -> ('cobs4', 'COBS 4.12A.1')

    Returns (chapter_id, normalized_provision_name) — the second value is
    the exact ProvisionName to filter a chapter's provisions array for.
    """
    match = _CITATION_RE.match(citation.strip())
    if not match:
        raise UnparsableCitation(f"{citation!r} (expected e.g. 'COBS 4.12A.1')")
    sourcebook, chapter, rest = match.group(1), match.group(2), match.group(3)
    chapter_id = f"{sourcebook.lower()}{chapter.lower()}"
    provision_name = f"{sourcebook.upper()} {chapter.upper()}" + (f".{rest.upper()}" if rest else "")
    return chapter_id, provision_name


def sourcebook_of(chapter_id: str) -> str:
    """('cobs4') -> 'cobs' — the sourcebook prefix, for output/fca/<sourcebook>/ paths."""
    match = re.match(r"^([a-z]+)\d", chapter_id)
    if not match:
        raise UnparsableCitation(f"chapter_id {chapter_id!r} doesn't start with letters+digit")
    return match.group(1)
