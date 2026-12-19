"""The gate for a parsed Australian document: `check_au_document(docx, data)`.

Returns a list of problems; an empty list means the document passed. It is the
primary verification (there is no LLM QA and no declared provision count in a
.docx, as there is none in Swedish text), and it is deliberately re-derived
from the .docx rather than from the walker's own state.

What it checks

  outline   every ActHead5 provision in the body matches the document's own
            contents entries (TOC5), number and title, in order, and matches the
            served Articles and schedule items in order. (Numbered-paragraph
            standards have no contents page: their paragraph numbers must run
            1..N without gaps instead.)
  text      the body text is compared BOTH WAYS, as ordered word sequences, per
            heading-led group (one group per Part/Division/provision/schedule
            heading): the words the .docx has in that group, in order, must equal
            the words the output serves for it. A dropped subsection, an invented
            sentence, a paragraph moved into the wrong section or reordered fails.
            Notes, Examples, Penalties, tables and forms are typed content and are
            compared as a bag of words per group, because they ride on the unit
            they follow rather than in running order.
  front     the preliminary text equals the .docx front matter, in order.
  numbers   provision numbers are strictly ascending (letters and "1-4" style
            rule numbers included), subsection numbers ascend within a provision,
            sibling points are unique, and ids are unique across the document.
  excluded  what the comparison ignored is counted and must equal what the .docx
            holds: contents entries, Header paragraphs, empty paragraphs, the
            endnotes, the "The Schedules" divider, footnotes (not served).

What a clean run does NOT prove

  * Words are compared as lower-cased letter/digit runs. Punctuation, case,
    quotation marks and the marker characters (the bullet, the brackets round
    "(a)") are not seen: a changed comma or a swapped quote passes.
  * Text inside the exclusions is not checked. The endnotes are served only as
    Amendment provenance, which is checked for shape, not for correctness.
  * A defect that moves words between two adjacent units of the SAME group
    (for instance a sentence from subsection (1) onto subsection (2) of one
    section) keeps the group's word sequence and passes; the per-section
    groups make it at most a within-section error.
  * The comparison is as strong as the independence of the two reads: both
    use sources/au/docx.py for text and numbering.
  * Numbering continuity is ascending order, not "no number missing": the
    Register's own sections skip numbers where a provision was repealed and
    its number retired.
"""

import re
from collections import Counter

from common.invariants import label_duplicates
from sources.au import endnotes
from sources.au.docx import Docx, Para, Table, body_formulas, norm, total_drawings

_NOTE_STYLES = {
    "notetext", "notemargin", "notepara", "Penalty", "FreeForm",
    "noteToPara", "NoteToSubpara", "Note", "TLPnoteright", "TLPNotebullet", "SOTextNote",
    "Tabletext", "Tablea", "Tablei", "TableHeading", "TableHeadi", "Tablei2",
}
_IN_THIS = re.compile(r"^\s*In this [A-Za-z]+(?: [A-Za-z0-9.]+)?\s*:\s*$")
_DIVIDERS = ("The Schedules", "The Schedule")
_LIST_STYLES = {"paragraph", "paragraphsub", "paragraphsubsub", "paragraphsubsubsub", "paragraphsub-sub", "Paragraphsub-sub-sub"}
_WORD = re.compile(r"[^\W_]+")
_NUMBER = re.compile(r"^(\d+(?:[A-Z]{1,6}\d+)?[A-Z]{0,6}(?:[-.]\d+[A-Z]{0,6})*)\s+(.*)$")


def tokens(text: str) -> list[str]:
    return _WORD.findall(norm(text).lower())


# ---- the .docx side ----------------------------------------------------------

def _paras(block):
    if isinstance(block, Para):
        return [block]
    return [p for row in block.rows for cell in row for p in cell]


def _regions(doc: Docx):
    blocks = doc.blocks
    first = next((i for i, b in enumerate(blocks) if isinstance(b, Para) and (b.style or "").startswith("ActHead")), None)
    end = next(
        (i for i, b in enumerate(blocks) if (first is None or i > first) and isinstance(b, Para) and b.style == "ENotesHeading1"),
        len(blocks),
    )
    return first, end


def source_counts(doc: Docx) -> dict:
    """The exclusion counts of the .docx, recomputed from the file."""
    first, end = _regions(doc)
    out = {"toc_paragraphs": 0, "header_paragraphs": 0, "empty_paragraphs": 0, "endnote_paragraphs": 0,
           "divider_paragraphs": 0, "footnotes_not_served": doc.footnote_count,
           "formulas_served": 0, "graphics_omitted": total_drawings(doc)}
    if first is not None:
        # every drawing is either served (alt text -> a formula note) or counted, never silently dropped
        out["formulas_served"] = len(body_formulas(doc.blocks[first:end]))
        out["graphics_omitted"] -= out["formulas_served"]
    if first is None:  # numbered-paragraph standard: no TOC/Header styles, endnotes at ENotesHeading1
        items = list(_flat(doc.blocks))
        end = next((i for i, b in enumerate(items) if isinstance(b, Para) and b.style == "ENotesHeading1"), len(items))
        for b in items[end:]:
            out["endnote_paragraphs"] += len(_paras(b))
        for b in items[:end]:
            if isinstance(b, Para) and not norm(b.text):
                out["empty_paragraphs"] += 1
        return out
    for i, b in enumerate(doc.blocks):
        for p in _paras(b):
            top = isinstance(b, Para)  # only top-level paragraphs are classified; table cells are text
            if i >= end:
                out["endnote_paragraphs"] += 1
            elif not top:
                continue
            elif (p.style or "").startswith("TOC"):
                out["toc_paragraphs"] += 1
            elif p.style == "Header":
                out["header_paragraphs"] += 1
            elif p.style is None and i >= first and norm(p.text) in _DIVIDERS:
                out["divider_paragraphs"] += 1
            elif not norm(p.text) and not p.drawings:
                out["empty_paragraphs"] += 1
    return out


def _flat(blocks):
    """Paragraphs; one-cell boxes dissolved, other tables as single Table blocks."""
    for b in blocks:
        if isinstance(b, Para):
            yield b
        elif all(len(row) == 1 for row in b.rows):
            for row in b.rows:
                yield from row[0]
        else:
            yield b


class _Group:
    def __init__(self, label):
        self.label = label
        self.seq: list[str] = []
        self.notes: Counter = Counter()


def source_groups_opc(doc: Docx):
    first, end = _regions(doc)
    groups: list[_Group] = []
    cur = None
    after_penalty = False
    toc, heads = [], []
    for block in doc.blocks[:first]:
        for p in _paras(block):
            if p.style == "TOC5":
                m = _NUMBER.match(norm(re.sub(r"\t\d+$", "", p.text).replace("\t", "  ")))
                if m:
                    toc.append((m.group(1), m.group(2).strip()))
    preliminary = []
    for block in doc.blocks[:first]:
        for p in _paras(block):
            if (p.style or "").startswith("TOC") or p.style == "Header":
                continue
            preliminary.extend(tokens(p.text))
    for block in doc.blocks[first:end]:
        if isinstance(block, Table):
            for p in _paras(block):
                cur.notes.update(tokens(p.text))
                for alt in p.drawings:
                    cur.notes.update(tokens(alt))
            continue
        style, text = block.style, norm(block.text)
        if style != "Header" and not (style or "").startswith("TOC"):
            for alt in block.drawings:
                cur.notes.update(tokens(alt))  # a displayed formula is a note on the unit it follows
        if style == "Header" or (style or "").startswith("TOC") or not text:
            continue
        if style is None and text in _DIVIDERS:
            continue
        if (style or "").startswith("ActHead"):
            cur = _Group(text)
            groups.append(cur)
            cur.seq.extend(tokens(text))
            if style == "ActHead5":
                m = _NUMBER.match(text)
                if m:
                    heads.append((m.group(1), m.group(2).strip()))
        elif style in _NOTE_STYLES:
            cur.notes.update(tokens(text))
            after_penalty = style == "Penalty"
            continue
        elif after_penalty and style in _LIST_STYLES:
            cur.notes.update(tokens(text))  # the amounts listed under "Penalty:" belong to the penalty note
            continue
        else:
            cur.seq.extend(tokens(text))
        after_penalty = False
    return groups, toc, heads, preliminary


def source_stream_apra(doc: Docx):
    """(sequence of body+front words, bag of data-table words, ordered paragraph numbers)."""
    end = next((i for i, b in enumerate(doc.blocks) if isinstance(b, Para) and b.style == "ENotesHeading1"), len(doc.blocks))
    seq, bag, top = [], Counter(), []
    for b in _flat(doc.blocks[:end]):
        if isinstance(b, Table):
            for p in _paras(b):
                bag.update(tokens(p.text))
        else:
            seq.extend(tokens(b.text))
            if b.number and b.ilvl == 0 and re.fullmatch(r"\d+\.", b.number):
                top.append(b.number.rstrip("."))
    return seq, bag, top


# ---- the output side ---------------------------------------------------------

def _note_tokens(note: dict) -> list[str]:
    if note.get("type") in ("table", "form", "heading", "text"):
        return tokens(note.get("text", ""))
    return tokens(note.get("label", "")) + tokens(note.get("text", ""))


def _walk_children(node: dict, children: list, fam: str, seq: list, notes: Counter):
    """Children in order, with the owner's words printed between two of them right after the child above."""
    between = {}
    for item in node.get("interstitial", []):
        between.setdefault(item["after"], []).append(item["text"])
    for child in children:
        _walk_point(child, fam, seq, notes)
        for text in between.pop(child["id"], []):
            seq.extend(tokens(text))
    if between:
        seq.append(f"<<interstitial text after unknown unit {sorted(between)}>>")  # can never match the source


def _walk_point(node: dict, fam: str, seq: list, notes: Counter):
    seq.extend(tokens(node.get("heading", "")))
    if fam == "opc" and not node.get("term") and node.get("key"):
        seq.extend(tokens(node["key"]))
    seq.extend(tokens(node.get("text", "")))
    _walk_children(node, node.get("sub_points", []), fam, seq, notes)
    seq.extend(tokens(node.get("trailing_text", "")))
    for note in node.get("notes", []):
        _add_note(note, seq, notes)


def _add_note(note: dict, seq: list, notes: Counter):
    if note.get("type") in ("heading", "text"):
        seq.extend(_note_tokens(note))  # a stray SubsectionHead is running text in the source
    else:
        notes.update(_note_tokens(note))


def _walk_paragraph(par: dict, fam: str, seq: list, notes: Counter):
    seq.extend(tokens(par.get("heading", "")))
    if fam == "opc" and par.get("number"):
        seq.extend(tokens(par["number"]))
    seq.extend(tokens(par.get("text", "")))
    _walk_children(par, par.get("points", []), fam, seq, notes)
    seq.extend(tokens(par.get("trailing_text", "")))
    for note in par.get("notes", []):
        _add_note(note, seq, notes)


def _article_group(article: dict, fam: str) -> _Group:
    g = _Group(article.get("label", ""))
    if fam == "opc":
        g.seq.extend(tokens(article["number"]) + tokens(article["title"]))
    for par in article.get("paragraphs", []):
        _walk_paragraph(par, fam, g.seq, g.notes)
    for note in article.get("notes", []):
        _add_note(note, g.seq, g.notes)
    return g


def _part_body(part: dict, g: _Group, fam: str):
    for item in part.get("items", []):
        _walk_point(item, fam, g.seq, g.notes)
    g.seq.extend(tokens(part.get("trailing_text", "")))
    for note in part.get("notes", []):
        _add_note(note, g.seq, g.notes)


def output_groups(data: dict, served: dict | None = None) -> list[_Group]:
    """`served` maps unit id -> text of what the gateway adapter serves; a body heading is read from it, not from `outline`."""
    fam = data["document"]["family"]
    articles = {a["id"]: a for a in data["articles"]}
    annexes = {a["id"]: a for a in data["annexes"]}
    parts = {p["id"]: p for a in data["annexes"] for p in a["parts"] if p.get("id")}
    groups: list[_Group] = []
    current_annex = None
    consumed = {}  # annex id -> index into its parts
    for entry in data["outline"]:
        kind = entry["kind"]
        if kind == "structure":
            g = _Group(entry["label"])
            if current_annex is None:
                if served is None:
                    g.seq.extend(tokens(entry.get("label", "")) + tokens(entry.get("title", "")))
                else:
                    g.seq.extend(tokens(served.get(entry["id"], "")))  # a heading the adapter does not serve is missing
            else:
                # inside a schedule the heading is read from the part that serves it, not from `outline`
                i = consumed[current_annex["id"]]
                if i < len(current_annex["parts"]) and not current_annex["parts"][i].get("heading"):
                    g.seq.extend(tokens(current_annex["parts"][i].get("title") or ""))
            for note in entry.get("notes", []):
                if served is not None and current_annex is None:
                    note = {**note, "text": served.get(note["id"], ""), "label": ""} if note.get("type") in ("heading", "text") else note
                _add_note(note, g.seq, g.notes)
            if current_annex is not None:
                _unnamed_parts(current_annex, consumed, parts, g, fam)
            groups.append(g)
        elif kind == "annex":
            current_annex = annexes[entry["id"]]
            consumed[current_annex["id"]] = 0
            g = _Group(entry["label"])
            g.seq.extend(tokens(current_annex["label"]) + tokens(current_annex["title"]))
            for note in current_annex.get("notes", []):
                _add_note(note, g.seq, g.notes)
            for row in current_annex.get("data_table") or []:
                for cell in row:
                    g.notes.update(tokens(cell))
            _unnamed_parts(current_annex, consumed, parts, g, fam)
            groups.append(g)
        elif kind == "article":
            groups.append(_article_group(articles[entry["id"]], fam))
        elif kind == "annex_part":
            part = parts[entry["id"]]
            annex = annexes[entry["annex"]]
            consumed[annex["id"]] = annex["parts"].index(part) + 1
            g = _Group(entry["label"])
            g.seq.extend(tokens(part.get("heading", "")))
            _part_body(part, g, fam)
            groups.append(g)
    return groups


def _unnamed_parts(annex, consumed, parts, g, fam):
    """Unnamed parts directly after the current position belong to the heading just emitted."""
    named = {p["id"] for p in annex["parts"] if p.get("heading")}
    i = consumed[annex["id"]]
    if i < len(annex["parts"]) and annex["parts"][i]["id"] not in named:
        _part_body(annex["parts"][i], g, fam)  # each heading opens exactly one unnamed part
        i += 1
    consumed[annex["id"]] = i


# ---- checks ------------------------------------------------------------------

def _num_key(number: str):
    """Numeric skeleton of 5, 5A, 5AB, 1-4, 12-1A: a tuple of ints. Letters are ignored.

    Commonwealth drafting numbers an insertion before 9A as 9AA, 9AB, so a letter
    suffix does not sort alphabetically; only the numeric part is checked for
    order, and the full number is checked for uniqueness.
    """
    if not re.fullmatch(r"\d+(?:[A-Z]{1,6}\d+)?[A-Z]{0,6}(?:[-.]\d+[A-Z]{0,6})*", number):
        return None
    if "." in number:
        # Corporations Regulations style: 2.1.01, 2C.1.01 (Part letter sorts after the bare Part)
        head, *rest = re.split(r"[-.]", number)
        m = re.match(r"(\d+)([A-Z]*)(\d*)$", head)
        return (int(m.group(1)), m.group(2), *(int(x) for x in re.findall(r"\d+", ".".join(rest))))
    return tuple(int(x) for x in re.findall(r"\d+", number))


def _ascending(label: str, numbers: list[str]) -> list[str]:
    problems, prev = [], None
    for n, c in Counter(numbers).items():
        if c > 1:
            problems.append(f"{label}: number {n!r} appears {c} times")
    for n in numbers:
        key = _num_key(n)
        if key is None:
            problems.append(f"{label}: number {n!r} is not a recognised provision number")
            continue
        if prev is not None and key < prev[1]:
            problems.append(f"{label}: {n!r} follows {prev[0]!r} (numbers must not go backwards)")
        prev = (n, key)
    return problems


def _first_diff(a: list[str], b: list[str]) -> str:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            lo = max(0, i - 4)
            return f"at word {i}: source ...{' '.join(a[lo:i + 4])}... vs output ...{' '.join(b[lo:i + 4])}..."
    return f"lengths differ: source {len(a)} words, output {len(b)}"


def _all_ids(tree):
    if isinstance(tree, dict):
        found = [tree["id"]] if isinstance(tree.get("id"), str) and tree["id"] else []
        for v in tree.values():
            found += _all_ids(v)
        return found
    if isinstance(tree, list):
        return [i for v in tree for i in _all_ids(v)]
    return []


def _strings(node, path="document"):
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k != "document":
                yield from _strings(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _strings(v, f"{path}[{i}]")


def _label_units(data: dict):
    """Every served unit of an AU document as a `common.invariants.label_duplicates` unit (plus where, kind)."""
    def unit(node, parent, where):
        return {"id": node["id"], "label": node.get("label", ""), "parent": parent, "where": where,
                "numbered": bool(node.get("key") or node.get("number")) or bool(node.get("term")),
                "has_text": bool(node.get("text")), "kind": node.get("kind", ""), "term": bool(node.get("term"))}

    def below(node, where):
        for child in node.get("points", []) + node.get("sub_points", []):
            yield unit(child, node["id"], where)
            yield from below(child, where)

    for article in data["articles"]:
        yield unit(article, None, "article")
        for paragraph in article["paragraphs"]:
            yield unit(paragraph, article["id"], "article")
            yield from below(paragraph, "article")
    for annex in data["annexes"]:
        yield unit(annex, None, "annex")
        for part in annex["parts"]:
            part_id = part.get("id") or annex["id"]
            yield {"id": part_id + "#part" if part_id == annex["id"] else part_id, "label": part.get("label", ""),
                   "parent": annex["id"], "where": "annex", "numbered": bool(part.get("number")), "has_text": False,
                   "kind": part.get("kind", ""), "term": False}
            for item in part["items"]:
                yield unit(item, part_id, "annex")
                yield from below(item, "annex")


def duplicate_label_report(data: dict) -> dict:
    """{category: [(label, [ids])]} for the served labels that more than one unit carries, after the
    `label_duplicates` allowances (a container and its own unnumbered words; split containers).

    ``amending_item``: inside an amending schedule part ("Schedule 10BA, Part 3, item 3.12"): the parser labels every
    unit by its item, so a repeat there is a bug (gate failure). The rest are source layouts that print no number
    to cite by, kept visible rather than invented:
    ``unnumbered_text`` (unnumbered lines of a schedule, form or table), ``repeated_lettering`` (a schedule's own
    lettered lists restarting under one part), ``outline_or_guide`` (a simplified outline or guide repeating its
    unnumbered paragraphs), ``repeated_definition`` (one defined term defined again under the same provision),
    ``other`` (a source that repeats a number, e.g. rule 9-4(3)(f) printed twice)."""
    units = list(_label_units(data))
    by_id = {u["id"]: u for u in units}
    report: dict = {}
    for label, ids in label_duplicates(units):
        members = [by_id[i] for i in ids]
        if ", item " in label and all(m["where"] == "annex" for m in members):
            cat = "amending_item"
        elif any(m["kind"] in ("simplified_outline", "guide") for m in members):
            cat = "outline_or_guide"
        elif any(m["term"] for m in members):
            cat = "repeated_definition"
        elif all(m["where"] == "annex" for m in members):
            cat = "repeated_lettering" if any(m["numbered"] for m in members) else "unnumbered_text"
        else:
            cat = "other"
        report.setdefault(cat, []).append((label, ids))
    return report


def check_au_document(doc: Docx, data: dict, volumes: list | None = None) -> list[str]:
    """`doc` is the (merged) document; `volumes` the individual volume Docx objects, if there are several."""
    problems: list[str] = []
    if volumes is not None:
        from sources.au.volumes import check_volumes

        problems += check_volumes(volumes, data)
    meta = data["document"]
    fam = meta["family"]

    # ids
    ids = _all_ids([data["articles"], data["annexes"]])
    for dup, n in Counter(ids).items():
        if n > 1:
            problems.append(f"id {dup!r} is used {n} times")
    structure_ids = [e["id"] for e in data["outline"] if e["kind"] in ("structure", "annex")]
    for dup, n in Counter(structure_ids).items():
        if n > 1:
            problems.append(f"outline id {dup!r} is used {n} times")

    # labels are citations: an amending item's units are told apart by item (see duplicate_label_report)
    for label, shared in duplicate_label_report(data).get("amending_item", [])[:5]:
        problems.append(f"labels: {len(shared)} units cannot be told apart by the label {label!r} ({shared[:3]})")

    # outline <-> tree
    tree_ids = [a["id"] for a in data["articles"]] + [p["id"] for a in data["annexes"] for p in a["parts"] if p.get("heading")]
    outline_ids = [e["id"] for e in data["outline"] if e["kind"] in ("article", "annex_part")]
    if sorted(tree_ids) != sorted(outline_ids):
        problems.append("outline: the provisions in `outline` are not the provisions served")
    outline_articles = [e["id"] for e in data["outline"] if e["kind"] == "article"]
    if outline_articles != [a["id"] for a in data["articles"]]:
        problems.append("outline: articles are not in the order they are served")
    outline_annexes = [e["id"] for e in data["outline"] if e["kind"] == "annex"]
    if outline_annexes != [a["id"] for a in data["annexes"]]:
        problems.append("outline: annexes are not in the order they are served")

    # no private-use glyph (a Symbol/Webdings code point) may reach served text
    for where, value in _strings(data):
        if any("\ue000" <= ch <= "\uf8ff" for ch in value):
            problems.append(f"text: a private-use character in {where}: {value[:40]!r}")
            break

    # exclusions
    expected = source_counts(doc)
    if meta["exclusions"] != expected:
        problems.append(f"exclusions: recorded {meta['exclusions']} but the .docx holds {expected}")

    try:
        from gateway.adapters.au import provisions_of  # the gate reads body headings from what is SERVED

        served = {u["id"]: u["text"] for u in provisions_of(data, meta.get("slug", ""))}
        groups = output_groups(data, served)
    except (KeyError, ValueError, IndexError) as error:
        problems.append(f"outline: the outline names a unit the document does not serve ({error!r})")
        return problems
    if fam == "opc":
        src, toc, heads, prelim = source_groups_opc(doc)
        if not toc:
            problems.append("outline: the .docx has no contents (TOC5) entries to check against")
        elif toc != heads:
            n = next((i for i, (a, b) in enumerate(zip(toc, heads)) if a != b), min(len(toc), len(heads)))
            problems.append(
                f"outline: contents entries and body headings differ at #{n} "
                f"(contents {toc[n] if n < len(toc) else None}, body {heads[n] if n < len(heads) else None}); "
                f"{len(toc)} vs {len(heads)}"
            )
        served = [(a["number"], a["title"]) for a in data["articles"]] + [
            (p["number"], p["title"]) for a in data["annexes"] for p in a["parts"] if p.get("heading")
        ]
        if sorted(served) != sorted(heads):
            problems.append(f"outline: served provisions ({len(served)}) are not the body's ({len(heads)}) headings")
        out_order = [(a["number"], a["title"]) for e in data["outline"] for a in
                     ([x for x in data["articles"] if x["id"] == e["id"]] if e["kind"] == "article" else
                      [p for an in data["annexes"] for p in an["parts"] if p.get("id") == e["id"]] if e["kind"] == "annex_part" else [])]
        if out_order != heads:
            problems.append("outline: served provisions are not in the body's order")
        if prelim != [t for p in data["preliminary"] for t in tokens(p)]:
            problems.append("front matter: the preliminary text differs from the .docx front matter")
        if len(src) != len(groups):
            problems.append(f"text: {len(src)} heading groups in the .docx but {len(groups)} in the output")
        else:
            for s, o in zip(src, groups):
                if s.seq != o.seq:
                    problems.append(f"text: {o.label or s.label}: {_first_diff(s.seq, o.seq)}")
                if s.notes != o.notes:
                    lost = s.notes - o.notes
                    extra = o.notes - s.notes
                    problems.append(
                        f"notes: {o.label or s.label}: missing {sorted(lost.elements())[:8]} extra {sorted(extra.elements())[:8]}"
                    )
        # numbering continuity is an advisory (see advisories()): the served order is already
        # proved equal to the body's own heading order above, so a repeated or backwards number
        # is the source's, not the walker's
    else:
        seq, bag, top = source_stream_apra(doc)
        out_seq = [t for p in data["preliminary"] for t in tokens(p)]
        out_bag: Counter = Counter()
        for g in groups:
            out_seq.extend(g.seq)
            out_bag.update(g.notes)
        if seq != out_seq:
            problems.append(f"text: {_first_diff(seq, out_seq)}")
        if bag != out_bag:
            problems.append(f"notes: tables differ: missing {sorted((bag - out_bag).elements())[:8]} extra {sorted((out_bag - bag).elements())[:8]}")
        numbers = [a["number"] for a in data["articles"]]
        if numbers != top:
            problems.append("numbers: served paragraph numbers differ from the .docx's list numbering")
        if numbers != [str(i) for i in range(1, len(numbers) + 1)]:
            problems.append("numbers: paragraph numbers do not run 1..N without a gap")

    problems += check_definitions(data)
    problems += check_subsection_labels(data)
    for article in data["articles"]:
        for amendment in article.get("amendments", []):
            if not amendment.get("ref") or not amendment.get("note"):
                problems.append(f"{article['label']}: an amendment has no ref or note")
            elif article["number"] not in endnotes.key_numbers(amendment["note"].split(":", 1)[0]):
                # an amendment attached by a looser match (a shorter-lettered neighbour, a guide pseudo-section)
                problems.append(f"{article['label']}: amendment {amendment['note'][:40]!r} is another provision's")
    return problems


def _site_tokens(node: dict) -> list[str]:
    """Every word of one definition site as the tree holds it: text, each sub-point (its key, then its own words),
    the words printed between two sub-points, then the closing words. Notes and headings are not definition text."""
    seq = tokens(node.get("text", ""))
    between = {}
    for item in node.get("interstitial", []):
        between.setdefault(item["after"], []).append(item["text"])
    for sub in node.get("sub_points", []):
        if sub.get("key"):
            seq.extend(tokens(sub["key"]))
        seq.extend(_site_tokens(sub))
        for text in between.pop(sub["id"], []):
            seq.extend(tokens(text))
    if between:
        seq.append(f"<<interstitial text after unknown unit {sorted(between)}>>")
    seq.extend(tokens(node.get("trailing_text", "")))
    return seq


def _definition_sites(data: dict):
    def walk(points):
        for p in points:
            if p.get("term"):
                yield p
            yield from walk(p.get("sub_points", []))

    for a in data["articles"]:
        for par in a["paragraphs"]:
            yield from walk(par.get("points", []))
    for an in data["annexes"]:
        for part in an["parts"]:
            yield from walk(part["items"])


def check_definitions(data: dict) -> list[str]:
    """Every Definition site is served as exactly one glossary entry, and the entry holds ALL the words of its site.

    `define` flattens a site (lead-in, numbered paragraphs, the unnumbered words printed between them, closing
    words); a dropped run such as "but does not include the following:" turns an exclusion list into an inclusion
    list without changing a single word of the body, so the body gate cannot see it.
    """
    problems = []
    sites = {p["id"]: p for p in _definition_sites(data)}
    entries = {}
    for d in data.get("definitions", []):
        if d["citation_id"] in entries:
            problems.append(f"definitions: {d['citation_id']} is served twice")
        entries[d["citation_id"]] = d
    for missing in sorted(set(sites) - set(entries))[:5]:
        problems.append(f"definitions: the definition site {missing} has no glossary entry")
    for extra in sorted(set(entries) - set(sites))[:5]:
        problems.append(f"definitions: glossary entry {extra} names no definition site")
    for cid, entry in entries.items():
        site = sites.get(cid)
        if site is not None and tokens(entry["text"]) != _site_tokens(site):
            problems.append(f"definitions: {cid}: the glossary text differs from its definition site: "
                            f"{_first_diff(_site_tokens(site), tokens(entry['text']))}")
    return problems


def check_subsection_labels(data: dict) -> list[str]:
    """No operative subsection is lettered ("section 675(c)") in a provision whose other subsections are numbered.

    That is a paragraph (c) that lost its list level (an unstyled paragraph in the source), cited as a
    subsection of a section that has none: the word order is unchanged, so the body gate cannot see it.
    """
    problems = []
    for article in data["articles"]:
        pars = [p for p in article["paragraphs"] if p.get("kind", "operative") == "operative"]
        numbered = any(p.get("number", "")[:1].isdigit() for p in pars)
        for p in pars:
            if numbered and p.get("number", "").isalpha():
                problems.append(f"{article['label']}: {p['label']} is a lettered subsection among numbered ones "
                                f"(a list paragraph that lost its level)")
        for p in article["paragraphs"]:
            if p.get("kind") == "text" and re.match(r"^\(\w+\)\s", p.get("text", "")):
                problems.append(f"{article['label']}: an unnumbered text paragraph starts with the list marker "
                                f"{p['text'][:12]!r} (a list paragraph that lost its style)")
    return problems


def advisories(data: dict) -> list[str]:
    """Quirks of the SOURCE the walker faithfully kept: repeated or out-of-order sub-numbers.

    Not failures: the Register's own text sometimes prints "(f)" twice or "(iii)" then
    "(vi)" (the Rules 2025 do, in rule 9-4). They are reported, never repaired.
    """
    out = []
    if data["document"]["family"] == "opc":
        out += _ascending("provisions", [a["number"] for a in data["articles"]])
        for annex in data["annexes"]:
            out += _ascending(annex["label"], [p["number"] for p in annex["parts"] if p.get("heading")])
    for article in data["articles"]:
        out += _sibling_checks(article["label"], article["paragraphs"])
        for p in article["paragraphs"]:
            if _IN_THIS.match(p.get("text", "")) and not any(q.get("term") for q in p.get("points", [])):
                out.append(f"{p['label']}: the lead-in \"{p['text']}\" has no definition under it (a definition printed "
                           "without the Definition style would be missing from the glossary)")
    for annex in data["annexes"]:
        for part in annex["parts"]:
            out += _point_uniqueness(part["label"], part["items"])
    for category, found in sorted(duplicate_label_report(data).items()):
        out.append(f"labels: {len(found)} labels shared by {sum(len(i) for _l, i in found)} units that cannot be "
                   f"cited apart ({category}; first: {found[0][0]!r})")
    return out


def _point_uniqueness(label, points) -> list[str]:
    keys = [p["key"] for p in points if p.get("key") and not p.get("term")]
    out = [f"{label}: sibling point ({k}) appears {n} times" for k, n in Counter(keys).items() if n > 1]
    for p in points:
        out += _point_uniqueness(f"{label}({p.get('key') or p.get('term', '')})", p.get("sub_points", []))
    return out


def _sibling_checks(label, paragraphs) -> list[str]:
    out = []
    numbers = [p["number"] for p in paragraphs if p.get("number")]
    for k, n in Counter(numbers).items():
        if n > 1:
            out.append(f"{label}: subsection ({k}) appears {n} times")
    keys = [_num_key(n) for n in numbers]
    prev = None
    for n, key in zip(numbers, keys):
        if key is not None and prev is not None and key < prev[1]:
            out.append(f"{label}: subsection ({n}) follows ({prev[0]}), which is later")
        if key is not None:
            prev = (n, key)
    for p in paragraphs:
        out += _point_uniqueness(p["label"], p.get("points", []))
    return out
