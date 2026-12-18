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
"""

import re

from common.schema import Amendment
from sources.au.docx import Docx, Para, Table, norm

_TYPES = {"am": "amendment", "ad": "addition", "rep": "repeal", "rs": "substitution", "rn": "renumbering"}
_ACTION = re.compile(r"(?:(?<=^)|(?<=\s))(am|ad|rep|rs|rn|ed|exp)(?=\s)")
_KEY = re.compile(r"^(?:ss?|rr?|regs?|cls?|c|paras?)\s+(.+)$", re.I)
_NUM = re.compile(r"\d+[A-Z]{0,3}(?:-\d+[A-Z]{0,3})?")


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


def history_rows(doc: Docx) -> list[tuple[str, str]]:
    """[(provision key, how affected)] with blank keys resolved to the row above."""
    for table in _endnote_tables(doc):
        head = [_cell(c).lower() for c in table.rows[0]] if table.rows else []
        if head[:2] == ["provision affected", "how affected"]:
            rows, key = [], ""
            for row in table.rows[1:]:
                if len(row) < 2:
                    continue
                k, how = _cell(row[0]), _cell(row[1])
                if k:
                    key = k
                if how:
                    rows.append((key, how))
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
    by_number = {a.number: a for a in articles}
    stats = {"rows": 0, "attached": 0, "amendments": 0, "unattached_structure": 0, "unattached_range": 0,
             "unattached_unknown": 0, "unattached_examples": []}
    for key, how in history_rows(doc):
        stats["rows"] += 1
        m = _KEY.match(key)
        if not m:
            stats["unattached_structure"] += 1
            continue
        target = m.group(1)
        if re.search(r"[–—]|\bto\b", target):
            stats["unattached_range"] += 1
            continue
        numbers = [n for n in _NUM.findall(re.split(r"\(", target)[0])]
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
                    art.amendments.append(Amendment(type=_TYPES.get(action, "other"), ref=ref, note=note))
                    stats["amendments"] += 1
        stats["attached"] += 1
    return stats
