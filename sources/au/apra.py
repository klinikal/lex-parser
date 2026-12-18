"""Walker for APRA prudential standards (and other numbered-paragraph instruments).

These are not drafted by the Office of Parliamentary Counsel: the .docx has no
semantic section styles and the paragraph numbers ("18.", "(a)", "(i)") are
AUTOMATIC list numbering, which sources/au/docx.py computes. The unit is the
numbered paragraph:

  Article    one top-level numbered paragraph ("paragraph 18"), titled by the
             nearest heading above it
    Paragraph  one unnumbered Paragraph holding the paragraph's own text
      Point    (a), (b) ... and their (i), (ii) sub-points
  Annex      an "Attachment" / "Appendix" / "Schedule" heading and what follows
  structure  every heading, in the `outline`

Everything before the first heading that leads into paragraph 1 (the
determination's own wording, the "Objectives and key requirements" box) is the
`preliminary`. It is kept and gated but not served as provisions.

One-cell tables are boxes: their paragraphs are read as ordinary paragraphs.
Any other table is a data table (typed note, or the attachment's data_table).
Unnumbered, non-heading text inside the body is continuation text and attaches
to its paragraph's `trailing_text`.
"""

import re

from sources.au.docx import Docx, Para, Table, norm, total_drawings
from sources.au.model import AuAnnex, AuAnnexPart, AuArticle, Note
from sources.au.opc import (
    Group,
    Node,
    Parsed,
    _finish_article,
    _notes,
    slug,
)

_TOP = re.compile(r"^(\d+)\.$")
_KEY = re.compile(r"^\(?([0-9A-Za-z]+)[.)]?$")
_ANNEX = re.compile(r"^(Attachment|Appendix|Schedule|Annex)\b[\s\u00a0:–—-]*(.*)$", re.I)


def _flatten(blocks):
    """Paragraphs and data tables, with one-cell box tables dissolved into paragraphs."""
    for b in blocks:
        if isinstance(b, Para):
            yield b
        elif all(len(row) == 1 for row in b.rows):
            for row in b.rows:
                yield from row[0]
        else:
            yield b


def _key(number: str) -> str:
    m = _KEY.match(number.strip())
    return m.group(1) if m else number.strip("().")


def parse(doc: Docx, collection: str | None = None) -> Parsed:
    items = list(_flatten(doc.blocks))
    end = next((i for i, b in enumerate(items) if isinstance(b, Para) and b.style == "ENotesHeading1"), len(items))
    first = next(
        (i for i, b in enumerate(items[:end]) if isinstance(b, Para) and b.number and b.ilvl == 0 and _TOP.match(b.number)), None
    )
    if first is None:
        raise NotImplementedError("no top-level numbered paragraph: not a numbered-paragraph standard")
    start = first
    while start > 0:
        prev = items[start - 1]
        if isinstance(prev, Para) and (prev.outline is not None or not norm(prev.text)):
            start -= 1
        else:
            break
    while start < first and not (isinstance(items[start], Para) and norm(items[start].text)):
        start += 1

    stats = {
        "toc_paragraphs": 0, "header_paragraphs": 0, "empty_paragraphs": 0, "endnote_paragraphs": 0,
        "divider_paragraphs": 0, "footnotes_not_served": doc.footnote_count,
        "formulas_served": 0, "graphics_omitted": total_drawings(doc),
    }
    preliminary = []
    for b in items[:start]:
        if isinstance(b, Table):
            for row in b.rows:
                for cell in row:
                    for p in cell:
                        if norm(p.text):
                            preliminary.append(norm(p.text))
        elif norm(b.text):
            preliminary.append(norm(b.text))
        else:
            stats["empty_paragraphs"] += 1
    stats["endnote_paragraphs"] = sum(
        len([p for row in b.rows for c in row for p in c]) if isinstance(b, Table) else 1 for b in items[end:]
    )

    articles, annexes, outline, used = [], [], [], set()
    cur_art = cur_group = cur_annex = None
    headings = {}  # outline level -> text
    pending: list = []  # (article, group) to finish

    def unique(base):
        cand, n = base, 1
        while cand in used:
            n += 1
            cand = f"{base}-dup{n}"
        used.add(cand)
        return cand

    def title_now():
        for lvl in sorted(headings, reverse=True):
            return headings[lvl]
        return ""

    for b in items[start:end]:
        if isinstance(b, Table):
            rows = [["\n".join(norm(p.text) for p in cell if norm(p.text)) for cell in row] for row in b.rows]
            text = "\n".join(" | ".join(r) for r in rows)
            if cur_annex is not None and cur_annex.data_table is None:
                cur_annex.data_table = rows
                continue
            target = cur_group if cur_group is not None else None
            note = Note(id="", type="table", label="Table", text=text, rows=rows)
            if target is None:
                raise NotImplementedError("a table outside any paragraph or attachment")
            target.notes.append(note)
            continue
        text = norm(b.text)
        if not text:
            stats["empty_paragraphs"] += 1
            continue
        if b.outline is not None and not b.number:
            if cur_group is not None:
                pending.append((cur_art, cur_group))
                cur_art = cur_group = None
            m = _ANNEX.match(text)
            if m and b.outline == 0:
                kind = m.group(1).lower()
                title = m.group(2).strip() or text
                cur_annex = AuAnnex(
                    type=kind, roman=None, number="", id=unique(kind), title=title, label=m.group(1).title()
                )
                annexes.append(cur_annex)
                outline.append({"kind": "annex", "id": cur_annex.id, "label": cur_annex.label, "title": title, "ancestry": []})
                headings = {}
                continue
            if b.outline == 0 or not headings:
                headings = {}
            for lvl in [l for l in headings if l >= b.outline]:
                del headings[lvl]
            headings[b.outline] = text
            anc = [headings[l] for l in sorted(headings) if l < b.outline]
            outline.append({
                "kind": "structure", "id": unique(f"heading-{slug(text)}"), "type": "Heading", "number": "",
                "label": text, "title": "", "ancestry": anc, "level": b.outline,
            })
            continue
        if b.number and _TOP.match(b.number) and b.ilvl == 0:
            cur_annex = None if cur_annex is None else cur_annex
            if cur_group is not None:
                pending.append((cur_art, cur_group))
            number = _TOP.match(b.number).group(1)
            art = AuArticle(
                type="paragraph", number=number, id=unique(f"paragraph-{number}"), title=title_now(),
                label=f"paragraph {number}", ancestry=[headings[l] for l in sorted(headings)],
            )
            articles.append(art)
            outline.append({"kind": "article", "id": art.id, "label": art.label, "title": art.title})
            group = Group()
            top = Node(0, "", text)
            group.top, group.stack = [top], [top]
            cur_art, cur_group = art, group
            continue
        if cur_group is None:
            raise NotImplementedError(f"text {text[:50]!r} (style {b.style}) between headings and paragraphs")
        if b.number:
            level = max(1, b.ilvl or 0)
            node = Node(level, _key(b.number), text)
            while len(cur_group.stack) > 1 and cur_group.stack[-1].level >= level:
                cur_group.stack.pop()
            cur_group.stack[-1].children.append(node)
            cur_group.stack.append(node)
        else:
            top = cur_group.top[0]
            top.trailing = (top.trailing + " " + text).strip()

    if cur_group is not None:
        pending.append((cur_art, cur_group))
    used2 = set(used)
    for art, group in pending:
        _finish_article(art, group, used2)
    for entry in outline:
        if "notes" in entry:
            _notes(entry["notes"], entry["id"])
    for annex in annexes:
        for part in annex.parts:
            part.notes = _notes(part.notes, annex.id)
    return Parsed(articles, annexes, outline, preliminary, stats, None, [(a.number, a.title) for a in articles])
