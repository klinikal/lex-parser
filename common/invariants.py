"""Mechanical completeness checks shared by every source, and the gate for
narrative guidance PDFs (`check_guidance_document`).

Each legislation source keeps its own gate in `sources/<name>/invariants.py`
(`check_uk_document`, `check_se_document`, `check_ca_document`,
`check_nl_document`, `check_ie_document`, `check_au_document`); read the
module docstring there, and the source README, for what that gate does and
does not prove. This module imports nothing from `sources/`: the old names
(`common.invariants.check_uk_document` and so on) still resolve, loaded on
first use by `__getattr__` below.

Returns a list of human-readable problems rather than raising, so a caller
can report every failure at once instead of one per run.
"""

import json
import re
from pathlib import Path
from bisect import bisect_right
from collections import Counter

from common.narrative_pdf import tidy
from common.narrative import (
    SPACED_DASH, _slug, join_pieces, next_suffix, point_label, restart_ns, restart_prefix, sequence, split, successor,
)

from sources.ca.definitions import inline_terms, is_repealed_text


_WHITESPACE_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


# --- Sweden -----------------------------------------------------------------
#
# sources/se maps a THIRD PARTY's tree (lagen.nu) onto the schema, and the
# gateway adapter flattens that again. That two-step gap can hide silent
# content loss — text present in the source,
# absent from what `get`/`search` serve, with every count still reconciling —
# and verify_pdf.py cannot see it: it checks lagen.nu's artifact, not our
# mapping of it. This check closes the gap at the only place it can be
# closed: source tree in, served units out.

# lagen.nu's own editorial notes ("Har upphävts genom ..."), not the
# instrument's text. Excluded by name so the exclusion is visible, not by a
# type filter buried in a walker — that is how the first loss hid.
SE_UNCHECKED_TYPES = frozenset({"redaktionell"})


# Documents that still serve the same provision label twice outside the one
# legitimate case (a pending-amendment twin, carrying `in_force_from`/`ceases`).
# Each is a lagen.nu misparse that is NOT a list-item fragment (those are
# folded by sources/se/artifact.py, issue #23). The JSON file pins, per
# document, each duplicated label and how many times it is served; any new
# label, or a higher count, fails. Shrink it as they are fixed.
SE_KNOWN_DUPLICATE_LABELS = json.loads(
    (Path(__file__).with_name("se_known_duplicate_labels.json")).read_text(encoding="utf-8")
)


def check_se_document(artifact, units) -> list[str]:
    """Every text-bearing node in the lagen.nu tree must appear in what the
    gateway serves for the document. Containment, not counts: the second
    loss was 1M characters that existed in the export under a key the
    adapter never read, which any count of the export would have passed.

    `units` is `gateway.adapters.se.provisions(document_id)`. Empty == proved,
    within what this looks for: it cannot see reordering or duplication of
    text, and `grafik` nodes (no text) are counted by the mapper, not here.

    It also requires every served id to be unique and built from something:
    provisions with no source id once gave their children ids such as
    `NoneS1`, shared by every such unit in the document (issue #19), so an id
    lookup could return the wrong provision while every text check passed.
    """
    from sources.se.nodes import iter_nodes, node_text

    served = _clean(
        " ".join(
            str(u.get(key) or "") for u in (units or []) for key in ("text", "label", "title")
        )
    )
    problems = []
    id_counts = Counter(str(u.get("id")) for u in units or [])
    for unit_id, count in id_counts.items():
        if unit_id == "" or "None" in unit_id:
            problems.append(f"id {unit_id!r} is built from a missing source id")
        if count > 1:
            problems.append(f"id {unit_id!r} is shared by {count} units")
    # One label, one provision. A repeat is a misparse that serves a fragment
    # as a provision of its own (issue #23: list items read as a new paragraf).
    # A pending-amendment twin legitimately repeats its label and carries the
    # date that tells the two apart, so units with a date are exempt.
    for u in units or []:
        # A repealed stub is cited by its printed number; a list position
        # standing in for it (number "353" on "13 kap.") is not that number.
        if u.get("type") == "upphavd" and str(u.get("number") or "") not in str(u.get("label") or ""):
            problems.append(f"repealed stub {u.get('label')!r} has number {u.get('number')!r}")
        for key in ("label", "number"):
            if "None" in str(u.get(key) or ""):
                problems.append(f"{key} {u.get(key)!r} is built from a missing source value")
                break
    label_counts = Counter(
        u.get("label")
        for u in units or []
        if u.get("type") == "paragraf" and not u.get("in_force_from") and not u.get("ceases")
    )
    repeated = {label: n for label, n in label_counts.items() if n > 1}
    document_id = (artifact.get("uri") or "").replace("https://lagen.nu/", "")
    known = SE_KNOWN_DUPLICATE_LABELS.get(document_id, {})
    unknown = {label: n for label, n in repeated.items() if n > known.get(label, 0)}
    if unknown:
        problems.append(
            f"{len(unknown)} provision labels are served more often than the known "
            f"duplicates allow (or are new): {dict(sorted(unknown.items())[:5])}"
        )
    # Transitional provisions ride on `amendments`, not `structure` — a walk
    # of the tree alone would never notice them dropped.
    roots = [artifact.get("structure") or []]
    roots.extend(a.get("content") or [] for a in artifact.get("amendments") or [])
    for node, _page in iter_nodes(roots):
        if node.get("type") in SE_UNCHECKED_TYPES:
            continue
        text = _clean(node_text(node))
        if text and text not in served:
            problems.append(
                f"unserved {node.get('type')!r} text (id={node.get('id')}, "
                f"{len(text)} chars): {text[:80]!r}"
            )
    if not units and problems:
        problems.insert(0, "document serves NO units at all")
    return problems


# --- Canada (Justice Canada LIMS XML) -------------------------------------
#
# Canadian Acts and regulations carry no declared provision count, but they do
# carry a clean node tree, so the check is containment in both directions per
# node, and ORDER-SENSITIVE: the word SEQUENCE a source node owns (its labels,
# marginal note, <Text>, continued text, historical note, footnote and formula
# text, NOT its child nodes') must equal the word sequence of the served node
# that came from it, and the served nodes must come in the source's document
# order (the per-node records are compared position by position). A dropped
# span, an injected span, a span moved to another node, two words swapped inside
# one node, a word replaced by a sibling's word and two reordered subsections
# each change a record. Schedules are compared node by node too: per part title,
# per part trailing text, per part amendment note, then one record per item,
# provision, nested point and table row, in document order; and every CALS
# table's cells must appear in the structured `tables` of the part, row by row,
# cell by cell, in order, with every spanning cell recorded. Quoted text of an
# amending bill (<AmendedText>, <SectionPiece>) is compared as one ordered
# record. Exclusions, by name: <Identification> (carried as document metadata;
# only the titles and the reader's note are compared), <RecentAmendments>
# (counted against document.recent_amendments) and the
# BillHistory/Chapter/ConsolidationDate metadata. What it still cannot see: a
# node moved to a different PARENT while keeping the same position in document
# order (nesting level is not compared: the parser lifts <Definition>s and
# lead <Text> out to sibling paragraphs, so depth differs from the source by
# design); the position of words inside one quoted block relative to that block's
# own children; and a substitution that the source itself repeats at the same
# place in a node of identical text (identical siblings are indistinguishable).

_CA_NODE_TAGS = frozenset(
    {"Section", "Subsection", "Paragraph", "Subparagraph", "Clause", "Subclause", "Definition", "Item", "Provision",
     "Heading"}
)
# Quoted text of an amending bill: one ordered record, never split into nodes.
_CA_QUOTED_TAGS = frozenset({"AmendedText", "SectionPiece"})
_CA_WORD = re.compile(r"\w+")
_CA_SCHEDULE_WORD = re.compile(r"^\s*schedule\b", re.I)


def _ca_tokens(*texts) -> tuple:
    """The words of the texts, in order (case-folded, punctuation dropped)."""
    return tuple(w for t in texts if t for w in _CA_WORD.findall(t.lower()))


_CA_INLINE = frozenset(
    {"XRefExternal", "XRefInternal", "DefinedTermEn", "DefinedTermFr", "DefinitionRef", "DefinitionEnOnly",
     "Language", "Emphasis", "Repealed", "FootnoteRef"}
)


def _ca_blocks(element, drop_schedule_word=False, in_heading=False) -> list:
    """The element's text as blocks: a node whose children are all inline markup is one block,
    joined with no separator (the source's own spacing), anything else is split into its children."""
    if drop_schedule_word and element.tag == "Label" and in_heading:
        return [_CA_SCHEDULE_WORD.sub("", "".join(element.itertext()))]
    if all(c.tag in _CA_INLINE for c in element):
        return ["".join(element.itertext())]
    out = [element.text or ""]
    heading = in_heading or element.tag == "ScheduleFormHeading"
    for child in element:
        out += _ca_blocks(child, drop_schedule_word, heading)
        out.append(child.tail or "")
    return out


def _ca_source_text(element, drop_schedule_word=False) -> str:
    return " ".join(_ca_blocks(element, drop_schedule_word))


_CA_LIST_LEVELS = frozenset({"Paragraph", "Subparagraph", "Clause", "Subclause", "List"})


def _ca_interrupting(node) -> list:
    """The <Continued...> children printed BETWEEN two list items of the node ("together with"): the
    parser serves each as its own `interstitial` entry, after the item above it, not in `trailing_text`."""
    kids = list(node)
    return [
        c for n, c in enumerate(kids)
        if c.tag.startswith("Continued")
        and any(k.tag in _CA_LIST_LEVELS for k in kids[:n]) and any(k.tag in _CA_LIST_LEVELS for k in kids[n + 1:])
    ]


def _ca_own_words(node) -> tuple:
    """The words a source node owns: everything but its child nodes, quoted blocks, lists of items and
    the continued text that interrupts its list (a record of its own, in its place)."""
    interrupting = _ca_interrupting(node)
    kids = [c for c in node if c.tag not in _CA_NODE_TAGS and c.tag not in _CA_QUOTED_TAGS and c.tag != "List"
            and c not in interrupting]
    # Slot order, as served: label, marginal note (the source prints them in either order), the body in
    # document order, historical notes last.
    rank = {"Label": 0, "MarginalNote": 1, "HistoricalNote": 3}
    kids.sort(key=lambda c: rank.get(c.tag, 2))  # stable: the body keeps document order
    return _ca_tokens(*[_ca_source_text(c) for c in kids])


def _ca_quoted_words(node) -> tuple:
    """A quoted block as ONE ordered record: each node's own words, then its children's, depth first."""
    words = list(_ca_own_words(node))
    interrupting = _ca_interrupting(node)
    for child in node:
        if child.tag in _CA_NODE_TAGS or child.tag in _CA_QUOTED_TAGS:
            words += _ca_quoted_words(child)
        elif child.tag == "List":
            for item in child:
                words += _ca_quoted_words(item)
        elif child in interrupting:
            words += _ca_tokens(_ca_source_text(child))
    return tuple(words)


def _ca_node_records(node, records):
    """One record per node (a quoted block is one record), in document order."""
    if node.tag in _CA_QUOTED_TAGS:
        records.append(_ca_quoted_words(node))
        return records
    records.append(_ca_own_words(node))
    interrupting = _ca_interrupting(node)
    for child in node:
        if child.tag in _CA_NODE_TAGS or child.tag in _CA_QUOTED_TAGS:
            _ca_node_records(child, records)
        elif child.tag == "List":
            for item in child:
                _ca_node_records(item, records)
        elif child in interrupting:  # its own record, between the items it was printed between
            records.append(_ca_tokens(_ca_source_text(child)))
    return records


def _ca_source_records(section):
    """Per-node records for one Body <Section>, in document order."""
    return _ca_node_records(section, [])


def _ca_point_words(point) -> list:
    words = [point.get("key"), point.get("title"), point.get("text"), point.get("trailing_text")]
    words += [a.get("note") for a in point.get("amendments", [])]
    return words


def _ca_all_words(point) -> list:
    """A point and everything under it: each node's own words, then its children's, depth first."""
    out = _ca_point_words(point)
    between = _ca_between(point)
    for sub in point.get("sub_points", []):
        out += _ca_all_words(sub)
        out += between.get(sub["id"], [])
    return out


def _ca_between(node) -> dict:
    """The node's `interstitial` text, by the id of the sub-point it follows."""
    found = {}
    for item in node.get("interstitial", []):
        found.setdefault(item["after"], []).append(item["text"])
    return found


def _ca_served_points(points, records, between=None):
    """One record per served point, depth first; the owner's interstitial text is its own record, after
    the point it follows (`between`: point id -> texts)."""
    between = between or {}
    for point in points:
        if point.get("quoted"):
            records.append(_ca_tokens(*_ca_all_words(point)))
        else:
            records.append(_ca_tokens(*_ca_point_words(point)))
            _ca_served_points(point.get("sub_points", []), records, _ca_between(point))
        records += [_ca_tokens(t) for t in between.get(point["id"], [])]


def _ca_served_records(article):
    records = []
    leads = [
        p for p in article["paragraphs"]
        if not p.get("number") and p["id"].startswith(article["id"] + "-text")
    ]
    own = [(article.get("footnote_marker") or "") + (article.get("number") or ""), article.get("title")]
    for lead in leads:
        own += [lead.get("text"), lead.get("trailing_text")]
        own += [a.get("note") for a in lead.get("amendments", [])]
    own += [article.get("trailing_text")] + [a.get("note") for a in article.get("amendments", [])]
    records.append(_ca_tokens(*own))
    for paragraph in article["paragraphs"]:
        if paragraph not in leads:
            words = [paragraph.get("number"), paragraph.get("title"), paragraph.get("text"),
                     paragraph.get("trailing_text")]
            words += [a.get("note") for a in paragraph.get("amendments", [])]
            records.append(_ca_tokens(*words))
        _ca_served_points(paragraph.get("points", []), records, _ca_between(paragraph))
    return records


def _ca_heading_words(heading) -> tuple:
    return _ca_tokens(*[_ca_source_text(c) for c in heading if c.tag != "HistoricalNote"])


def _ca_notes(element) -> tuple:
    return _ca_tokens(*[_ca_source_text(n) for n in element if n.tag == "HistoricalNote"])


def _ca_source_schedule(schedule):
    """Labelled records of a source <Schedule>: its heading, then per part its title, trailing text and
    amendment notes, then one record per item/provision/nested point/table row, in document order."""
    head = next((c for c in schedule if c.tag == "ScheduleFormHeading"), None)
    records = []
    if head is not None:
        words = [" ".join(_ca_blocks(c, True, True)) for c in head if c.tag in ("Label", "TitleText")]
        records.append(("heading", _ca_tokens(*words)))
    parts = [{"title": (), "trailing": [], "amend": (), "items": []}]
    if head is not None:
        parts[0]["trailing"] += [_ca_source_text(c) for c in head if c.tag == "OriginatingRef"]

    def new_part(heading):
        parts.append({"title": _ca_heading_words(heading) if heading is not None else (), "trailing": [],
                      "amend": _ca_notes(heading) if heading is not None else (), "items": []})
        return parts[-1]

    cur = parts[0]
    for child in schedule:
        tag = child.tag
        if tag == "Heading":
            cur = new_part(child)
        elif tag == "List":
            for item in child:
                _ca_node_records(item, cur["items"])
        elif tag == "Provision":
            _ca_node_records(child, cur["items"])
        elif tag == "TableGroup":
            for sub in child:
                # a table's Caption, title and Footnote are checked against that table's own record
                # (_ca_check_tables), not folded into the part's trailing text
                if sub.tag == "table":
                    for t in sub:
                        if t.tag == "tgroup":
                            for rows in t:
                                for row in (rows if rows.tag in ("thead", "tbody") else []):
                                    cur["items"].append(_ca_tokens(*[_ca_source_text(e) for e in row]))
        elif tag == "Repealed":
            cur["trailing"].append(_ca_source_text(child))
        elif tag in ("BillPiece", "RegulationPiece"):
            for related in child:
                heading = next((c for c in related if c.tag == "Heading"), None)
                cur = new_part(heading)
                for sub in related:
                    if sub.tag == "Section":
                        _ca_node_records(sub, cur["items"])
    parts[0]["amend"] = _ca_notes(schedule)
    for n, part in enumerate(parts):
        records.append((f"part {n} title", part["title"]))
        records.append((f"part {n} trailing text", _ca_tokens(*part["trailing"])))
        records.append((f"part {n} amendment notes", part["amend"]))
        records += [(f"part {n} node", r) for r in part["items"]]
    return records


def _ca_served_schedule(annex):
    records = [("heading", _ca_tokens(annex.get("number"), annex.get("title")))]
    for n, part in enumerate(annex.get("parts", [])):
        records.append((f"part {n} title", _ca_tokens(part.get("title"))))
        records.append((f"part {n} trailing text", _ca_tokens(part.get("trailing_text"))))
        records.append((f"part {n} amendment notes", _ca_tokens(*[a.get("note") for a in part.get("amendments", [])])))
        nodes = []
        _ca_served_points(part.get("items", []), nodes)
        records += [(f"part {n} node", r) for r in nodes]
    return records


def _ca_source_tables(schedule):
    """[(header_rows, rows, n_spanning_cells, caption, title, footnotes)] for every CALS table of the
    schedule, cells as ordered words. A table's caption is the <Caption> of ITS <TableGroup> (it precedes
    the table), its footnotes the group's <Footnote>s after it."""
    out = []
    for tg in schedule.iter("TableGroup"):
        caption, tables = [], []
        for child in tg:
            if child.tag == "Caption":
                caption.append(_ca_source_text(child))
            elif child.tag == "table":
                header, body, spans, title = [], [], 0, ()
                for group in child:
                    if group.tag == "title":
                        title = _ca_tokens(_ca_source_text(group))
                    if group.tag != "tgroup":
                        continue
                    for section in group:
                        if section.tag not in ("thead", "tbody"):
                            continue
                        for row in section:
                            cells = [_ca_tokens(_ca_source_text(e)) for e in row]
                            spans += sum(1 for e in row if e.get("namest") or e.get("nameend") or e.get("morerows"))
                            (header if section.tag == "thead" else body).append(cells)
                tables.append([header, body, spans, _ca_tokens(*caption), title, []])
                caption = []
            elif child.tag == "Footnote" and tables:
                tables[-1][5].append(_ca_tokens(_ca_source_text(child)))
        out += [tuple(t) for t in tables]
    return out


def _ca_served_tables(annex):
    return [t for part in annex.get("parts", []) for t in part.get("tables", [])]


def _ca_check_tables(schedule, annex):
    """Every source table cell appears in the served structured table, in order, and its flattened row exists."""
    problems = []
    want, got = _ca_source_tables(schedule), _ca_served_tables(annex)
    if len(want) != len(got):
        return [f"{annex['label']}: {len(want)} tables in the source but {len(got)} served structured"]
    item_text = {}

    item_label = {}

    def collect(point):
        item_text[point["id"]] = _ca_tokens(point.get("text"))
        item_label[point["id"]] = point.get("label", "")
        for sub in point.get("sub_points", []):
            collect(sub)

    for part in annex.get("parts", []):
        for item in part.get("items", []):
            collect(item)
    for n, ((header, body, spans, caption, title, footnotes), table) in enumerate(zip(want, got), 1):
        if caption != _ca_tokens(table.get("caption")):
            problems.append(f"{annex['label']} table {n}: caption {table.get('caption')!r} is not the caption of its own "
                            f"table group in the source")
        if title != _ca_tokens(table.get("title")):
            problems.append(f"{annex['label']} table {n}: title differs from the source")
        if footnotes != [_ca_tokens(f) for f in table.get("footnotes", [])]:
            problems.append(f"{annex['label']} table {n}: footnotes differ from the source")
        served_header = [[_ca_tokens(c) for c in row] for row in table.get("header_rows", [])]
        served_body = [[_ca_tokens(c) for c in row] for row in table.get("rows", [])]
        for what, w, g in (("header rows", header, served_header), ("rows", body, served_body)):
            if w != g:
                at = next((i for i, (x, y) in enumerate(zip(w, g)) if x != y), min(len(w), len(g)))
                problems.append(f"{annex['label']} table {n}: {what} differ from the source at row {at} "
                                f"({len(w)} source rows, {len(g)} served)")
        if spans != len(table.get("spans", [])):
            problems.append(f"{annex['label']} table {n}: {spans} spanning cells in the source, "
                            f"{len(table.get('spans', []))} recorded")
        for ids, rows in ((table.get("header_row_ids", []), served_header), (table.get("row_ids", []), served_body)):
            if len(ids) != len(rows):
                problems.append(f"{annex['label']} table {n}: {len(rows)} rows but {len(ids)} flattened row ids")
                continue
            for rid, cells in zip(ids, rows):
                if item_text.get(rid) != _ca_tokens(*[" ".join(c) for c in cells]):
                    problems.append(f"{annex['label']} table {n}: flattened row {rid} does not match its cells")
        # a table with an "Item" column is cited by the printed item number, not by position
        headed = table.get("header_rows") and re.fullmatch(r"(?i)\s*(items?|no\.?|item no\.?)\s*",
                                                           table["header_rows"][-1][0] or "")
        if headed:
            for rid, cells in zip(table.get("row_ids", []), table.get("rows", [])):
                item = (cells[0] if cells else "").strip()
                if item and not item_label.get(rid, "").endswith(f"item {item}") and f"item {item} (" not in item_label.get(rid, ""):
                    problems.append(f"{annex['label']} table {n}: row {rid} is labelled {item_label.get(rid)!r}, "
                                    f"not by its printed item {item!r}")
    return problems


def _ca_expected_status(element, pit):
    start = element.get("{http://justice.gc.ca/lims}inforce-start-date") or ""
    if (start and pit and start > pit) or element.get("in-force") == "no":
        return "not_in_force"
    texts = [c for c in element if c.tag == "Text"]
    if texts and is_repealed_text(texts[0]):
        return "repealed"
    return ""


def label_duplicates(units, *, allow_split_containers=True):
    """Served labels that more than one unit carries, minus the cases where sharing is the design.

    `units`: dicts with `id`, `label`, `parent` (id or None), `numbered` (the unit has its own printed number)
    and `has_text`. A label is a citation, so two units answering to one is a unit a reader cannot name. Allowed,
    by category (each only where stated):

    - ``own_words``: a container and its ONE unnumbered child, which is the container's own words ("section 5"
      and its lead paragraph, a schedule and its single unnamed part, a quoted block and the block inside it).
      A second unnumbered child of the same container is not allowed: it is a duplicate.
    - ``split_container`` (when allowed): text-less containers that repeat one label because the source splits one provision's
      children between two blocks (Bank Act, quoted amendments of section 316): every child carries its own label.

    Returns [(label, [ids of the units that cannot be told apart])], in served order, empty if every label is
    unique or allowed.
    """
    units = list(units)
    by_label = {}
    for unit in units:
        by_label.setdefault(unit["label"], []).append(unit)
    children = {}
    for unit in units:
        children.setdefault(unit["parent"], []).append(unit)
    out = []
    for label, group in by_label.items():
        if len(group) < 2 or not label:
            continue
        ids = {u["id"] for u in group}
        allowed, claimed = set(), set()
        for unit in group:
            parent = unit["parent"]
            if parent in ids and not unit["numbered"] and parent not in claimed:
                claimed.add(parent)  # the parent's own words: one per parent
                allowed.add(unit["id"])
        rest = [u for u in group if u["id"] not in allowed]
        if allow_split_containers and len(rest) > 1 and all(not u["has_text"] and children.get(u["id"]) for u in rest):
            child_labels = [c["label"] for u in rest for c in children[u["id"]]]
            if len(child_labels) == len(set(child_labels)):
                continue  # split_container
        if len(rest) > 1:
            out.append((label, [u["id"] for u in rest]))
    return out


def _ca_walk_ids(data):
    for article in data["articles"]:
        yield article["id"]
        stack = list(article["paragraphs"])
        while stack:
            node = stack.pop(0)
            yield node["id"]
            stack = node.get("points", []) + node.get("sub_points", []) + stack
    for annex in data["annexes"]:
        yield annex["id"]
        stack = [i for part in annex["parts"] for i in part["items"]]
        while stack:
            node = stack.pop(0)
            yield node["id"]
            stack = node.get("sub_points", []) + stack
    for heading in data["headings"]:
        yield heading["id"]


def _ca_label_units(data):
    """Every served node of a Canadian document as a `label_duplicates` unit."""
    def unit(node, parent):
        return {"id": node["id"], "label": node.get("label", ""), "parent": parent,
                "numbered": bool(node.get("number") or node.get("key")), "has_text": bool(node.get("text"))}

    def below(node, parent):
        for child in node.get("points", []) + node.get("sub_points", []):
            yield unit(child, parent)
            yield from below(child, child["id"])

    for article in data["articles"]:
        yield unit(article, None)
        for paragraph in article["paragraphs"]:
            yield unit(paragraph, article["id"])
            yield from below(paragraph, paragraph["id"])
    for annex in data["annexes"]:
        yield unit(annex, None)
        for part in annex["parts"]:
            part_id = part.get("id") or annex["id"] + "-part-" + str(annex["parts"].index(part))
            yield {"id": part_id, "label": part.get("label", ""), "parent": annex["id"], "numbered": False,
                   "has_text": False}
            for item in part["items"]:
                yield unit(item, part_id)
                yield from below(item, item["id"])


def check_ca_document(root, data) -> list[str]:
    """Problems found comparing a parsed Canadian document with its source tree.
    Empty means "no dropped, invented or moved words per node, unique non-empty
    ids, every definition non-empty, statuses agree with the source" within
    the limits stated above; it does not mean "identical to the source"."""
    problems = []
    pit = root.get("{http://justice.gc.ca/lims}pit-date") or ""
    body = root.find("Body")
    sections = [c for c in body if c.tag == "Section"] if body is not None else []
    headings = [c for c in body if c.tag == "Heading"] if body is not None else []
    schedules = [c for c in root if c.tag == "Schedule"]

    if len(sections) != len(data["articles"]):
        problems.append(f"{len(sections)} sections in the source but {len(data['articles'])} articles served")
    if len(schedules) != len(data["annexes"]):
        problems.append(f"{len(schedules)} schedules in the source but {len(data['annexes'])} annexes served")
    if len(headings) != len(data["headings"]):
        problems.append(f"{len(headings)} headings in the source but {len(data['headings'])} served")

    for label, shared in label_duplicates(_ca_label_units(data))[:5]:
        problems.append(f"served label {label!r} is carried by {len(shared)} units that cannot be told apart "
                        f"({shared[:3]}): a label is a citation and must be unique within the document")

    ids = list(_ca_walk_ids(data))
    blank = [i for i in ids if not i]
    if blank:
        problems.append(f"{len(blank)} served node(s) have an empty id")
    repeated = sorted({i for i in ids if ids.count(i) > 1}) if len(set(ids)) != len(ids) else []
    if repeated:
        problems.append(f"duplicate ids: {repeated[:5]}")

    served_ids = set(ids)
    for definition in data["definitions"]:
        if not definition["text"].strip():
            problems.append(f"definition {definition['term']!r} has no text")
        if not definition["term"].strip():
            problems.append(f"definition at {definition['citation_id']} has no term")
        if definition["citation_id"] not in served_ids:
            problems.append(f"definition {definition['term']!r} points at missing id {definition['citation_id']}")
    body_definitions = [d for s in sections for d in _ca_body_definitions(s, [])]
    if len(body_definitions) != len(data["definitions"]):
        problems.append(
            f"{len(body_definitions)} definition sites in the body but {len(data['definitions'])} glossary entries"
        )

    repealed_sites = sum(
        1 for d in body_definitions
        if is_repealed_text(d if d.tag == "Text" else next((t for t in d if t.tag == "Text"), d))
    )
    served_repealed = sum(1 for d in data["definitions"] if d.get("status") == "repealed")
    if repealed_sites != served_repealed or any(d.get("status", "") not in ("", "repealed") for d in data["definitions"]):
        problems.append(f"{repealed_sites} repealed definition sites in the body but {served_repealed} glossary entries "
                        f"marked repealed")

    expected = [_ca_expected_status(s, pit) for s in sections]
    served = [a.get("status", "") for a in data["articles"]]
    if expected != served[: len(expected)] or len(expected) != len(served):
        bad = [a["label"] for e, a in zip(expected, data["articles"]) if e != a.get("status", "")]
        problems.append(f"status differs from the source on {len(bad)} article(s): {bad[:3]}")

    for article in data["articles"]:
        stale = [p["id"] for p in article["paragraphs"]
                 if not p.get("number") and p["id"].startswith(article["id"] + "-text")
                 and p.get("status", "") != article.get("status", "")]
        if stale:
            problems.append(f"{article['label']}: lead paragraph(s) {stale[:2]} do not carry the section's status "
                            f"{article.get('status')!r}")

    for section, article in zip(sections, data["articles"]):
        want, got = _ca_source_records(section), _ca_served_records(article)
        if want != got:
            at = next((n for n, (w, g) in enumerate(zip(want, got)) if w != g), min(len(want), len(got)))
            problems.append(
                f"{article['label']}: text differs from the source at node {at} "
                f"({len(want)} source nodes, {len(got)} served)"
            )

    for heading, served_heading in zip(headings, data["headings"]):
        words = [served_heading.get("label"), served_heading.get("title")]
        words += [a.get("note") for a in served_heading.get("amendments", [])]
        if _ca_tokens(_ca_source_text(heading)) != _ca_tokens(*words):
            problems.append(f"heading {served_heading.get('title')!r}: text differs from the source")

    for schedule, annex in zip(schedules, data["annexes"]):
        want, got = _ca_source_schedule(schedule), _ca_served_schedule(annex)
        if want != got:
            at = next((n for n, (w, g) in enumerate(zip(want, got)) if w != g), min(len(want), len(got)))
            where = (want[at] if at < len(want) else got[at])[0]
            problems.append(
                f"{annex['label']}: words differ from the source schedule at record {at} ({where}; "
                f"{len(want)} source records, {len(got)} served)"
            )
        problems += _ca_check_tables(schedule, annex)
    if sum(1 for _ in root.iter("table")) != sum(len(_ca_served_tables(a)) for a in data["annexes"]):
        problems.append("tables in the source and structured tables served differ in number")

    prelim_source = [
        _ca_source_text(c) for c in root if c.tag in ("Introduction", "Order")
    ]
    if _ca_tokens(*prelim_source) != _ca_tokens(*[p["text"] for p in data["preliminary"]]):
        problems.append("preliminary text (introduction/order) differs from the source")

    meta = data["document"]
    ident = root.find("Identification")
    if ident is not None:
        note = ident.find("ReaderNote")
        if note is not None and _ca_tokens(_ca_source_text(note)) != _ca_tokens(meta.get("reader_note")):
            problems.append("reader's note differs from the source")
    if not meta.get("title"):
        problems.append("document has no title")
    if meta.get("language") != "en":
        problems.append(f"document.language is {meta.get('language')!r}, not 'en'")
    recent = [a for a in root.iter("Amendment") if a.find("AmendmentCitation") is not None]
    if len(recent) != len(meta.get("recent_amendments", [])):
        problems.append("recent amendments do not match the source")
    return problems


def _ca_has_term(element) -> bool:
    return element.find(".//DefinedTermEn") is not None


def _ca_body_definitions(node, out):
    """Definition sites of this instrument's own terms (not inside quoted amending text): every
    <Definition> element, plus every <Text> that defines a term inline outside one ("In this Act,
    X means ..."), except the lead <Text> of a <Definition> that has no term of its own, which that
    <Definition> already accounts for."""
    children = list(node)
    for n, child in enumerate(children):
        if child.tag == "AmendedText":
            continue
        if child.tag == "Definition":
            out.append(child)
        elif child.tag == "Text" and node.tag != "Definition" and inline_terms(child):
            following = children[n + 1] if n + 1 < len(children) else None
            termless = (
                following is not None and following.tag == "Definition"
                and not any(_ca_has_term(t) for t in following if t.tag == "Text")
            )
            if not termless:
                out.append(child)
        _ca_body_definitions(child, out)
    return out


# Each legislation source's gate lives in its own package. The old import path
# still works, resolved lazily so that importing this module never imports
# sources/ (common/ stays jurisdiction-neutral, and sources/<name>/invariants.py
# can import the shared helpers above without a cycle).
_MOVED = {
    "check_uk_document": "sources.uk.invariants",
}


def __getattr__(name):
    module = _MOVED.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    return getattr(importlib.import_module(module), name)


# --- Guidance (narrative PDFs) ----------------------------------------------
#
# EBA Guidelines and (later) consultation papers have no structure in the
# source: the "tree" is typography, derived by common/narrative.py. There is
# no declared total to reconcile against (UK's NumberOfProvisions) and no
# third party's artifact to diff against (Sweden's lagen.nu). So this is
# built from the two things that CAN be checked mechanically, and it ships
# with the parser because a parser without its gate would let that loss through.

GUIDANCE_EXCLUSION_KINDS = frozenset(
    {"header_lines", "page_number_lines", "footnote_lines", "footnote_markers", "word_repairs", "decoration_lines",
     "table_header_rows", "closing_blocks", "amendment_markers",
     "margin_note_lines", "page_note_lines", "footnote_rules", "heading_overprints", "line_splits"}
)


def _canon(text: str) -> str:
    """Whitespace-free form. Whitespace is the one thing the extraction
    legitimately normalises (line wraps, " ," -> ","), so it is the one thing
    the comparison ignores — which also means a lost or added SPACE is
    invisible here."""
    return re.sub(r"\s+", "", text)


def _alnum(text: str) -> str:
    return re.sub(r"[\W_]+", "", text)


def _walk_nodes(node):
    yield node
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        yield from _walk_nodes(child)


def _guidance_units(articles):
    """Every served text chunk, in reading order: (where, text)."""
    for a in articles:
        heading = f"{a.get('number') or ''} {a.get('title') or ''}".strip()
        yield f"article {a.get('id')} heading", heading
        for p in a.get("paragraphs") or []:
            yield f"paragraph {p.get('id')}", p.get("text") or ""
            yield from _guidance_points(p.get("points") or [])
            if p.get("trailing_text"):
                yield f"paragraph {p.get('id')} trailing_text", p["trailing_text"]


def _guidance_points(points):
    for pt in points:
        yield f"point {pt.get('id')}", pt.get("text") or ""
        yield from _guidance_points(pt.get("sub_points") or [])
        if pt.get("trailing_text"):
            yield f"point {pt.get('id')} trailing_text", pt["trailing_text"]


def _heading_nouns(scheme) -> dict[str, str]:
    """Article `type` -> the noun its label uses, as the scheme declares them
    ("section", and "Title" for a rule that names one)."""
    nouns = {scheme.section_noun.lower(): scheme.section_noun}
    nouns.update({r.noun.lower(): r.noun for r in scheme.headings if r.noun})
    return nouns


def _restart_types(scheme) -> set[str]:
    """Article types whose heading restarts numbering (an Annex)."""
    return {r.noun.lower() for r in scheme.headings if r.restart and r.noun}


def _guidance_positions(articles, scheme, narrative, row_ids=frozenset()):
    """(node, id, label) for every article, paragraph and point, in reading
    order, where id and label are what the node's POSITION in the tree
    implies: the source's own article at that position (re-derived from the
    body, not read from the output), the restart heading it sits under, and
    each node's parent chain plus own printed marker. Never read from the
    node's own id/label fields, which a mutation can leave pointing at the old place.

    `row_ids` are the ids of the table-row paragraphs the BODY yields (not the
    output's claim): a served paragraph with one of those ids is the k-th row
    of its article. Further paragraphs in a row are numbered within it.
    """
    unnumbered = 0

    def _alabel(a):
        n = a.get("number") or ""
        return (f"{_heading_nouns(scheme).get(a.get('type'), scheme.section_noun)} {n}" if n else (a.get("title") or ""))

    # an article label that repeats (an unnumbered heading set under every guideline) gives its unnumbered
    # paragraphs no unique label by itself: those say which numbered paragraph they follow
    repeated = ({lab for lab, c in Counter(_alabel(a) for a in articles if a.get("paragraphs")).items() if c > 1}
                if scheme.closing_blocks else set())
    source = narrative.articles
    ptr = 0
    for k, a in enumerate(articles):
        # A served article is matched to the source article it CLAIMS to be, looking only forward, so one
        # that was removed shows up as missing (and the ones after it keep their own positions) instead of
        # shifting every later article onto the wrong source. An id that matches nothing falls back to the
        # next source article in order, and then the id and label comparison fails the node.
        # The source articles the scan steps over are NOT forgotten here: the source's marker trace is
        # compared with the served one below ("served markers differ"), which names each as missing
        # (sources/eba/tests/test_article_matching.py removes, duplicates, reorders and renames articles).
        j = next((x for x in range(ptr, len(source)) if source[x].id == a.get("id")), None)
        if j is None:
            j = ptr
        src = source[j] if j < len(source) else None
        ptr = j + 1
        aid = src.id if src else f"s?{k}"
        alabel = src.label if src else ""
        yield a, aid, alabel
        rows = 0
        row_paragraph = 0
        continuations = {p.id for p in src.paragraphs if re.search(r"\.r\d+\.u\d+$", p.id)} if src else set()
        unnumbered_here = 0
        last_numbered = ""
        restart = narrative.article_restart.get(aid)
        for p in a.get("paragraphs") or []:
            pnum = p.get("number") or ""
            if pnum and restart:
                ns = restart_ns(*restart)
                pid, plabel = f"{ns}.p{pnum}", f"{restart_prefix(*restart)}{scheme.noun} {pnum}"
            elif pnum:
                pid, plabel = f"p{pnum}", f"{scheme.noun} {pnum}"
                last_numbered = pnum
            elif p.get("id") in row_ids:
                rows += 1
                row_paragraph = 1
                pid, plabel = f"{aid}.r{rows}", f"{alabel}, row {rows}"
            elif p.get("id") in continuations:
                row_paragraph += 1
                pid, plabel = f"{aid}.r{rows}.u{row_paragraph}", f"{alabel}, row {rows}, paragraph {row_paragraph}"
                # deliberate mirror of narrative._disambiguate_unnumbered's suffix for these labels
                if alabel in repeated and last_numbered:
                    plabel += f" (after {scheme.noun} {last_numbered})"
            else:
                unnumbered += 1
                unnumbered_here += 1
                pid = f"{aid}.u{unnumbered}"
                # a `closing_blocks` document numbers them per article, so labels (and their bullets') are unique
                plabel = (f"{alabel} (unnumbered paragraph {unnumbered_here}"
                          f"{' after ' + scheme.noun + ' ' + last_numbered if alabel in repeated and last_numbered else ''})"
                          if scheme.closing_blocks else f"{alabel} (unnumbered paragraph)")
            yield p, pid, plabel
            yield from _guidance_point_positions(p.get("points") or [], pid, plabel, scheme)


def _guidance_point_positions(points, parent_id, parent_label, scheme):
    for pt in points:
        pid = f"{parent_id}.{pt.get('key')}"
        plabel = f"{parent_label}{point_label(scheme, pt.get('key'))}"
        yield pt, pid, plabel
        yield from _guidance_point_positions(pt.get("sub_points") or [], pid, plabel, scheme)


def check_guidance_document(body, data, scheme, layout=None, expected_paragraphs=None) -> list[str]:
    """Fidelity check for a narrative-PDF guidance document.

    `body` is the `common.narrative_pdf.NarrativeBody` the parse was made
    from, `data` the dict that will be written (`{"articles": [...],
    "extraction": {...}}`), `scheme` the NumberingScheme, and `layout` the
    PdfLayout (optional; enables the furniture-count check). With
    `expected_paragraphs` (the registry's pinned count of numbered paragraphs)
    a different count fails here, not only in ingest. Empty list == clean,
    within what this looks for.

    WHAT IT CHECKS
      1. Numbering continuity: paragraph numbers run on from the first
         number within each scope with no gap, repeat or reordering; every
         point list is a prefix of a declared sequence (a, b, c ... / i, ii,
         iii ...), so a dropped or duplicated marker breaks it.
      2. Two-way containment against the extracted body. The served units
         are laid against the body text in reading order. (a) Each unit must
         be found in the body at or after the end of the previous one: an
         invented, altered or mis-ordered word, or a duplicated unit, is not
         found. (b) What lies BETWEEN consecutive units in the body must be
         fully explained: nothing but one paragraph/point marker and the
         document's headings. Anything else is text the parse dropped.
      2b. Boundaries and completeness: no served text contains the marker
         the splitter would have accepted NEXT at that point (the following
         paragraph number, a point's next sibling, the first item of a
         list), and the sequence of article/paragraph/point
         ids equals the one the source's markers produce (same ids, same
         order, same parents). The served ids are derived from each node's
         position in the tree, and every node's own id and label must equal
         what that position implies.
      3. Named, counted exclusions: what extraction removed (running
         headers, page numbers, footnote text and markers) and every word
         repair is recorded in `data["extraction"]` and must equal what the
         extractor counted; with `layout`, one header and one page number per
         page.

    WHAT A CLEAN RUN DOES NOT PROVE — read this before trusting it.
      - Both sides come from the same pypdf extraction. If pypdf drops or
        scrambles text from the PDF, body and units agree on the error. An
        independent count (PDF tag tree, translation) is the cure; see the
        PR notes for the spike.
      - Whitespace is ignored on both sides: a lost or added space, or two
        words wrongly glued, is invisible. Word repairs (rejoining "a r
        emote") are trusted transformations: they are listed in
        `extraction.word_repairs` and pinned by the tests, not re-derived.
      - A dropped run that is exactly one marker-shaped token ("a)", "14.")
        sitting between two units passes the gap check; the marker trace (2b)
        and continuity (1) are what catch it.
      - The marker trace re-runs the SPLITTER's rules over the body, so if a
        rule is wrong the same way on both sides (a marker the splitter
        never recognises, a paragraph it wrongly accepts) the two agree. The
        boundary scan (2b-i) is the independent half: it catches an
        unrecognised marker only when the token is still visible, in marker
        form, in a unit's text.
      - A line that OPENS like a marker and was not accepted as one (a
        numbering jump, a misread "54." printed as "55.") fails the gate
        unless the scheme declares it prose (`prose_line_starts`); this is the
        check that catches a final paragraph folded into the one before, which
        the id trace, built by the same splitter, repeats. The registry's
        pinned paragraph count is checked here too. Neither real guideline has
        such a line.
      - The in-text boundary scan flags only the marker that WOULD be next, so
        sentence-final cross-references ("... in paragraph 54.", "30 September
        2019.") are prose, not boundaries. The price: a merge that swallows a
        marker which is not next ("5" absorbing "7." with 6 served) is caught
        by the id trace and continuity, not by the scan. This replaced a scan
        that flagged every marker-shaped token, which EBA/GL/2019/02's
        cross-references and dates made unusable.
      - A node that carries a QUOTATION (an amending guideline quotes the text it
        inserts, with its own lists and numbering) is not scanned for marker-shaped
        tokens: they belong to the quoted document. The quote's extent is declared by
        the scheme, and an unclosed one raises in the splitter.
      - Hyphens and the spacing of a word cannot be read off this gate (both
        sides share pypdf's spacing, and whitespace is ignored). EBA/GL/2019/02's
        "sub - contractors", "up - to-date" (EBA/GL/2022/15) and a kerning
        split no heuristic proposed were found only by the poppler comparison,
        scripts/diff_guidance_vs_poppler.py: run it for every new guideline.
      - Each article's heading is matched to the printed heading the splitter
        derived it from (by body line, `Narrative.article_heading` and
        `heading_spans`), not searched for by text, which finds
        "Subject matter" inside "2. Subject matter, scope and definitions".
      - A merge that strips the marker token as well as joining the texts
        (so the unit reads as one sentence) still changes the id trace, so
        it is caught there; what is not caught is two units that are
        genuinely one in the source but were split by the printed layout.
      - Ancestor headings (chapter and section titles above the lowest
        heading) are not served as nodes. The list is re-derived from the
        body and must equal the output's copy, but their text is not served
        and their loss from the output would not be seen.
      - EBA tables are flattened to running text by the extractor (the para 8
        glossary entry is "Biometric data Personal data relating to ...");
        no row/column structure exists to check. A layout that declares
        `tables="tagged"` (ESMA) gets one served unit per row of the PDF's own
        structure tree, cells joined by " | ": the gate checks the units are
        exactly the rows the body yields (a merged or split row fails), that the
        tree's rows agree with rows re-derived from text positions alone, and that
        each declared table is term | text. Cell order and row order are
        read from the tree and then checked against the page (cells left to
        right, rows top to bottom); a tree wrong in a way the page does not show
        (two cells swapped in a row whose text cannot be told apart by position,
        which no real table has) passes. A layout that declares its tables
        gapless (`table_rows_gapless`: rows set line after line, no extra space) gives
        up the row COUNT check by position: each row must start level and the order is
        checked, and the layout's `table_row_counts`, read off the PDF by eye, is what
        notices a row merged or split in the tree. A PDF with no structure
        tree has no tables at all (the layout fails loudly).
      - Headings of a positional layout are cross-checked against the PDF's
        typography: the lines printed entirely in a bold or italic face must be
        exactly the headings the scheme found. An emphasised line that is not a
        heading (a bold run-in alone on a line) fails until the scheme says so.
      - Text moved across the point / trailing_text boundary is invisible:
        units are compared as one reading-order sequence, so a sentence
        shifted from the end of a point into the paragraph's or point's
        `trailing_text` (or back) still sits in the right place. The
        splitter never sets `trailing_text` (text after a list is appended
        to the last point), so this cannot arise from the parse today.
        MUST FIX before any consultation-paper adapter, whose text does
        close after lists: the splitter must emit trailing_text and the
        gate must check which field text lives in.
      - Text in the PDF outside the declared body region is out of scope by
        declaration, not proved absent.
    """
    problems: list[str] = []
    articles = data.get("articles") or []
    extraction = data.get("extraction") or {}
    # re-derived from the body, never from the output
    narrative = split(body, scheme)

    # --- 1. continuity and ids -------------------------------------------
    para_rx = re.compile(scheme.paragraph)
    last: dict[str, int] = {}
    last_sfx: dict[str, str] = {}
    ids: dict[str, int] = {}
    unnumbered = 0

    def note_id(node_id, where):
        if not node_id:
            problems.append(f"{where}: empty id")
        ids[node_id] = ids.get(node_id, 0) + 1

    def check_points(points, owner):
        keys = [p.get("key") for p in points]
        if keys and not any(keys == sequence(r.sequence, len(keys)) for r in scheme.points):
            problems.append(f"{owner}: point keys {keys} are not an unbroken run of any declared sequence")
        for pt in points:
            note_id(pt.get("id"), f"point under {owner}")
            if not (pt.get("text") or "").strip():
                problems.append(f"point {pt.get('id')}: empty text")
            if not pt.get("label"):
                problems.append(f"point {pt.get('id')}: empty label")
            check_points(pt.get("sub_points") or [], f"point {pt.get('id')}")

    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) + "|" if info else "|"
        note_id(a.get("id"), "article")
        if not a.get("label"):
            problems.append(f"article {a.get('id')}: empty label")
        for p in a.get("paragraphs") or []:
            note_id(p.get("id"), f"paragraph in {a.get('id')}")
            if not (p.get("text") or "").strip():
                problems.append(f"paragraph {p.get('id')}: empty text")
            if not p.get("label"):
                problems.append(f"paragraph {p.get('id')}: empty label")
            number = p.get("number") or ""
            if number:
                # the marker may or may not carry trailing punctuation ("14." vs "3.10")
                m = next(
                    (mm for cand in (number, number + ".")
                     if (mm := para_rx.fullmatch(cand)) and mm.group("number") == number),
                    None,
                )
                if not m:
                    problems.append(f"paragraph {p.get('id')}: number {number!r} does not fit the scheme")
                else:
                    scope = ns + (m.groupdict().get("scope") or "")
                    n = int(m.group("n"))
                    leading = number in getattr(scheme, "leading_numbers", ()) and scope not in last
                    sfx = m.groupdict().get("sfx") or ""
                    want = last.get(scope, scheme.first_number - 1) + 1  # (a declared leading number is outside the count)
                    prefix = number[: m.start("n") - m.start("number")]
                    while f"{prefix}{want}" in getattr(scheme, "skipped_numbers", ()):
                        want += 1
                    if leading:
                        pass  # declared: printed before the scope's first number, outside the count
                    elif sfx:
                        if n != last.get(scope) or sfx != next_suffix(last_sfx.get(scope, "")):
                            problems.append(
                                f"paragraph numbering: {number} is not the next insertion after "
                                f"{last.get(scope)}{last_sfx.get(scope, '')} at {p.get('id')}"
                                + (f" (scope {scope!r})" if scope else "")
                            )
                    elif n != want and (last.get(scope, scheme.first_number - 1), n) not in scheme.jumps:
                        problems.append(
                            f"paragraph numbering: expected {want}, got {n} at {p.get('id')}"
                            + (f" (scope {scope!r})" if scope else "")
                        )
                    if not leading:
                        last[scope] = n
                        last_sfx[scope] = sfx
            else:
                unnumbered += 1
            check_points(p.get("points") or [], f"paragraph {p.get('id')}")
    for node_id, count in ids.items():
        if count > 1:
            problems.append(f"id {node_id!r} appears {count} times")

    # --- 2. two-way containment ------------------------------------------
    # The heading list explains away body text in the gap check, so it must
    # not be taken from the output: a forged entry equal to a dropped sentence
    # would hide the loss. It is re-derived from the body and the output's
    # copy must equal it.
    headings = narrative.headings
    for (first, last), printed in zip(narrative.heading_spans, narrative.headings):
        if scheme.max_heading_lines is not None and last - first + 1 > scheme.max_heading_lines:
            problems.append(f"heading {printed[:60]!r} runs over {last - first + 1} lines (more than "
                            f"{scheme.max_heading_lines}): text glued onto a heading?")
    if (extraction.get("headings") or []) != headings:
        problems.append("extraction.headings differ from the headings the body yields")
    # headings a rule declares a count for: the count read must equal the declaration, and the output must say so
    declared = [(r, n) for r, n in zip(scheme.headings, getattr(narrative, "rule_hits", [])) if r.expected is not None]
    for rule, read in declared:
        if read != rule.expected:
            problems.append(f"heading rule {rule.noun or rule.pattern!r} declares {rule.expected} headings but read {read}")
    recorded_decl = extraction.get("declared_headings")
    want_decl = [{"rule": r.noun or r.pattern, "expected": r.expected, "read": n} for r, n in declared]
    if (recorded_decl or []) != want_decl:
        problems.append(f"extraction.declared_headings {recorded_decl} differ from the declared headings {want_decl}")
    body_canon = _canon(body.text)
    heading_canons = [_canon(h) for h in headings]
    title_canons = [_canon(t) for t in narrative.title_lines]
    # Longest first: a short heading ("Subject matter") is a substring of a
    # longer one ("2. Subject matter, scope and definitions"), and removing the
    # short one first would eat the middle of the long one.
    heading_by_length = sorted({hc for hc in heading_canons if hc}, key=len, reverse=True)
    marker_rxs = [re.compile(scheme.paragraph)] + [re.compile(r.pattern) for r in scheme.points]

    def explained(gap: str, start: bool = False) -> bool:
        if start:  # the document's title lines, at the very start only
            for tc in title_canons:
                if gap.startswith(tc):
                    gap = gap[len(tc):]
        for hc in heading_by_length:
            if hc in gap:
                gap = gap.replace(hc, "", 1)
        return gap == "" or any(rx.fullmatch(gap) for rx in marker_rxs)

    line_offsets = [0]
    for body_line in body.lines:
        line_offsets.append(line_offsets[-1] + len(_canon(body_line)))
    cursor = 0
    line_start_rules = [re.compile(r.pattern) for r in scheme.points if r.line_start_only]
    block_start_lines = set(getattr(body, "block_starts", ()))
    for where, text in _guidance_units(articles):
        c = _canon(text)
        if not c:
            continue
        if where.endswith("heading"):
            # A served heading is "number title"; the source prints it with
            # more ("Title V – Guidelines ...", "Chapter 1 First"). The
            # splitter knows which printed heading each article is the lowest
            # of, and on which body lines it sits (derived above from the body
            # itself, not read from the output), so it is looked up, not
            # searched for. The served words must be the tail of the printed
            # heading once punctuation is ignored.
            aid = where[len("article "):-len(" heading")]
            hidx = narrative.article_heading.get(aid)
            if hidx is None or hidx >= len(heading_canons):
                problems.append(f"{where}: no printed heading in the body corresponds to this article")
                continue
            # exact, punctuation included (whitespace was normalised by the
            # splitter): "third-party" must not pass as "thirdparty"
            art = next((x for x in articles if f"article {x.get('id')} heading" == where), {})
            if (art.get("number") or "", art.get("title") or "") != tuple(narrative.heading_parts[hidx]):
                problems.append(
                    f"{where}: served heading {text[:70]!r} is not the printed heading {headings[hidx][:70]!r}"
                )
                continue
            start_line, end_line = narrative.heading_spans[hidx]
            pos = line_offsets[start_line]
            c = body_canon[pos:line_offsets[end_line + 1]]
        else:
            pos = body_canon.find(c, cursor)
        if pos < cursor or pos < 0:
            problems.append(
                f"{where}: text not found in the body at or after the previous unit "
                f"(invented, altered, duplicated or out of order): {text[:70]!r}"
            )
            continue
        if not where.endswith("heading"):
            # Spacing. Everything above compares with whitespace removed, so a
            # word cut in two ("account able") or two glued ("ofthe") by anything
            # after extraction passes. The unit's text must be, character for
            # character, a stretch of the body lines it came from, joined and
            # tidied the way the splitter joins them.
            first_line = min(bisect_right(line_offsets, pos) - 1, len(body.lines) - 1)
            last_line = min(bisect_right(line_offsets, pos + len(c) - 1) - 1, len(body.lines) - 1)
            # A marker printed only at a line start also runs inline in text, so the scan for
            # marker-shaped tokens skips such a rule; its position is judged here instead: a line
            # of this unit's own stretch of the body, after its first, that opens with the marker
            # is another unit's start that was merged in.
            for k in range(first_line + 1, last_line + 1):
                head = body.lines[k].split()[:1]
                if (head and any(rx_.fullmatch(head[0]) for rx_ in line_start_rules)
                        and not any(body.lines[k].startswith(pr) for pr in scheme.prose_line_starts)):
                    problems.append(
                        f"{where}: body line {k} starts with the marker {head[0]!r} inside this unit's text "
                        f"(a point merged into it?)"
                    )
                    break
            # One unit, one source block: a unit must not run across the start of a block that begins back
            # at the paragraph indent after a list: that text is a closing paragraph, not part of this unit.
            crossed = [k for k in range(first_line + 1, last_line + 1) if k in block_start_lines]
            if crossed:
                problems.append(
                    f"{where}: runs across the start of a closing block at body line {crossed[0]} "
                    f"({body.lines[crossed[0]][:40]!r}): two source blocks in one unit"
                )
            window = join_pieces(scheme, body.lines[first_line:last_line + 1])
            if " ".join(text.split()) not in window:
                problems.append(
                    f"{where}: the spacing of the served text is not the body's "
                    f"(a word split or glued after extraction?): {text[:70]!r}"
                )
        gap = body_canon[cursor:pos]
        if not explained(gap, start=cursor == 0):
            problems.append(f"body text not served before {where}: {gap[:90]!r}")
        cursor = pos + len(c)
    if not explained(body_canon[cursor:]):
        problems.append(f"body text not served after the last unit: {body_canon[cursor:][:90]!r}")

    # --- 2b. boundaries and completeness ---------------------------------
    # Containment cannot see where one unit ends and the next begins: fold
    # point (e) into (d) with " e) " left in the text and every word is still
    # present, in order. Two checks close that, both built from the marker
    # rules the splitter itself uses.
    #  (i) No served text may contain a marker-shaped token. The splitter
    #      splits at line starts; a unit's text is its lines joined, so a
    #      token that matches a marker rule anywhere inside it is a split the
    #      parse missed (or a unit merged afterwards).
    #  (ii) The markers the source prints, in order, are re-derived from the
    #      body (same scheme, same continuity and sequence rules) and must
    #      equal, id for id and in order, what is served: a missing final
    #      paragraph, a point under the wrong parent, a lost heading.
    para_cmp = re.compile(scheme.paragraph)
    point_cmp = [(r, re.compile(r.pattern)) for r in scheme.points]

    def scan(where, text, next_para, own_key, node_id=None):
        """Flag a token that is the marker the splitter would have accepted
        NEXT here: the following paragraph number, a point's next sibling, or
        the first item of a list. A token that merely LOOKS like a marker is
        prose and is let through: "... in paragraph 54.", "30 September
        2019.", "Section 8." end sentences and are not boundaries.

        `scheme.scan_ignore` (regex, reason) pairs blank declared contexts first."""
        for rx, _reason in getattr(scheme, "scan_ignore", ()):
            text = re.sub(rx, lambda mm: " " * len(mm.group(0)), text)
        tokens = text.split()
        quoted = narrative.quoted.get(node_id)
        if quoted:
            # a quotation carries another document's markers: take exactly its tokens out and still
            # scan the rest (the lead-in), where a real marker glued in must be found
            q = quoted.split()
            at = next((i for i in range(len(tokens) - len(q) + 1) if tokens[i:i + len(q)] == q), -1)
            if at < 0:
                problems.append(f"{where}: its quoted text is not in the text served (altered?)")
                return
            tokens = tokens[:at] + tokens[at + len(q):]
        # the lead-in of a quotation says "point a) is replaced": point keys are references there,
        # so only a PARAGRAPH marker (the next number) is judged in it
        point_rules_here = [] if quoted else point_cmp
        for tok in tokens:
            m = para_cmp.fullmatch(tok)
            if (m and next_para is not None and int(m.group("n")) == next_para
                    and (m.groupdict().get("scope") or "") == cur_scope[0]):
                problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                continue
            for rule, rx in point_rules_here:
                m = rx.fullmatch(tok)
                if not m:
                    continue
                if rule.line_start_only:
                    continue  # judged by position, against the body's lines, where the unit is located
                if rule.sequence == "bullet":
                    problems.append(f"{where}: contains the bullet {tok!r} inside its text (units merged?)")
                    break
                key = m.group("key")
                allowed = {sequence(rule.sequence)[0]}
                if own_key is not None and own_key in sequence(rule.sequence, 99):
                    nxt = successor(rule.sequence, own_key)
                    if nxt:
                        allowed.add(nxt)
                if key in allowed:
                    problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                    break

    def scan_points(points, next_para):
        for pt in points:
            scan(f"point {pt.get('id')}", pt.get("text") or "", next_para, pt.get("key"), pt.get("id"))
            scan(f"point {pt.get('id')} trailing_text", pt.get("trailing_text") or "", next_para, pt.get("key"))
            scan_points(pt.get("sub_points") or [], next_para)

    # one running count per numbering namespace: the guidelines' own, and one per
    # restart heading (an Annex); a section after an Annex goes on from the main count
    running: dict[str, int] = {}
    cur_scope = [""]  # the numbering scope ("3" for 3.10) of the paragraph being scanned
    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) if info else ""
        for p in a.get("paragraphs") or []:
            number = p.get("number") or ""
            m = next((mm for cand in (number, number + ".") if number
                      and (mm := para_cmp.fullmatch(cand)) and mm.group("number") == number), None)
            if m:
                running[ns] = int(m.group("n"))
                cur_scope[0] = m.groupdict().get("scope") or ""
            nxt = running.get(ns, scheme.first_number - 1) + 1
            scan(f"paragraph {p.get('id')}", p.get("text") or "", nxt, None, p.get("id"))
            scan(f"paragraph {p.get('id')} trailing_text", p.get("trailing_text") or "", nxt, None)
            scan_points(p.get("points") or [], nxt)
    source_ids = narrative.trace
    served_ids = []
    for node, want_id, want_label in _guidance_positions(articles, scheme, narrative, {r.paragraph_id for r in narrative.rows}):
        served_ids.append(want_id)
        if node.get("id") != want_id:
            problems.append(f"node id {node.get('id')!r} does not match its position, which implies {want_id!r}")
        if node.get("label") != want_label:
            problems.append(f"node {want_id}: label {node.get('label')!r} does not match its position, which implies {want_label!r}")
    if source_ids != served_ids:
        missing = [i for i in source_ids if i not in set(served_ids)]
        extra = [i for i in served_ids if i not in set(source_ids)]
        first = next((n for n, (a, b) in enumerate(zip(source_ids, served_ids)) if a != b), min(len(source_ids), len(served_ids)))
        problems.append(
            f"served markers differ from the source's: {len(source_ids)} in source, {len(served_ids)} served; "
            f"missing {missing[:6]}, extra {extra[:6]}, first difference at position {first} "
            f"(source {source_ids[first:first + 1]}, served {served_ids[first:first + 1]})"
        )

    for line_no, text in narrative.heading_like_in_list:
        problems.append(f"body line {line_no} reads like a heading printed inside a list ({text[:70]!r}): declare it in "
                        f"inline_headings, or it is glued onto the end of the item before it")
    # A line that opens like a marker and was not accepted as one. Either the
    # source numbers differently from what the scheme says (a jump, a misread
    # marker: the splitter then folds the whole paragraph into the one before
    # and the id trace, derived the same way, agrees), or it is prose wrapped
    # to a line start, which the scheme must declare in `prose_line_starts`.
    for line_no, text in narrative.unaccepted_markers:
        if not any(text.startswith(p) for p in scheme.prose_line_starts):
            problems.append(
                f"body line {line_no} opens like a marker but was not accepted as one "
                f"(numbering jump or misread marker? declare it in prose_line_starts only if it is prose): {text[:70]!r}"
            )
    if narrative.unclosed_quote and expected_paragraphs is None:
        problems.append("the source's last quotation is unclosed: that is allowed only with a pinned paragraph "
                        "count (expected_paragraphs), which fixes where the document ends")
    for line_no, text in getattr(narrative, "inert_markers", []):
        if any(text.startswith(prefix) for prefix, _reason in getattr(scheme, "inert_marker_ok", ())):
            continue
        problems.append(
            f"body line {line_no} was declared inert (table cell or figure label) but is exactly the next "
            f"paragraph or point marker, so it would have been served as one: {text[:70]!r}"
        )
    if expected_paragraphs is not None:
        numbered = sum(1 for a in articles for p in a.get("paragraphs") or [] if p.get("number"))
        if numbered != expected_paragraphs:
            problems.append(f"{numbered} numbered paragraphs parsed, the registry pins {expected_paragraphs} (wrong page range or a changed PDF?)")

    # --- 2d. headings against the PDF's own typography ----------------------
    # A heading the scheme does not know is glued onto the paragraph above it
    # and every word is still present, so containment is silent. The PDF sets
    # headings apart in a bold or italic face; the lines printed entirely in
    # one must be exactly the headings the splitter found, in order.
    if layout is not None and getattr(layout, "positional_footnotes", False):
        prose = set(scheme.emphasised_prose)
        declared_prose, found_prose = Counter(scheme.emphasised_prose), Counter(x for x in body.emphasis_lines if x in prose)
        if found_prose != declared_prose:
            problems.append(
                f"emphasised prose lines differ from the scheme's declaration: declared but not found "
                f"{dict(declared_prose - found_prose)}, found more often than declared {dict(found_prose - declared_prose)}"
            )
        # A heading wraps onto a second line ("IV. Guidelines on ... the MiFID II compliance" / "function requirements"): that
        # line is the rest of its title, so declaring it prose cuts the title short and leaves the words in a stray unit.
        # A declared prose line that opens with a lower-case letter right under a heading line is read that way.
        heading_lines = {k for first, last in narrative.heading_spans for k in range(first, last + 1)}
        for k in range(1, len(body.lines)):
            line = body.lines[k]
            if line in prose and k - 1 in heading_lines and k not in heading_lines and line[:1].islower():
                problems.append(
                    f"emphasised prose line {line[:50]!r} sits right under a heading and opens in lower case: "
                    f"is it the wrapped second line of that heading's title? (a heading's own line is not declared prose)"
                )
        seen = _canon("".join(x for x in body.emphasis_lines if x not in prose))
        want = _canon("".join(narrative.title_lines + headings))
        if seen != want:
            at = next((i for i, (x, y) in enumerate(zip(seen, want)) if x != y), min(len(seen), len(want)))
            problems.append(
                f"the PDF's bold/italic lines are not the headings the scheme recognises "
                f"(first difference near {seen[at:at + 50]!r} vs {want[at:at + 50]!r})"
            )

    # --- 2c. tables --------------------------------------------------------
    # Containment cannot see a row merged with its neighbour or split in two
    # (every word is still there, in order), so rows are checked directly:
    # the rows the BODY yields are re-derived above (narrative.rows), and what
    # is served must be exactly those, one paragraph per row, text equal to
    # the cells joined by " | ".
    problems += [f"table: {p}" for p in body.table_problems]
    if layout is not None:
        for n in getattr(layout, "heading_footnote_markers", ()):
            if n not in {m for m, _pg, _sz in body.positional_markers}:
                problems.append(f"the layout declares footnote {n} as a heading marker but no marker {n} was read")
    # The author's spaced dashes ("not - to") the scheme keeps are declared; the body must hold
    # exactly those, so a new one cannot slip through as a wrap artefact or the reverse.
    found_dashes = Counter(m.group() for ln in body.lines for m in SPACED_DASH.finditer(ln))
    for first, second in zip(body.lines, body.lines[1:]):  # a dash set at a line end ("do not -" / "also take")
        for m in SPACED_DASH.finditer(first + " " + second):
            if m.start() < len(first) < m.end() and m.group() in scheme.keep_spaced_dashes + scheme.wrapped_compounds:
                found_dashes[m.group()] += 1  # only a declared one: an undeclared break is an ordinary wrap
    if scheme.keep_spaced_dashes or scheme.wrapped_compounds or found_dashes:
        declared = Counter(scheme.keep_spaced_dashes + scheme.wrapped_compounds)
        if (scheme.keep_spaced_dashes or scheme.wrapped_compounds) and found_dashes != declared:
            problems.append(
                f"spaced dashes in the body differ from the scheme's declared list: "
                f"undeclared {dict(found_dashes - declared)}, declared but absent {dict(declared - found_dashes)}"
            )
    served_paras = {p.get("id"): p for a in articles for p in a.get("paragraphs") or []}
    derived_ids = {r.paragraph_id for r in narrative.rows}
    for r in narrative.rows:
        served = served_paras.get(r.paragraph_id)
        if served is None:
            problems.append(f"table row {r.paragraph_id} is in the body but not served (merged into another unit?)")
        elif (served.get("text") or "") != " | ".join(r.cells) or served.get("points"):
            problems.append(f"table row {r.paragraph_id}: served text is not its cells joined by ' | ' ({(served.get('text') or '')[:60]!r})")
    for a in articles:
        for p in a.get("paragraphs") or []:
            if re.fullmatch(r"s.*\.r\d+", p.get("id") or "") and p.get("id") not in derived_ids:
                problems.append(f"paragraph {p.get('id')} is shaped like a table row but the body has no such row")
    kinds = scheme.tables
    row_articles = {r.article_id: r for r in narrative.rows}
    for a in articles:
        kind = kinds.get(a.get("number") or a.get("title") or "")
        if kind is None:
            if a.get("id") in row_articles and kinds:
                problems.append(f"article {a.get('id')} holds table rows but the scheme does not declare its table kind")
            continue
        for r in (r for r in narrative.rows if r.article_id == a.get("id")):
            if len(r.cells) != 2 or not all(c.strip() for c in r.cells):
                problems.append(
                    f"table row {r.paragraph_id} has cells {r.cells!r}: a {kind} table is term | text, anything "
                    f"else is a matrix and needs a design decision"
                )
    derived_tables = {}
    for r in narrative.rows:
        derived_tables.setdefault((r.article_id, r.table), []).append(r.paragraph_id)
    recorded_tables = [(t.get("article"), t.get("table"), t.get("rows")) for t in extraction.get("tables") or []]
    if recorded_tables != [(a, t, ids) for (a, t), ids in derived_tables.items()]:
        problems.append("recorded tables differ from the rows the body yields")
    glossary = [
        {"term": r.cells[0], "text": r.cells[1], "citation_id": r.paragraph_id}
        for r in narrative.rows
        if len(r.cells) == 2 and kinds.get(next((x.get("number") or x.get("title") for x in articles if x.get("id") == r.article_id), "")) == "definition"
    ]
    if (data.get("definitions") or []) != glossary:
        problems.append("served definitions differ from the definition-table rows in the body")

    # The consolidation's marks: an end needs a start, and a start left open at the end of the region is
    # allowed only if the layout says the last span runs to the end. Then every served node's
    # Amendment records must be exactly those of the span it sits in, re-derived from the body.
    active = False
    orphans = 0
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            orphans += 1
        else:
            active = False
    if orphans != getattr(layout, "amendment_orphan_ends", 0):
        problems.append(f"{orphans} amendment marks end a span that was never started; the layout declares "
                        f"{getattr(layout, 'amendment_orphan_ends', 0)}")
    active = False
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            pass
        else:
            active = False
    if active and not (layout is not None and getattr(layout, "amendment_open_at_end", False)):
        problems.append("an amendment span is never closed (A1 without a following O) and the layout does not "
                        "declare amendment_open_at_end")
    for a in articles:
        for p in a.get("paragraphs") or []:
            for node in _walk_nodes(p):
                got = [x.get("ref") for x in node.get("amendments") or []]
                want = [narrative.amended_ids[node.get("id")]] if node.get("id") in narrative.amended_ids else []
                if got != want:
                    problems.append(f"{node.get('id')}: amendment records {got} do not match its marked span {want}")

    # --- 3. exclusions ----------------------------------------------------
    if body.unreviewed_repairs:
        problems.append(
            f"split-word candidates not reviewed (add to layout.word_repairs or layout.not_splits): "
            f"{body.unreviewed_repairs}"
        )
    # Known limit: repairs applied only to the emphasis lines (narrative_pdf.py, the table path) are not recorded in
    # body.word_repairs, so an entry that matches only there would be reported unused.
    declared = getattr(layout, "word_repairs", None) or ()
    applied = {a for a, _ in body.word_repairs}
    unused = sorted(e for e in declared if " ".join(re.split(r"[ +~]", e)) not in applied)
    if unused:
        problems.append(f"{data.get('id', '')}: declared word_repairs never applied (stale or mistyped): {unused}")
    # --- 2e. headings that must be served --------------------------------
    # A scheme may declare heading levels whose headings are always served as a title unit. A heading of
    # such a level that opened no article would be in the headings list and nowhere else: its words
    # served by nothing, with every other check clean.
    served_headings = set(narrative.article_heading.values())
    for i, level in enumerate(getattr(narrative, "heading_levels", [])):
        if level in getattr(scheme, "title_unit_levels", ()) and i not in served_headings:
            problems.append(f"heading {headings[i][:60]!r} (level {level}) is declared to be served as a title unit "
                            f"but opened no article, so its words are served nowhere")
    recorded = extraction.get("excluded") or {}
    if dict(recorded) != dict(body.exclusions):
        problems.append(f"recorded exclusions {dict(recorded)} differ from what extraction counted {dict(body.exclusions)}")
    for kind in body.exclusions:
        if kind not in GUIDANCE_EXCLUSION_KINDS:
            problems.append(f"exclusion kind {kind!r} is not a declared kind")
    if [list(r) for r in body.word_repairs] != [list(r) for r in extraction.get("word_repairs") or []]:
        problems.append("recorded word repairs differ from the extractor's")
    if layout is not None and (getattr(layout, "drawn_marker_lines", None) is not None or getattr(layout, "drawn_lists", ())):
        want = {"lines": layout.drawn_marker_lines, "lists": [list(x) for x in layout.drawn_lists]}
        if layout.drawn_paths:
            want["paths"] = {a: list(paths) for a, paths in layout.drawn_paths.items()}
            for anchor, paths in layout.drawn_paths.items():
                for path in paths:
                    if f"p{anchor}{path}" not in ids:
                        problems.append(f"declared drawn marker p{anchor}{path} not served")
        got = getattr(body, "drawn", None) or {}
        if layout.drawn_marker_lines is None:
            want["lines"] = got.get("lines")
        if got != want:
            problems.append(f"glyph-less marker lines/lists found {got}, the layout declares {want}")
        if (extraction.get("drawn_markers") or {}) != got:
            problems.append("recorded drawn markers differ from the extractor's")
    if body.wrapped_hyphens is not None and body.wrapped_hyphens != (extraction.get("wrapped_hyphens") or []):
        problems.append("recorded wrapped-hyphen joins differ from the extractor's")
    if layout is not None:
        pages = layout.last_page - layout.first_page + 1
        for kind in ("header_lines", "page_number_lines"):
            if kind == "header_lines" and not getattr(layout, "has_running_head", True):
                if body.exclusions.get(kind):
                    problems.append(f"header_lines: removed {body.exclusions.get(kind)}, the layout declares no running head")
                # and what was removed as furniture on each page must be nothing but its page number: a
                # head-like line recorded as furniture is a head the declaration says does not exist
                for page, lines in sorted((getattr(body, "furniture", None) or {}).items()):
                    # a page number, or a line the layout declares: a footer pattern (every page), or a
                    # decoration pattern on a declared decoration page (a cover sharing the page with the body)
                    declared = [re.compile(f) for f in getattr(layout, "footer_patterns", ())]
                    if page in getattr(layout, "decoration_pages", ()):
                        declared += [re.compile(d) for d in getattr(layout, "decoration_patterns", ())]
                    odd = [t for t in lines if not t.strip().isdigit() and not any(d.fullmatch(t) for d in declared)]
                    if odd:
                        problems.append(f"page {page}: furniture {odd[:3]} is not a page number, but the layout declares no running head")
                continue
            if kind == "header_lines" and getattr(layout, "positional_footnotes", False):
                # furniture is tagged, not matched by pattern: the region's count of furniture
                # lines other than the page number is declared in the layout, read off the PDF
                if body.exclusions.get(kind) != layout.furniture_lines:
                    problems.append(
                        f"header_lines: removed {body.exclusions.get(kind)} lines of tagged furniture, "
                        f"the layout declares {layout.furniture_lines}"
                    )
                continue
            expected = pages * (getattr(layout, "header_lines_per_page", 1) if kind == "header_lines" else 1)
            if kind == "header_lines" and not getattr(layout, "header_every_page", True):
                if getattr(layout, "header_lines", None) is None:
                    problems.append("the layout has no header on every page but does not declare header_lines")
                    continue
                expected = getattr(layout, "header_lines", None)
            if body.exclusions.get(kind) != expected:
                problems.append(
                    f"{kind}: removed {body.exclusions.get(kind)}, expected one per page ({pages})"
                    if expected == pages else
                    f"{kind}: removed {body.exclusions.get(kind)}, expected {expected} (declared in the layout)")
        if getattr(layout, "amendment_regions", ()):
            if getattr(layout, "amendment_marker_count", None) is None:
                problems.append("the layout has amendment regions but does not declare amendment_marker_count")
            elif body.exclusions.get("amendment_markers") != getattr(layout, "amendment_marker_count", None):
                problems.append(f"amendment_markers: removed {body.exclusions.get('amendment_markers')}, "
                                f"the layout declares {getattr(layout, "amendment_marker_count", None)}")
        declared = getattr(layout, "decoration_count", None)
        if declared is not None and body.exclusions.get("decoration_lines") != declared:
            problems.append(
                f"decoration_lines: removed {body.exclusions.get('decoration_lines')}, the layout declares {declared}"
            )
        if getattr(layout, "footnote_count", None) == 0 and (body.footnotes or body.exclusions.get("footnote_markers")):
            problems.append("the layout declares no footnotes but the extraction found some")
        cited_twice = 0  # a footnote the layout declares as cited more than once: each extra marker is one more removed
        for n in getattr(layout, "repeated_footnote_markers", ()):
            cited_twice += max(0, sum(1 for m, _pg, _sz in body.positional_markers if m == n) - 1)
        if layout.footnote_first is not None and body.exclusions.get("footnote_markers") - cited_twice != len(body.footnotes):
            problems.append("footnote markers removed do not equal footnotes found")
    return problems


# --- Netherlands (BWB toestand XML) -------------------------------------------

_NL_NUMBERING = {"nr", "lidnr", "li.nr", "label"}
_NL_REGIONS = ("intitule", "aanhef", "body", "annex", "footnote", "closing")


_NL_INLINE = frozenset({"nadruk", "intref", "extref", "redactie", "sup", "inf"})


def _nl_words(el, out, where):
    """Append the source text of `el` to `out` (a list of (fragment, where)),
    written independently of sources/nl/bwb.py. meta-data, numbering tags and
    graphics are dropped, a footnote leaves a marker, and every element that is
    not inline text starts and ends a word (so "G."+"Zalm" are two words but
    "artikel 3:9"+"," stay one). That boundary is the sentinel "\\x00", not a space:
    a punctuation mark that directly follows it belongs to the word before it
    (`</organisatie>, <naam>` reads "Financiën," not "Financiën ,")."""
    if el.tag in ("artikel", "bijlage"):
        where = f"{el.tag} {(el.findtext('kop/nr') or '').strip()}"
    block = el.tag not in _NL_INLINE
    if block:
        out.append(("\x00", where))
    out.append((el.text or "", where))
    for child in el:
        if child.tag == "noot":
            out.append((f" [noot {(child.findtext('noot.nr') or '').strip()}]", where))
        elif child.tag not in _NL_NUMBERING and child.tag not in ("meta-data", "plaatje", "noot.al"):
            _nl_words(child, out, where)
        out.append((child.tail or "", where))
    if block:
        out.append(("\x00", where))


def _nl_tokens(pieces):
    """[(word, where)] from fragments: split the joined text, mapping each word back to its fragment."""
    text, bounds = "", []
    for fragment, where in pieces:
        text += fragment
        bounds.append((len(text), where))
    from bisect import bisect_left

    ends = [e for e, _ in bounds]
    tokens, previous_end = [], 0
    for m in re.finditer(r"[^\s\x00]+", text):
        where = bounds[min(bisect_left(ends, m.start() + 1), len(bounds) - 1)][1]
        gap = text[previous_end:m.start()]
        if tokens and gap and set(gap) == {"\x00"} and m.group()[0] in ",.;:":
            tokens[-1] = (tokens[-1][0] + m.group(), tokens[-1][1])
        else:
            tokens.append((m.group(), where))
        previous_end = m.end()
    return tokens


def _nl_numbers(el, out):
    """Printed numbers in document order: structure, article, lid, list marker, bijlage."""
    from sources.nl.bwb import point_key

    for child in el:
        if child.tag == "meta-data":
            continue
        nr = None
        if child.tag in ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf", "artikel", "bijlage"):
            nr = (child.findtext("kop/nr") or "").strip()
        elif child.tag == "lid":
            nr = (child.findtext("lidnr") or "").strip()
        elif child.tag == "li":
            nr = point_key(child.findtext("li.nr") or "")
        if nr:
            out.append(nr)
        _nl_numbers(child, out)


def _nl_served_numbers(data):
    out = []

    def points(items):
        for p in items:
            if p.get("key"):
                out.append(p["key"])
            points(p.get("sub_points", []))

    def paragraph(p):
        if p.get("number"):
            out.append(p["number"])
        points(p.get("points", []))

    arts = {a["id"]: a for a in data.get("articles", [])}

    def walk(nodes):
        for item in nodes:
            if "article" in item:
                a = arts[item["article"]]
                out.append(a["number"])
                for p in a.get("paragraphs", []):
                    paragraph(p)
            else:
                if item.get("number"):
                    out.append(item["number"])
                walk(item["children"])

    walk(data.get("structure", []))
    for annex in data.get("annexes", []):
        if annex.get("printed_number"):
            out.append(annex["printed_number"])
        for part in annex.get("parts", []):
            points(part.get("items", []))
    return out


_NL_KINDS = ("heading", "text", "table", "continuation", "entry", "footnote")


def _nl_citation_problems(units):
    """Every label the gateway serves must be a citation a caller can type back: two different labels must not fold to
    the same citation (`sources/nl/labels.py::fold`: case, `tweede lid` / `lid 2`, `onderdeel` / `onder`, quotes), else
    typing one of them selects the other. The round trip itself (through `adapter.resolve` and `get`) is tested per
    document in sources/nl/tests/test_nl_documents.py."""
    from sources.nl import labels

    folded = {}
    for u in units:
        folded.setdefault(labels.fold(u["label"]), set()).add(u["label"])
    clash = sorted(sorted(group) for group in folded.values() if len(group) > 1)
    return [f"labels {group} are the same citation once case, ordinals and quotes are folded" for group in clash[:10]]


def _nl_remark_texts(root):
    """The BWB editorial remarks (`opmerkingen-inhoud`) of a toestand, counted straight from the XML."""
    return sorted(" ".join(" ".join(o.itertext()).split()) for o in root.iter("opmerkingen-inhoud"))


def _nl_remark_problems(root, data, units):
    """Every BWB remark is served (`notes`, on the node it belongs to) or the gate says so: the served texts must equal the
    source's, and every unit of an article must carry that article's remarks."""
    served = list(data.get("notes") or [])
    for a in data.get("articles", []):
        served += a.get("notes", [])
    annexes = data.get("annexes", [])
    for a in annexes:
        served += a.get("notes", [])

    def nodes(items):
        for n in items:
            if "article" not in n:
                yield n
                yield from nodes(n["children"])

    for n in nodes(data.get("structure", [])):
        served += n.get("notes", [])
    problems = []
    wanted = _nl_remark_texts(root)
    if sorted(served) != wanted:
        problems.append(f"BWB remarks: source has {len(wanted)}, output serves {len(served)} (or their words differ)")
    for a in data.get("articles", []):
        mine = [u for u in units if u["id"] == a["id"] or u["id"].startswith(a["id"] + "/")]
        if any(list(u.get("notes") or []) != a.get("notes", []) for u in mine):
            problems.append(f"article {a['id']}: its units do not all carry the article's BWB remarks")
    # the amending acts behind the not-yet-in-force articles (the only pending-amendment flag the toestand has) are all counted
    pending = Counter((el.get("bron", ""), el.get("inwerking", "")) for el in root.iter("artikel") if el.get("status") == "nogniet")
    recorded = Counter({(p["bron"], p["in_force_from"]): p["articles"] for p in data.get("pending_amendments", [])})
    if pending != recorded:
        problems.append(f"pending amending acts: source has {dict(pending)}, output records {dict(recorded)}")
    return problems


def _nl_leaf_problems(root, data):
    """A lid / li that is only an editorial "vervallen" note is marked `status` "vervallen", counted from the source."""
    def repealed(el):
        body = [c for c in el if c.tag not in ("meta-data", "li.nr", "lidnr")]
        if len(body) != 1 or body[0].tag != "al":
            return False
        reds = [c for c in body[0] if c.tag == "redactie"]
        return (len(reds) == 1 and len(body[0]) == 1 and not (body[0].text or "").strip()
                and "vervallen" in " ".join("".join(reds[0].itertext()).split()).lower()
                and (reds[0].tail or "").strip() in ("", ".", ";", ","))

    wanted = sum(1 for el in root.iter() if el.tag in ("lid", "li") and repealed(el))

    def served(points):
        return sum((p.get("status") == "vervallen") + served(p.get("sub_points", [])) for p in points)

    got = 0
    for a in data.get("articles", []):
        for p in a["paragraphs"]:
            got += (p.get("status") == "vervallen") + served(p.get("points", []))
    for annex in data.get("annexes", []):
        for part in annex["parts"]:
            got += served(part["items"])
    return [] if wanted == got else [f"repealed leden/items: source has {wanted}, output marks {got} as vervallen"]


def _nl_definition_problems(root, data, units):
    """A definition is cited by its term and must be served whole: for each definition site in the source (a lid-less
    article's `al` led by an emphasised term, with the lists and the closing words that follow it up to the next
    definition; or a keyless list item of a lid led by one), the words of the units cited by that term equal the words of
    the whole site. Catches a closing clause orphaned from its definition (Wft 1:1 "dochteronderneming")."""
    from sources.nl import bwb, labels

    problems = []

    def words(*els):
        pieces = []
        for el in els:
            _nl_words(el, pieces, "definition")
        return [w for w, _ in _nl_tokens(pieces)]

    def served(label):
        return [w for u in units if u["label"] == label or label in u.get("ancestor_refs", ())
                for w in " ".join(str(u.get("text") or "").split("|")).split()]

    twins = Counter(a.findtext("kop/nr") for a in root.iter("artikel"))
    for art in root.iter("artikel"):
        number = (art.findtext("kop/nr") or "").strip()
        if twins[number] > 1 or any(c.tag == "lid" for c in art):
            continue
        label = labels.article_label(number)
        kids = [c for c in art if c.tag not in ("kop", "meta-data")]
        site = None
        sites = []
        for kid in kids:
            term = bwb.Walker.term_of(kid) if kid.tag == "al" else ""
            if term:
                site = [term, [kid]]
                sites.append(site)
            elif site is not None and kid.tag in ("lijst", "al", "table"):
                site[1].append(kid)
            else:
                site = None
        for term, els in sites:
            want, got = words(*els), served(labels.definition_label(label, term))
            if want != got:
                problems.append(f"definition {term!r} of {label}: the units cited by its term do not hold the whole definition "
                                f"({len(want)} source words, {len(got)} served; first source word not served: "
                                f"{next((w for w in want if w not in got), None)!r})")
    return problems[:20]


def _nl_defect_problems(root, data, structure_tags):
    """The known defects of the BWB text (sources/nl/source_defects.py) equal the ones found in the toestand, both ways,
    for the current consolidation of a document (a dated toestand has the defects of its own date, not claimed)."""
    from sources.nl import bwb, source_defects

    doc = data["document"]["id"]
    if (data["document"].get("toestand") or {}).get("dated_request"):
        return []
    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    numbers = {(a.findtext("kop/nr") or "").strip().lower() for a in root.iter("artikel")}
    found = set()
    for annex in body.iter("bijlage"):
        nr = (annex.findtext("kop/nr") or "").strip() or bwb.Walker.derived_number(annex)
        name = f"bijlage {nr}" if nr else "bijlage"
        for al in annex.iter("al"):
            match = bwb._ENTRY.match(" ".join("".join(al.itertext()).split()))
            if match:
                number = re.sub(r"^artikel\s+", "", match.group(0), flags=re.I).strip().lower()
                if number not in numbers:
                    found.add(("bijlage_names_missing_article", f"{name}: {number}"))

    def empty(el):
        for child in el:
            if child.tag in structure_tags:
                if child.get("status", "goed") == "goed" and not any(True for _ in child.iter("artikel")):
                    kop = child.find("kop")
                    yield f"{bwb.HEADING_LABEL[child.tag]} {(kop.findtext('nr') or '').strip()}".strip()
                yield from empty(child)

    for part in body:
        if part.tag in ("wettekst", "regeling-tekst"):
            found |= {("empty_heading", s) for s in empty(part)}
    declared = source_defects.declared(doc)
    problems = [f"source defect not declared in sources/nl/source_defects.py: {kind} {subject!r}" for kind, subject in sorted(found - declared)]
    # a document with no recorded toestand (an in-memory slice in a test) is not a whole consolidation: it cannot be missing a defect
    if (data["document"].get("toestand") or {}).get("toestand_id"):
        problems += [f"declared source defect no longer in the source (delete it): {kind} {subject!r}" for kind, subject in sorted(declared - found)]
    return problems


def check_nl_document(root, data, units) -> list[str]:
    """Every word of a BWB toestand must be served, in order, and nothing else.

    `root` is the parsed toestand XML, `data` the output JSON, `units` what
    `gateway.adapters.nl.provisions()` serves for it. Per region (intitule,
    aanhef, body, annex, footnotes, closing) the ordered word sequence of the
    source is compared with the ordered words of the served units: stronger than
    containment, it also sees dropped, invented, duplicated and reordered words.
    The numbers (articles, leden, list markers, headings, bijlagen) are compared
    as a second ordered sequence, and the counts of articles, leden, headings,
    repealed / not-yet-in-force articles and graphics are reconciled. Ids must be
    unique, every unit labelled, and every label (citation) borne by one node only.

    Does NOT prove: that the structure (which lid a list belongs to) is the
    source's rather than a plausible one with the same words in the same order;
    that divisie numbers (carried only in labels) are right; that BWB's own
    consolidation is correct. Whitespace and non-breaking spaces are ignored.
    """
    problems = []
    ids = [u["id"] for u in units]
    if not units:
        problems.append("document serves NO units at all")
    problems += [f"duplicate unit id {i!r}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [f"unit {u['id']!r} has no label" for u in units if not u.get("label")]
    # A label is a citation: one label, one node. A node served in pieces (lead text, then its
    # closing words) and an article's own heading unit share the node's label by design.
    article_ids = {a["id"] for a in data.get("articles", [])}
    # Two categories of unit may carry the label of the node they belong to, and no others: the closing words of a node
    # served in pieces (`kind` "continuation"), and an article's own heading unit (id == article id). Both are declared
    # by `kind`; any other repeated label is two citations for two nodes.
    problems += [f"unit {u['id']!r} has no known kind ({u.get('kind')!r})" for u in units if u.get("kind") not in _NL_KINDS]
    labelled = Counter(u["label"] for u in units if u.get("label") and u.get("kind") != "continuation" and u["id"] not in article_ids)
    problems += [f"label {label!r} is shared by {n} units" for label, n in sorted(labelled.items()) if n > 1]
    problems += [f"unit {u['id']!r} is a closing piece but not a /closing unit" for u in units if (u.get("kind") == "continuation") != u["id"].endswith("/closing")]
    problems += _nl_citation_problems(units)
    problems += [f"unit without id: {u.get('label')!r}" for u in units if not u.get("id")]

    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    if body is None:
        return problems + ["source has no wet-besluit/regeling"]

    def region_of(tag):
        return {"aanhef": "aanhef", "wettekst": "body", "regeling-tekst": "body", "bijlage": "annex",
                "wetsluiting": "closing", "regeling-sluiting": "closing"}.get(tag)

    pieces = {r: [] for r in _NL_REGIONS}
    _nl_words(wetgeving.find("intitule"), pieces["intitule"], "intitule")
    for child in body:
        region = region_of(child.tag)
        if region:
            _nl_words(child, pieces[region], child.tag)
    for note in root.iter("noot"):
        for al in note.findall("noot.al"):
            _nl_words(al, pieces["footnote"], f"noot {(note.findtext('noot.nr') or '').strip()}")
    source = {r: _nl_tokens(p) for r, p in pieces.items()}

    for region in _NL_REGIONS:
        served = [w for u in units if u.get("region") == region for w in " ".join(str(u.get("text") or "").split("|")).split()]
        wanted = source[region]
        if [w for w, _ in wanted] == served:
            continue
        n = next((i for i, (w, _) in enumerate(wanted) if i >= len(served) or served[i] != w), len(wanted))
        near = wanted[n][1] if n < len(wanted) else (wanted[-1][1] if wanted else "start")
        problems.append(
            f"{region}: served words differ from the source at word {n} (near {near}): "
            f"source {[w for w, _ in wanted[max(n - 3, 0):n + 5]]} vs served {served[max(n - 3, 0):n + 5]} "
            f"({len(wanted)} source words, {len(served)} served)"
        )

    wanted_numbers, served_numbers = [], _nl_served_numbers(data)
    _nl_numbers(body, wanted_numbers)
    if wanted_numbers != served_numbers:
        n = next((i for i, w in enumerate(wanted_numbers) if i >= len(served_numbers) or served_numbers[i] != w), len(wanted_numbers))
        problems.append(
            f"numbering differs at item {n}: source {wanted_numbers[max(n - 2, 0):n + 3]} "
            f"vs served {served_numbers[max(n - 2, 0):n + 3]}"
        )

    structure_tags = ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf")

    def count_nodes(nodes):
        return sum(1 + count_nodes(n["children"]) for n in nodes if "article" not in n)

    articles = data.get("articles", [])
    checks = {
        "artikel": (sum(1 for _ in body.iter("artikel")), len(articles)),
        "lid": (sum(1 for _ in body.iter("lid")), sum(1 for a in articles for p in a["paragraphs"] if p["number"])),
        "structure headings": (sum(1 for t in structure_tags for _ in body.iter(t)), count_nodes(data.get("structure", []))),
        "bijlage": (sum(1 for _ in body.iter("bijlage")), len(data.get("annexes", []))),
        "vervallen artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "vervallen"),
            sum(1 for a in articles if a["type"] == "vervallen"),
        ),
        "nog niet in werking artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "nogniet"),
            sum(1 for a in articles if a["type"] == "nog_niet_in_werking"),
        ),
        "graphics": (sum(1 for _ in root.iter("plaatje")), len(data.get("graphics_omitted", []))),
    }
    problems += [f"{what}: source has {a}, output has {b}" for what, (a, b) in checks.items() if a != b]
    problems += _nl_remark_problems(root, data, units)
    problems += _nl_leaf_problems(root, data)
    problems += _nl_definition_problems(root, data, units)
    problems += _nl_defect_problems(root, data, structure_tags)
    return problems
