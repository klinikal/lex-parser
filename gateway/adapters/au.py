"""Australia adapter: cached Federal Register output -> flat provisions.

Reads only. document_id is the slug ("C2006A00169"; a point-in-time version is
its own document, "C2006A00169@2024-06-01"). `resolve` is offline: it accepts a
title id, a URL, a compilation register id or a title name, the last two only
when a cached document matches. `documents()` lists current text only.

Every provision carries `kind`: operative | simplified_outline | note | example |
penalty | table | form | heading | title, so a caller can refuse to cite an
explanatory unit as the law. `warnings(document_id)` returns what a caller must
know before treating the text as current (see below).
"""

import json
from collections import Counter

from common.paths import OUTPUT_DIR
from gateway.schema import mark_descendants, place, provision
from sources.au.resolve import UnresolvableReference, parse_reference, slug_for

NAME = "au"
LAYERS = ("legislation", "rules")  # the first is the default; layer_of tells the rest
CAPABILITIES = frozenset({"get", "search", "define", "validate", "ingest"})

AU_OUTPUT_DIR = OUTPUT_DIR / "au"


def _path_for(document_id):
    return AU_OUTPUT_DIR / f"{document_id}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(AU_OUTPUT_DIR.glob("*.json")) if AU_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


# Legislative instruments made by a regulator: the AML/CTF Rules 2025 (AUSTRAC) and an APRA prudential standard
# determination.
REGULATOR_RULES = frozenset({"F2025L01026", "F2026L00475"})
# Instruments made by the Governor-General (regulations). Every Act (an id starting `C`) is legislation. A legislative
# instrument (`F...`) in neither set is unclassified: layer_of raises until someone reads who made it.
GOVERNMENT_INSTRUMENTS = frozenset({"F2001B00274"})


def layer_of(document_id):
    if str(document_id).startswith("C") or document_id in GOVERNMENT_INSTRUMENTS:
        return "legislation"
    if document_id in REGULATOR_RULES:
        return "rules"
    raise ValueError(f"au instrument {document_id!r} has no layer: add it to GOVERNMENT_INSTRUMENTS or REGULATOR_RULES "
                     "in gateway/adapters/au.py after reading who made it")


def documents():
    if not AU_OUTPUT_DIR.exists():
        return []
    return sorted(p.stem for p in AU_OUTPUT_DIR.glob("*.json") if "@" not in p.stem)


def _cached():
    """(document id, its `document` header) for every cached file, from the index when it can say."""
    from gateway import index  # not at import: the index imports the registry, which imports this module

    known = index.facts(NAME)
    if known is not None:
        yield from known.items()
        return
    if not AU_OUTPUT_DIR.exists():
        return
    for path in sorted(AU_OUTPUT_DIR.glob("*.json")):
        try:
            yield path.stem, json.loads(path.read_text(encoding="utf-8"))["document"]
        except (ValueError, KeyError):
            continue


def facts(document_id):
    """What resolve() needs from a document: its register id and title."""
    header = document(document_id)["document"]
    return {"register_id": header.get("register_id"), "title": header.get("title", "")}


def resolve(ref):
    try:
        parsed = parse_reference(ref)
    except UnresolvableReference:
        return None
    if parsed.kind == "title_id":
        return slug_for(parsed.value, parsed.date), None
    for slug, doc in _cached():
        if "@" in slug:
            continue
        if parsed.kind == "register_id" and doc.get("register_id") == parsed.value:
            return slug, None
        if parsed.kind == "name" and doc.get("title", "").lower() == parsed.value.lower():
            return slug, None
    return None


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def warnings(document_id):
    """Messages a reader must see before relying on this text as the law in force."""
    data = document(document_id)
    if data is None:
        return []
    doc = data["document"]
    out = ["AU does not compute terms_used. Defined terms may appear even when the list is empty."]
    if doc.get("has_commenced_unincorporated_amendments"):
        out.append(
            "An amendment has commenced but is not yet in any compilation: compilation "
            f"{doc['compilation_number']} ({doc['start']}) is NOT the law in force today."
        )
    history = doc.get("amendment_history") or {}
    if history.get("uncommenced_amendments") or history.get("uncommenced_not_attached"):
        out.append(
            f"{history.get('uncommenced_amendments', 0)} amendment-history entries on these provisions "
            "(`commenced: false`) are amendments that have NOT yet commenced: the compilation text does not "
            "reflect them (the Register underlines them in the endnotes). "
            f"{history.get('uncommenced_not_attached', 0)} more are for provisions not yet in the text."
        )
    if doc.get("requested_date"):
        out.append(f"Point-in-time version: the compilation in force on {doc['requested_date']}, not the current text.")
    if not doc.get("authoritative"):
        out.append(
            "Parsed from the Word rendering; the Register authorises the PDF of the same register id "
            f"({doc['register_id']}), which is {'authorised' if doc.get('pdf_is_authorised') else 'NOT authorised'}."
        )
    return out


def _unit(document_id, node_id, label, text, url, kind, extra):
    return provision(NAME, document_id, node_id, label, text, url, kind=kind, **extra)


def _notes(notes, owner_label, document_id, url, out, extra):
    notes = notes or []
    names = [note.get("label") or note["type"] for note in notes]
    counts = Counter(names)
    occurrences = Counter()
    for note, name in zip(notes, names):
        label = f"{owner_label}, {name}"
        if counts[name] > 1:
            occurrences[name] += 1
            label += f", occurrence {occurrences[name]}"
        out.append(_unit(document_id, note["id"], label, note["text"], url, note["type"], extra))


def _node(node, document_id, url, out, extra, closing):
    kind = node.get("kind", "operative")
    label = node.get("label") or node["id"]
    children = node.get("sub_points") or node.get("points") or []
    # the italic SubsectionHead printed above a subsection is not part of its text: it is its own field, so a
    # quote taken from `text` is the Act's words ("Exceptions Subsections (1) and (2) ..." was never printed)
    text = node.get("text", "")
    if not children:
        text = " ".join(t for t in (text, node.get("trailing_text", "")) if t)
    unit_extra = {**extra, "heading": node["heading"]} if node.get("heading") else extra
    out.append(_unit(document_id, node["id"], label, text, url, kind, unit_extra))
    start = len(out)
    between = {}
    interstitial = node.get("interstitial") or []
    for k, item in enumerate(interstitial, 1):
        between.setdefault(item["after"], []).append((k, item["text"]))
    for child in children:
        _node(child, document_id, url, out, extra, closing)
        # words the node owns that were printed between two of its children ("if:"), where they were printed
        for k, text_between in between.pop(child["id"], []):
            citation = f"{label}, continuation" + (f" {k}" if len(interstitial) > 1 else "")
            out.append(_unit(document_id, f"{node['id']}-cont-{k}", citation, text_between, url, kind, extra))
    if children and node.get("trailing_text"):
        out.append(_unit(document_id, node["id"] + "-closing", f"{label}, closing words", node["trailing_text"], url, kind, extra))
    _notes(node.get("notes"), label, document_id, url, out, extra)
    mark_descendants(out, start, node)


def provisions(document_id):
    data = document(document_id)
    return None if data is None else provisions_of(data, document_id)


def provisions_of(data, document_id):
    """The served units of one parsed document (also what the AU gate reads headings from)."""
    doc = data["document"]
    url = doc.get("source_url")
    extra = {"register_id": doc.get("register_id"), "start": doc.get("start")}
    articles = {a["id"]: a for a in data["articles"]}
    annexes = {a["id"]: a for a in data["annexes"]}
    out = []
    in_annex = False
    for entry in data["outline"]:
        kind = entry["kind"]
        if kind == "structure" and not in_annex:
            # a Chapter/Part/Division/Subdivision heading in the body: a citable title unit with its own text
            # a Division's label names its Part ("Part 7.9, Division 3"): the bare number repeats from Part to Part
            label = entry.get("path") or entry["label"]
            start = len(out)
            out.append(_unit(document_id, entry["id"], label, f"{entry['label']}\u2014{entry['title']}" if entry.get("title") else entry["label"],
                             url, "title", extra))
            _notes(entry.get("notes"), label, document_id, url, out, extra)
            place(out[start:], entry.get("title"), entry.get("ancestry", ()))
        elif kind == "article":
            article = articles[entry["id"]]
            start = len(out)
            out.append(_unit(document_id, article["id"], article["label"], article["title"], url,
                             "title", {**extra, "repealed": article.get("repealed", False)}))
            for paragraph in article["paragraphs"]:
                _node(paragraph, document_id, url, out, extra, None)
            _notes(article.get("notes"), article["label"], document_id, url, out, extra)
            mark_descendants(out, start + 1, article)
            place(out[start:], article.get("title"), article.get("ancestry", ()))
        elif kind == "annex":
            in_annex = True
            annex = annexes[entry["id"]]
            annex_start = len(out)
            out.append(_unit(document_id, annex["id"], annex["label"], annex["title"], url, "title", extra))
            _notes(annex.get("notes"), annex["label"], document_id, url, out, extra)
            for row_no, row in enumerate(annex.get("data_table") or [], 1):
                label = f"{annex['label']}, table row {row_no}"
                out.append(_unit(document_id, f"{annex['id']}-row-{row_no}", label, " | ".join(row), url, "table_row", extra))
            for part in annex["parts"]:
                if part.get("heading") or part.get("title"):
                    # a schedule item's heading ("1  Definitions") or the Part/Form heading a part sits under
                    out.append(_unit(document_id, part["id"], part["label"], part.get("heading") or part["title"], url, "title", extra))
                start = len(out)
                for item in part["items"]:
                    _node(item, document_id, url, out, extra, None)
                _notes(part.get("notes"), part["label"], document_id, url, out, extra)
                mark_descendants(out, start, part)
            place(out[annex_start:], annex.get("title"), [*annex.get("ancestry", ()), annex["label"]])
    return out


def definitions(document_id=None):
    data = document(document_id) if document_id else None
    return list(data.get("definitions", [])) if data else []


def ingest(ref, force=False):
    """Network. Imported lazily so reading the cache never pulls in the fetch stack."""
    from sources.au.ingest import ingest as au_ingest

    return au_ingest(ref, force=force)
