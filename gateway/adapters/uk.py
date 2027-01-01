"""UK adapter: cached legislation.gov.uk output -> flat provisions.

Reads only. Unlike the EU adapter there is one output directory and one
naming scheme, and each document carries its own metadata block — so the
URL comes from the source rather than being constructed.

document_id is the slug id ("uksi/2017/752"), not the file stem
("uksi-2017-752"), because that is what a caller cites and what
sources.uk.resolve produces. A point-in-time version is its own document,
addressed "ukpga/2007/3@2026-03-01"; the bare id is always the current text.

documents() lists current text only, so unscoped search/define and the
sources count never mix in historical versions. A dated version is still
read by its own id (get, validate), which does not go through documents().
"""

import json
import re
from functools import lru_cache

from common.paths import OUTPUT_DIR, SOURCE_DIR
from gateway.names import title_key as _title_key
from gateway.names import titles as _titles
from gateway.schema import mark_descendants, place, provision
from sources.uk.resolve import UnresolvableReference
from sources.uk.resolve import resolve as uk_resolve

NAME = "uk"
LAYERS = ("legislation",)  # what every document of this source is (gateway/README.md, "Layers")
BARE_KINDS = ("article", "regulation", "section", "rule")  # what a bare number in provision= means here (verbs._bare_number)
CAPABILITIES = frozenset({"get", "search", "define", "validate", "ingest"})

UK_OUTPUT_DIR = OUTPUT_DIR / "uk"


def _path_for(document_id):
    return UK_OUTPUT_DIR / f"{document_id.replace('/', '-')}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(UK_OUTPUT_DIR.glob("*.json")) if UK_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


def documents():
    if not UK_OUTPUT_DIR.exists():
        return []
    return sorted(
        path.stem.replace("-", "/", 2) for path in UK_OUTPUT_DIR.glob("*.json") if "@" not in path.stem
    )


def resolve(ref):
    try:
        _url, slug = uk_resolve(ref)
    except UnresolvableReference:
        return None
    return slug.replace("-", "/", 2), None


def resolve_loose(ref):
    """A cached UK document named by its exact title (`Financial Services and Markets Act 2000`).

    Tried by the registry only after every adapter has declined `ref` as typed, so it never changes
    what already resolves. Exact title only (case, spacing, a leading "The" and a final "." ignored),
    never a prefix. Current texts only (a point-in-time copy shares its act's title). Not guessed
    when ANY other cached document of a source that records a document title (Irish, Australian, ...; not EU or FCA, whose acts are cited by number or chapter), or a second UK one,
    carries the same title, nor for a title Ireland claims by name."""
    from sources.ie.resolve import AMBIGUOUS_TITLES

    wanted = _title_key(ref)
    if not wanted or wanted in AMBIGUOUS_TITLES:
        return None
    holders = _titles().get(wanted, [])
    return (holders[0][1], None) if len(holders) == 1 and holders[0][0] == NAME else None


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


_CONTAINERS = {"Part", "Chapter", "Pblock", "PsubBlock", "P1group", "Schedules", "Schedule", "ScheduleBody"}
_HEADINGS = {"Title", "Number", "Subtitle", "TitleBlock", "Reference", "Pnumber"}
_SOURCE_META = {}  # xml path -> ((mtime_ns, size), (metadata dates, every top-level provision repealed))


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _repealed(element):
    """A provision CLML marks Status="Repealed", or a container whose every provision is so marked. A provision that
    is only dot fill with no CLML status is not repealed here."""
    if element.get("Status") == "Repealed":
        return True
    kids = [k for k in element if _local(k.tag) not in _HEADINGS]
    return _local(element.tag) in _CONTAINERS and bool(kids) and all(_repealed(k) for k in kids)


def _source_facts(document_id):
    """(ISO dates the CLML metadata states, whether every top-level provision is marked repealed or None when
    there is no source file) from the cached XML, read once per process and file version."""
    import xml.etree.ElementTree as ET

    path = SOURCE_DIR / "uk" / f"{document_id.replace('/', '-')}.xml"
    if not path.is_file():
        return {}, None
    stat = path.stat()
    held = _SOURCE_META.get(path)
    if held is None or held[0] != (stat.st_mtime_ns, stat.st_size):
        root = ET.parse(path).getroot()
        dates = {}
        for tag, key in (("Made", "made_date"), ("Laid", "laid_date")):
            found = next((e for e in root.iter() if _local(e.tag) == tag and e.get("Date")), None)
            if found is not None:
                dates[key] = found.get("Date")
        enacted = next((e.get("Date") for e in root.iter() if _local(e.tag) == "EnactmentDate" and e.get("Date")), None)
        if enacted:
            dates["enacted_date"] = enacted
        into = next((e for e in root.iter() if _local(e.tag) == "ComingIntoForce"), None)
        stated = next((e.get("Date") for e in into.iter() if e.get("Date")), None) if into is not None else None
        if stated:
            dates["coming_into_force_date"] = stated
        body = next((e for e in root if _local(e.tag) in ("Primary", "Secondary", "EURetained")), None)
        parts = [k for k in body if _local(k.tag) in ("Body", "Schedules", "EUBody")] if body is not None else []
        top = [k for part in parts for k in part if _local(k.tag) not in _HEADINGS]
        held = _SOURCE_META[path] = ((stat.st_mtime_ns, stat.st_size), (dates, bool(top) and all(map(_repealed, top))))
    return held[1]


def facts(document_id):
    """The document facts the index keeps (gateway/README.md, "Document facts"); absent when not stated.

    `made`, `laid` and `coming_into_force` are the prose the output holds; `made_date`, `laid_date` and
    `coming_into_force_date` (and `enacted_date` for an Act, from `EnactmentDate`) are the ISO dates the CLML metadata states, from the cached source XML.
    `all_provisions_repealed` is a derivation, not a source statement: true only when the source XML is cached,
    every top-level provision in it is marked Status="Repealed" (or is a container of such) and the output has no
    recitals. The preliminary text (title, long title, enacting words) is not a provision and is not counted."""
    data = document(document_id)
    if data is None:
        return {}
    header = data.get("document") or {}
    dates, repealed = _source_facts(document_id)
    found = {"title": header.get("title"), "type": header.get("type"), "made": header.get("made"),
             "laid": header.get("laid"), "coming_into_force": header.get("coming_into_force"), **dates,
             "valid_date": header.get("valid_date"), "source_url": header.get("source_url"),
             "all_provisions_repealed": True if repealed and not data.get("recitals") else None,
             "unapplied_effects": _unapplied_counts(data.get("unapplied_effects"))}
    return {k: v for k, v in found.items() if v not in (None, "")}


def _unapplied_counts(summary):
    """The counts of a document's unapplied effects, None when it has none. `document_wide` and `unplaced` count
    the effects no unit carries: they name no provision, or one that is not in the text."""
    if not summary or not summary.get("count"):
        return None
    return {**{key: summary[key] for key in ("as_at", "count", "in_force", "pending", "undated")},
            "document_wide": len(summary["document_wide"]),
            "unplaced": len({e["effect_id"] for e in summary["unplaced"]})}


def _full_text(node):
    return " ".join(t for t in (node.get("text", ""), node.get("trailing_text", "")) if t)


def _all_ids(tree):
    """Every string `id` anywhere in the parsed document."""
    if isinstance(tree, dict):
        found = {tree["id"]} if isinstance(tree.get("id"), str) else set()
        for value in tree.values():
            found |= _all_ids(value)
        return found
    if isinstance(tree, list):
        return set().union(set(), *(_all_ids(v) for v in tree))
    return set()


def _closing_id(node_id, taken):
    """`<id>-closing`, extended (-2, -3, ...) while a real or earlier id holds it."""
    candidate, n = f"{node_id}-closing", 1
    while candidate in taken:
        n += 1
        candidate = f"{node_id}-closing-{n}"
    taken.add(candidate)
    return candidate


def _is_text(value):
    """False for empty text and for dot-fill (dots, spaces, ellipsis only).

    Dot-fill (". . . .") is the placeholder left where text was repealed:
    typography standing in for removed words, so it is not served. Any other
    string is served, whether or not it has a letter or digit in it.
    """
    return bool(value) and not re.fullmatch(r"[\s.\u2026]*", value)


def _text_id(annex_id, n, taken):
    """`<annex id>-text-<n>` for the n-th part's prose, extended while taken."""
    candidate, k = f"{annex_id}-text-{n}", 1
    while candidate in taken:
        k += 1
        candidate = f"{annex_id}-text-{n}-{k}"
    taken.add(candidate)
    return candidate


def describe_units(document_id, units):
    """Warnings for each answer that holds a unit with an amendment enacted but not yet in force, or one the
    publisher has recorded as an unapplied effect (in the text's own words not yet)."""
    warnings = []
    if any(u.get("status") in ("repeal_pending", "insertion_pending", "amended_pending") for u in units):
        warnings.append("Some units carry an amendment enacted but not yet in force (status repeal_pending, "
                        "insertion_pending or amended_pending): text is the wording in force now; pending_text / "
                        "pending_title (or the insertion_pending unit) is the wording once it commences. "
                        "Check status before quoting.")
    if any(u.get("unapplied_effects") for u in units):
        warnings.append("Some units carry unapplied_effects: amendments the publisher has recorded but not yet folded "
                        "into the text served. status in_force means in force and not in these words; pending "
                        "commences after the date they were judged on (the day the copy was made; a dated version's own "
                        "date, so check whether it has commenced since); undated means the publisher gave no date; exact false means it is on words "
                        "inside this unit. The text shown is the publisher's revised text.")
    return {"warnings": warnings} if warnings else {}


def _wide(effects, parent_id):
    """The effects of a whole article or schedule as copies for its child units: each says where it came from
    (`inherited_from`), and `effect_id` is the key to count them by."""
    return [{**e, "inherited_from": parent_id} for e in effects or []]


def _own(owners, where, unit_id):
    """Record that the field `where` is served by unit `unit_id` (several, if ids repeat)."""
    if owners is not None:
        owners.setdefault(where, []).append(unit_id)


def _status(node, inherited=""):
    """A unit's legislative status as `provision()` extras: its own, else its parent's.

    A repealed article's paragraphs are as repealed as the article, so a caller
    reading one unit (a search hit, a `get` of "regulation 45B(1)") is told. `amended_pending`
    is the exception: it says words in THIS unit's text are substituted, so a sub-unit
    whose own text is unchanged does not inherit it (sources/uk/README.md)."""
    status = node.get("status") or ("" if inherited == "amended_pending" else inherited)
    extra = {"status": status} if status else {}
    if node.get("pending_text"):  # the unit's own wording once a pending substitution commences (never inherited)
        extra["pending_text"] = node["pending_text"]
    if node.get("unapplied_effects"):  # the unit's own, never inherited
        extra["unapplied_effects"] = node["unapplied_effects"]
    return extra


def _add_node(node, children, document_id, url, out, taken, owners=None, inherited=""):
    """Emit a node, its descendants, then its closing words.

    A node with children serves its lead-in alone, and its trailing_text
    follows the last descendant as "<id>-closing" — statute order. A leaf has
    nothing to come after, so its text and trailing_text stay joined.
    """
    label = node.get("label") or node["id"]
    extra = _status(node, inherited)
    _own(owners, node["id"] + ".text", node["id"])
    if not children:
        _own(owners, node["id"] + ".trailing_text", node["id"])
        if extra.get("pending_text"):  # served text is text + trailing_text: so is the pending wording
            extra["pending_text"] = _full_text({**node, "text": node["pending_text"]})
        out.append(provision(NAME, document_id, node["id"], label, _full_text(node), url, **extra))
        return
    out.append(provision(NAME, document_id, node["id"], label, node.get("text", ""), url, **extra))
    start = len(out)
    # amended_pending is not passed down: the children take what this unit itself inherited (a repealed grandparent)
    below = node.get("status") or inherited
    _add_points(children, document_id, url, out, taken, owners, inherited if below == "amended_pending" else below)
    if node.get("trailing_text"):
        closing = _closing_id(node["id"], taken)
        _own(owners, node["id"] + ".trailing_text", closing)
        out.append(provision(NAME, document_id, closing, label, node["trailing_text"], url,
                             **{k: v for k, v in extra.items() if k not in ("pending_text", "unapplied_effects")}))
    mark_descendants(out, start, node)


def _add_points(points, document_id, url, out, taken, owners=None, inherited=""):
    for point in points:
        _add_node(point, point.get("sub_points", []), document_id, url, out, taken, owners, inherited)


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id)[0]


def _build(data, document_id):
    """(units, owners): the flat units and, per parser field, the unit id(s) serving it."""
    owners = {}
    url = (data.get("document") or {}).get("source_url")
    out = []
    taken = _all_ids(data)
    # UK instruments have no recitals; the loop is a no-op but keeps this
    # adapter shaped identically to the EU one.
    for recital in data.get("recitals", []):
        for key in ("text", "trailing_text"):
            _own(owners, recital["id"] + "." + key, recital["id"])
        out.append(
            provision(NAME, document_id, recital["id"], f"Recital {recital['number']}", _full_text(recital), url)
        )
    for article in data.get("articles", []):
        start = len(out)
        for paragraph in article.get("paragraphs", []):
            if article.get("unapplied_effects"):  # an effect on the whole article is shown on each of its paragraphs
                paragraph = {**paragraph, "unapplied_effects": _wide(article["unapplied_effects"], article["id"]) + paragraph.get("unapplied_effects", [])}
            _add_node(
                paragraph, paragraph.get("points", []), document_id, url, out, taken, owners,
                article.get("status", ""),
            )
        # Prose after the article's last paragraph with no provision of its own.
        if _is_text(article.get("trailing_text")):
            label = article.get("label") or article["id"]
            closing = _closing_id(article["id"], taken)
            _own(owners, article["id"] + ".trailing_text", closing)
            out.append(
                provision(NAME, document_id, closing, label, article["trailing_text"], url, **{k: v for k, v in _status(article).items() if k not in ("pending_text", "unapplied_effects")})
            )
        if article.get("unapplied_effects") and not article.get("paragraphs"):
            # no paragraph to carry it: the article is served as a unit of its own so the effect is never dropped
            out.append(provision(NAME, document_id, article["id"], article.get("label") or article["id"],
                                 "", url, **_status(article)))
        mark_descendants(out, start, article)
        place(out[start:], article.get("title"))
        if article.get("pending_title"):  # the heading these units sit under, once a pending substitution commences
            for unit in out[start:]:
                unit["pending_title"] = article["pending_title"]
    for annex in data.get("annexes", []):
        start = len(out)
        for n, part in enumerate(annex.get("parts", []), 1):
            items = part.get("items", [])
            if annex.get("unapplied_effects"):  # an effect on the whole schedule is shown on each of its top-level items
                items = [{**i, "unapplied_effects": _wide(annex["unapplied_effects"], annex["id"]) + i.get("unapplied_effects", [])} for i in items]
            _add_points(items, document_id, url, out, taken, owners, annex.get("status", ""))
            # The parser keeps a part's lead-in and closing prose in one field, so
            # its position among the items is not recoverable; it follows them.
            if _is_text(part.get("trailing_text")):
                unit_id = _text_id(annex["id"], n, taken)
                _own(owners, f"{annex['id']}.part{n}.trailing_text", unit_id)
                label = part.get("label") or annex.get("label") or annex["id"]
                out.append(provision(NAME, document_id, unit_id, label, part["trailing_text"], url,
                                     **_status({**annex, "unapplied_effects": _wide(annex.get("unapplied_effects"), annex["id"])})))
        if annex.get("unapplied_effects") and len(out) == start:
            out.append(provision(NAME, document_id, annex["id"], annex.get("label") or annex["id"], "", url,
                                 **_status(annex)))  # nothing served to carry the effect: the schedule is a unit of its own
        place(out[start:], annex.get("title"), [annex.get("label") or annex["id"]])
    # `preliminary` and `explanatory_notes` are deliberately not flattened —
    # they are commentary, not citable provisions, and would pollute search.
    return out, owners


def _fields(data):
    """Every (where, text) pair the parser holds as statutory text."""
    def node_fields(node):
        for key in ("text", "trailing_text"):
            yield node["id"] + "." + key, node.get(key)
        for child in node.get("points", []) + node.get("sub_points", []):
            yield from node_fields(child)

    for recital in data.get("recitals", []):
        yield from node_fields(recital)
    for article in data.get("articles", []):
        yield article.get("id", "?") + ".trailing_text", article.get("trailing_text")
        for paragraph in article.get("paragraphs", []):
            yield from node_fields(paragraph)
    for annex in data.get("annexes", []):
        for n, part in enumerate(annex.get("parts", []), 1):
            yield f"{annex.get('id', '?')}.part{n}.trailing_text", part.get("trailing_text")
            for item in part.get("items", []):
                yield from node_fields(item)


def unserved_text(data, units):
    """Text fields of a parsed document that their own served unit lacks.

    Containment, per unit, not counts: each non-empty `text`/`trailing_text` on a
    recital, paragraph, point, sub-point or schedule item, plus an article's
    and a schedule part's `trailing_text`, must appear (whitespace-normalised)
    inside the unit(s) `provisions()` allocated to that field (recorded by id as
    the units are built), so words dropped from one unit are not excused by the
    same words appearing in another. Dot-fill is the one named exclusion. Returns the (where, text) pairs that are missing.
    """
    owners = _build(data, "")[1]
    by_id = {}
    for u in units:
        by_id.setdefault(u["id"], []).append(" ".join(u["text"].split()))
    missing = []
    for where, text in _fields(data):
        text = " ".join((text or "").split())
        if _is_text(text) and not any(
            text in t for uid in owners.get(where, []) for t in by_id.get(uid, [])
        ):
            missing.append((where, text))
    return missing


def definitions(document_id=None):
    data = document(document_id) if document_id else None
    return list(data.get("definitions", [])) if data else []


def ingest(ref, force=False):
    """Delegates to the existing UK entry point. Network, no browser needed.

    Imported lazily so reading cached output never pulls in the fetch stack.
    """
    from sources.uk.ingest import ingest as uk_ingest

    return uk_ingest(ref, force=force)
