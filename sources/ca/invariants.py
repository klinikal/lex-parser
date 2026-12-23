"""The gate for a parsed Justice Canada LIMS document: `check_ca_document(root, data)`."""

import re

from sources.ca.definitions import inline_terms, is_repealed_text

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
