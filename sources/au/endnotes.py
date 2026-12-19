"""Endnote 4 (amendment history) as Amendment provenance, plus Endnote 3 names.

Every compilation ends with endnotes. Endnote 3 is the legislation history: one
row per amending law ("Act | Number and year | ..."). Endnote 4 is a table
"Provision affected | How affected", rows like

    s 5A      ad No 110, 2024
    s 6       am No 52, 2007; SLI 2008 No 2; No 45, 2008
    (blank)   rep No 110, 2024            <- continues the provision above

with the actions am (amended), ad (added or inserted), rep (repealed), rs
(repealed and substituted) and rn (renumbered). Each (action, amending law) is
an `Amendment` on the Article whose number the row names; the amending law's
title is resolved from Endnote 3 where it is listed.

What is NOT attached, and is counted in the document's `amendment_history`
block rather than guessed: a row for a Part/Division/Schedule/heading, a
provision range ("ss 5-7"), and a key that names no Article of this document.

A row names its target by the EXACT provision number ("323DAAA" is not "323DAA"; letters run to six). The
"Small business guide" pseudo-sections numbered 1..N are never a target: the endnote's "s 9" is the Act's s 9.

UNDERLINED entries are amendments that have not yet commenced: the compilation states their effect "is not shown
in the text" and underlines them in the endnotes. Each such `Amendment` carries `commenced: false`.
"""

import re
from collections import Counter

from sources.au.docx import Docx, Para, Table, norm
from sources.au.model import AuAmendment, Amendment

_TYPES = {"am": "amendment", "ad": "addition", "rep": "repeal", "rs": "substitution", "rn": "renumbering"}
_ACTION = re.compile(r"(?:(?<=^)|(?<=\s))(am|ad|rep|rs|rn|ed|exp)(?=\s)")
_KEY = re.compile(r"^(?:ss?|rr?|regs?|cls?|c|paras?)\.?\s+(.+)$", re.I)
_NUM = re.compile(r"\d+[A-Z]{0,6}(?:\.\d+[A-Z]{0,6})*(?:-\d+[A-Z]{0,6}(?:\.\d+[A-Z]{0,6})*)?", re.I)


def _cell(cell) -> str:
    return norm(" ".join(norm(p.text) for p in cell if norm(p.text)))


def _endnote_tables(doc: Docx):
    start = next((i for i, b in enumerate(doc.blocks) if isinstance(b, Para) and b.style == "ENotesHeading1"), None)
    if start is None:
        return []
    return [b for b in doc.blocks[start:] if isinstance(b, Table)]


def legislation_names(doc: Docx) -> dict:
    """{"110, 2024": "Anti-Money Laundering ... Act 2024"} from Endnote 3."""
    names = {}
    for table in _endnote_tables(doc):
        head = [_cell(c) for c in table.rows[0]] if table.rows else []
        if len(head) >= 2 and head[0].lower().startswith("act") and head[1].lower().startswith("number and year"):
            for row in table.rows[1:]:
                if len(row) >= 2:
                    name = re.sub(r"\s*\([A-Z]\d{4}[A-Z]\d{5}\)\s*$", "", _cell(row[0]))
                    ny = _cell(row[1]).strip()
                    if name and ny:
                        names[ny] = name
    return names


def key_numbers(key: str) -> list[str]:
    """The provision numbers an Endnote 4 key names ("s 5A", "ss 5, 6(2)") or [] for a heading/range row."""
    m = _KEY.match(key)
    if not m or re.search(r"[–—]|\bto\b", m.group(1)):
        return []
    numbers = []
    for item in re.split(r",|;|\band\b", m.group(1), flags=re.I):
        # Subsection/subregulation markers qualify the provision, not its number.
        item = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", item.strip())
        if not _NUM.fullmatch(item):
            return []
        numbers.append(item)
    return numbers


def _underlined(cell) -> list[str]:
    return [norm(u) for p in cell for u in p.underlined if norm(u)]


def _is_uncommenced(ref: str, underlined: list[str], key_underlined: bool) -> bool:
    core = norm(re.split(r"\s+\(", ref)[0])  # "No 57, 2026 (sch 2 (item 44))" is underlined from "No 57, 2026"
    return key_underlined or any(core in u for u in underlined)


def uncommenced_refs(how: str, underlined: list[str], key_underlined: bool) -> int:
    return sum(1 for _, refs in parse_actions(how) for r in refs if _is_uncommenced(r, underlined, key_underlined))


def history_rows(doc: Docx) -> list[tuple[str, str, list[str], bool]]:
    """[(provision key, how affected, underlined text of "how", key underlined)], blank keys resolved to the row above."""
    for table in _endnote_tables(doc):
        head = [_cell(c).lower() for c in table.rows[0]] if table.rows else []
        if head[:2] == ["provision affected", "how affected"]:
            rows, key, key_ul = [], "", False
            for row in table.rows[1:]:
                if len(row) < 2:
                    continue
                k, how = _cell(row[0]), _cell(row[1])
                if k:
                    key, key_ul = k, bool(_underlined(row[0]))
                if how:
                    rows.append((key, how, _underlined(row[1]), key_ul))
            return rows
    return []


def parse_actions(how: str):
    """[(action, [amending law, ...])] from "am No 8, 2010; No 130, 2017 rep No 1, 2020"."""
    parts = _ACTION.split(how)
    out = []
    i = 1
    while i < len(parts) - 1:
        action, refs = parts[i], parts[i + 1]
        out.append((action, [r.strip(" .") for r in refs.split(";") if r.strip(" .")]))
        i += 2
    return out


def attach(doc: Docx, articles: list, names: dict | None = None) -> dict:
    """Fill `amendments` on matching Articles; return the counts that go in the document block."""
    names = legislation_names(doc) if names is None else names
    # a guide pseudo-section ("Part 1.5 guide, section 9") is not the Act's section of that number
    operative = [a for a in articles if getattr(a, "kind", "operative") != "guide"]
    counts = Counter(a.number for a in operative)
    # A bare endnote number cannot tell apart two provisions that print the same number.
    by_number = {a.number: a for a in operative if counts[a.number] == 1}
    stats = {"rows": 0, "attached": 0, "amendments": 0, "unattached_structure": 0, "unattached_range": 0,
             "unattached_unknown": 0, "unattached_examples": [], "uncommenced_amendments": 0,
             "uncommenced_not_attached": 0}
    uncommenced_total = 0
    for key, how, underlined, key_underlined in history_rows(doc):
        stats["rows"] += 1
        uncommenced_total += uncommenced_refs(how, underlined, key_underlined)
        m = _KEY.match(key)
        if not m:
            stats["unattached_structure"] += 1
            continue
        target = m.group(1)
        if re.search(r"[–—]|\bto\b", target):
            stats["unattached_range"] += 1
            continue
        numbers = key_numbers(key)
        hit = [by_number[n] for n in numbers if n in by_number]
        if not numbers or not hit:
            stats["unattached_unknown"] += 1

            if len(stats["unattached_examples"]) < 10:
                stats["unattached_examples"].append(key)
            continue
        actions = parse_actions(how)
        if not actions:
            stats["unattached_unknown"] += 1
            continue
        for art in hit:
            for action, refs in actions:
                for ref in refs:
                    ny = re.sub(r"^(?:No\.?\s*)", "", ref).strip()
                    title = names.get(ny) or names.get(ny.replace("\u00a0", " "))
                    note = f"{key}: {action} {ref}" + (f" ({title})" if title else "")
                    if _is_uncommenced(ref, underlined, key_underlined):
                        art.amendments.append(AuAmendment(type=_TYPES.get(action, "other"), ref=ref, note=note, commenced=False))
                        stats["uncommenced_amendments"] += 1

                    else:
                        art.amendments.append(Amendment(type=_TYPES.get(action, "other"), ref=ref, note=note))
                    stats["amendments"] += 1
        stats["attached"] += 1
    stats["uncommenced_not_attached"] = uncommenced_total - stats["uncommenced_amendments"]
    return stats
