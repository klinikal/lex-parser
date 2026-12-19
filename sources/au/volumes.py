"""Multi-volume compilations read as ONE document.

The Register splits very large compilations (Corporations Act 2001: 7 volumes) into
several .docx files. Each volume repeats the cover and "About this compilation", carries
a contents page for ITS OWN provisions only, and a chapter or Part that runs across a
volume boundary is announced again at the top of the next volume (with its margin note).
Only the last volume has the endnotes (amendment history for the whole compilation).

`merge` builds one `Docx` in volume order so the ordinary walker and gate apply
unchanged, and so a provision split across a boundary is joined rather than lost:

  front       volume 1's cover and "About this compilation", then the contents entries
              (TOC*) of EVERY volume in order
  body        each volume's body (first ActHead .. endnotes), in volume order
  endnotes    the last volume's

Removed, and counted per volume in the report (the document's `volumes` block):
  * the cover/"About" text of volumes 2..N (the same boilerplate);
  * a heading repeated at the top of a volume for a chapter/Part/Division/Schedule that is
    still open from the previous volume, with the margin notes straight after it.

`check_volumes` is part of the gate (called by check_au_document): volume numbers are
1..N and N is what the API listed, every volume's own contents entries equal its own
ActHead5 headings, their concatenation equals the merged body's, and the report's counts
reconcile with the merged document. A missing volume is a loud failure at fetch time
(sources/au/resolve.py), never a shorter document.
"""

import re

from sources.au.docx import Docx, Para, Table, norm, read
from sources.au.opc import _ANNEX_TYPES, _HEAD, _RANK

_NUMBER = re.compile(r"^(\d+(?:[A-Z]{1,6}\d+)?[A-Z]{0,6}(?:[-.]\d+[A-Z]{0,6})*)\s+(.*)$")


def _regions(doc: Docx):
    blocks = doc.blocks
    first = next((i for i, b in enumerate(blocks) if isinstance(b, Para) and (b.style or "").startswith("ActHead")), None)
    if first is None:
        # A final volume may hold only the endnotes (the Corporations Regulations' volume 7 does).
        notes = next((i for i, b in enumerate(blocks) if isinstance(b, Para) and b.style == "ENotesHeading1"), None)
        if notes is None:
            raise NotImplementedError("a volume has neither a body (ActHead) nor endnotes")
        return notes, notes
    end = next((i for i, b in enumerate(blocks) if i > first and isinstance(b, Para) and b.style == "ENotesHeading1"), len(blocks))
    return first, end


def _paras(block):
    return [block] if isinstance(block, Para) else [p for row in block.rows for c in row for p in c]


def _rank(text: str):
    m = _HEAD.match(norm(text))
    if not m:
        return None
    return 0 if m.group("type") in _ANNEX_TYPES else _RANK[m.group("type")]


def volume_toc_and_heads(doc: Docx):
    first, end = _regions(doc)
    toc = []
    for b in doc.blocks[:first]:
        for p in _paras(b):
            if p.style == "TOC5":
                m = _NUMBER.match(norm(re.sub(r"\t\d+$", "", p.text).replace("\t", "  ")))
                if m:
                    toc.append((m.group(1), m.group(2).strip()))
    heads = []
    for b in doc.blocks[first:end]:
        if isinstance(b, Para) and b.style == "ActHead5":
            m = _NUMBER.match(norm(b.text))
            if m:
                heads.append((m.group(1), m.group(2).strip()))
    return toc, heads


def merge(docs: list[Docx]):
    """(merged Docx, per-volume report). `docs` are in volume order."""
    if len(docs) < 2:
        raise ValueError("merge needs two or more volumes")
    toc_blocks, body_blocks, report = [], [], []
    front = None
    open_heads: dict[int, str] = {}
    endnotes = []
    footnotes = 0
    for n, doc in enumerate(docs, 1):
        first, end = _regions(doc)
        if end < len(doc.blocks) and n < len(docs):
            raise NotImplementedError(f"volume {n} of {len(docs)} has endnotes; only the last volume may")
        tocs = [p for b in doc.blocks[:first] for p in _paras(b) if (p.style or "").startswith("TOC")]
        toc_blocks.extend(b for b in doc.blocks[:first] if isinstance(b, Para) and (b.style or "").startswith("TOC"))
        if n == 1:
            front = [b for b in doc.blocks[:first] if not (isinstance(b, Para) and (b.style or "").startswith("TOC"))]
            front_dropped = 0
        else:
            front_dropped = sum(
                len(_paras(b)) for b in doc.blocks[:first]
                if not (isinstance(b, Para) and (b.style or "").startswith("TOC"))
            )
        body = list(doc.blocks[first:end])
        dropped = []
        i = 0
        if n > 1:
            while i < len(body):
                b = body[i]
                if isinstance(b, Para) and not norm(b.text) and (b.style is None or b.style == "Header"):
                    i += 1
                    continue
                if isinstance(b, Para) and (b.style or "").startswith("ActHead") and b.style != "ActHead5":
                    rank = _rank(b.text)
                    if rank is not None and open_heads.get(rank) == norm(b.text):
                        dropped.append(norm(b.text))
                        i += 1
                        while i < len(body) and isinstance(body[i], Para) and body[i].style == "notemargin":
                            dropped.append(norm(body[i].text))
                            i += 1
                        continue
                break
            # leading empties before the first kept block were skipped above; keep only what follows
        kept = body[i:] if n > 1 else body
        for b in kept:
            if isinstance(b, Para) and (b.style or "").startswith("ActHead") and b.style != "ActHead5":
                rank = _rank(b.text)
                if rank is None:
                    continue
                if rank == 0:
                    open_heads.clear()
                else:
                    for r in [r for r in open_heads if r >= rank]:
                        del open_heads[r]
                open_heads[rank] = norm(b.text)
        body_blocks.extend(kept)
        if n == len(docs):
            endnotes = list(doc.blocks[end:])
        footnotes += doc.footnote_count
        toc, heads = volume_toc_and_heads(doc)
        report.append({
            "volume": n, "provisions": len(heads), "contents_entries": len(toc),
            "front_paragraphs_dropped": front_dropped,
            "continuation_headings_dropped": len(dropped),
            "dropped": dropped,
            "body_paragraphs_skipped_before_first_heading": i if n > 1 else 0,
        })
    merged = Docx(front + toc_blocks + body_blocks + endnotes, footnotes)
    return merged, report


def load(paths):
    """(Docx, volume Docx list or None, report or None) for one or several files."""
    if len(paths) == 1:
        return read(paths[0]), None, None
    volumes = [read(p) for p in paths]
    merged, report = merge(volumes)
    return merged, volumes, report


def check_volumes(volumes: list[Docx], data: dict) -> list[str]:
    problems = []
    meta = data["document"]
    detail = meta.get("volume_detail")
    n = meta.get("volumes", 1)
    if n != len(volumes):
        problems.append(f"volumes: the API lists {n} volumes but {len(volumes)} were read")
    if not detail or len(detail) != len(volumes):
        problems.append("volumes: the document records no per-volume detail")
        return problems
    all_heads = []
    for i, doc in enumerate(volumes, 1):
        toc, heads = volume_toc_and_heads(doc)
        if toc != heads:
            at = next((k for k, (a, b) in enumerate(zip(toc, heads)) if a != b), min(len(toc), len(heads)))
            problems.append(f"volumes: volume {i} contents and body differ at #{at} ({len(toc)} vs {len(heads)})")
        if detail[i - 1]["provisions"] != len(heads) or detail[i - 1]["contents_entries"] != len(toc):
            problems.append(f"volumes: volume {i} counts in the document do not match the .docx")
        all_heads.extend(heads)
    served = [(a["number"], a["title"]) for a in data["articles"]] + [
        (p["number"], p["title"]) for an in data["annexes"] for p in an["parts"] if p.get("heading")
    ]
    if sorted(served) != sorted(all_heads):
        problems.append(
            f"volumes: {len(all_heads)} provisions across the volumes but {len(served)} served "
            "(one lost or duplicated at a boundary)"
        )
    return problems
