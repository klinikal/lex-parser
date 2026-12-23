"""Ireland adapter: cached Irish Statute Book / Law Reform Commission output -> flat provisions.

Reads only. Same shape as the UK adapter, with three Irish differences a caller must know:

* document_id is "act/2010/6" or "si/2018/6" (the slug's first two hyphens are slashes). An Act
  has the Law Reform Commission's consolidated text by default and, if it was asked for as
  enacted, a second document "act/2010/6@enacted"; `documents()` lists the default one only.
* Every provision carries `version` ("revised" or "as_made"), `authoritative` (False for the
  Law Reform Commission's revised text, which is an unofficial consolidation) and `updated_to`
  (the date a revised text is current to), so an answer can say which text it quotes.
* A statutory instrument is as made: the Statute Book never consolidates it, so later
  amendments are not applied (the document's `changes` field lists the instruments it amends).
"""

import json
import re

from common.paths import OUTPUT_DIR
from gateway.schema import mark_descendants, place
from gateway.schema import provision as _provision
from sources.ie.resolve import ALIASES, AMBIGUOUS_TITLES, UnresolvableReference
from sources.ie.resolve import resolve as ie_resolve

NAME = "ie"
LAYERS = ("legislation", "rules")  # the first is the default; layer_of tells the rest
CAPABILITIES = frozenset({"get", "search", "define", "validate", "ingest"})

IE_OUTPUT_DIR = OUTPUT_DIR / "ie"


def _path_for(document_id):
    return IE_OUTPUT_DIR / f"{document_id.replace('/', '-')}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(IE_OUTPUT_DIR.glob("*.json")) if IE_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


# Statutory instruments the Central Bank of Ireland made in its own name ("In exercise of the powers conferred on the
# Central Bank of Ireland ... hereby makes", read from each instrument's enacting words in source_documents/ie).
CENTRAL_BANK_RULES = frozenset({"si/2017/391", "si/2023/10", "si/2024/147", "si/2025/80", "si/2025/81"})
# S.I.s a Minister made ("I, ..., Minister for Finance, in exercise of the powers conferred on me"). Every Act is
# made by the Oireachtas. An S.I. in neither set is unclassified: layer_of raises until someone reads its enacting words.
MINISTERIAL = frozenset({"si/2011/183", "si/2017/375", "si/2018/6", "si/2024/607"})


def layer_of(document_id):
    if str(document_id).startswith("act/") or document_id in MINISTERIAL:
        return "legislation"
    if document_id in CENTRAL_BANK_RULES:
        return "rules"
    raise ValueError(f"ie instrument {document_id!r} has no layer: add it to MINISTERIAL or CENTRAL_BANK_RULES "
                     "in gateway/adapters/ie.py after reading who made it")


def documents():
    if not IE_OUTPUT_DIR.exists():
        return []
    return sorted(
        path.stem.replace("-", "/", 2) for path in IE_OUTPUT_DIR.glob("*.json") if "@" not in path.stem
    )


def resolve(ref):
    try:
        resolved = ie_resolve(ref)
    except UnresolvableReference:
        return None
    return resolved.slug.replace("-", "/", 2), None


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


_VERSION = {}


def warnings(document_id):
    """Messages a reader must see before relying on this text."""
    data = document(document_id)
    if data is None:
        return []
    doc, out = data.get("document") or {}, []
    for title, (kind, year, number) in ALIASES.items():
        if f"{kind}/{year}/{number}" == document_id.split("@")[0] and title in AMBIGUOUS_TITLES:
            out.append(f"This is the IRISH {doc.get('title') or title}, not {AMBIGUOUS_TITLES[title]}.")
    if doc.get("version") == "as_made":
        if document_id.startswith("act/"):
            out.append("As enacted: no Law Reform Commission revision of this Act exists yet, so later amendments are not reflected.")
        else:
            out.append("As made: Ireland publishes no consolidation of statutory instruments, so later amendments are not reflected.")
    if doc.get("authoritative") is False:
        out.append(f"Law Reform Commission administrative consolidation (updated to {doc.get('updated_to')}): not authoritative.")
    omitted = ((data.get("parse_notes") or {}).get("graphics") or {}).get("omitted") or []
    if omitted:
        out.append(f"{len(omitted)} picture(s) with possible text were not transcribed ({', '.join(omitted)}): "
                   "check the official PDF before relying on this text.")
    return out


def provision(source, document_id, id, label, text, url=None, **extra):
    """A provision stamped with which text it is (see the module docstring)."""
    return _provision(source, document_id, id, label, text, url, **_VERSION.get(document_id, {}), **extra)


def _stamp(document_id, data):
    meta = data.get("document") or {}
    _VERSION[document_id] = {
        "version": meta.get("version"),
        "authoritative": meta.get("authoritative"),
        "updated_to": meta.get("updated_to"),
    }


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


def _own(owners, where, unit_id):
    """Record that the field `where` is served by unit `unit_id` (several, if ids repeat)."""
    if owners is not None:
        owners.setdefault(where, []).append(unit_id)


def _add_node(node, children, document_id, url, out, taken, owners=None, in_force_from=None):
    """Emit a node, its descendants, then its closing words.

    A node with children serves its lead-in alone, and its trailing_text
    follows the last descendant as "<id>-closing" (statute order. A leaf has
    nothing to come after, so its text and trailing_text stay joined.
    """
    label = node.get("label") or node["id"]
    in_force_from = node.get("in_force_from") or in_force_from
    extra = {"in_force_from": in_force_from} if in_force_from else {}
    _own(owners, node["id"] + ".text", node["id"])
    if not children:
        _own(owners, node["id"] + ".trailing_text", node["id"])
        out.append(provision(NAME, document_id, node["id"], label, _full_text(node), url, **extra))
        return
    out.append(provision(NAME, document_id, node["id"], label, node.get("text", ""), url, **extra))
    start = len(out)
    _add_points(children, document_id, url, out, taken, owners, in_force_from)
    if node.get("trailing_text"):
        closing = _closing_id(node["id"], taken)
        _own(owners, node["id"] + ".trailing_text", closing)
        out.append(provision(NAME, document_id, closing, label, node["trailing_text"], url, **extra))
    mark_descendants(out, start, node)


def _add_points(points, document_id, url, out, taken, owners=None, in_force_from=None):
    for point in points:
        _add_node(point, point.get("sub_points", []), document_id, url, out, taken, owners, in_force_from)


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id)[0]


def _divisions(data):
    """{section id: the labels ("Part 4", "Chapter 1") of the divisions it stands in, outermost first}."""
    nodes = {node.get("id"): node for node in data.get("structure") or []}

    def chain(node):
        """The node's own label under its parents', each node once: a parent loop (or a node its own parent) ends the walk."""
        out, seen = [], set()
        while node is not None and node.get("id") not in seen:
            seen.add(node.get("id"))
            out.append(f"{str(node.get('type') or '').capitalize()} {node.get('number') or ''}".strip())
            node = nodes.get(node.get("parent")) if node.get("parent") else None
        return out[::-1]

    return {section: chain(node) for node in nodes.values() for section in node.get("sections", ())}


def _build(data, document_id):
    """(units, owners): the flat units and, per parser field, the unit id(s) serving it."""
    owners = {}
    _stamp(document_id, data)
    url = (data.get("document") or {}).get("source_url")
    out = []
    taken = _all_ids(data)
    # Irish instruments have no recitals; the loop keeps this shaped like the EU adapter.
    for recital in data.get("recitals", []):
        for key in ("text", "trailing_text"):
            _own(owners, recital["id"] + "." + key, recital["id"])
        out.append(
            provision(NAME, document_id, recital["id"], f"Recital {recital['number']}", _full_text(recital), url)
        )
    divisions = _divisions(data)
    for article in data.get("articles", []):
        start = len(out)
        in_force_from = article.get("in_force_from")
        for paragraph in article.get("paragraphs", []):
            _add_node(paragraph, paragraph.get("points", []), document_id, url, out, taken, owners, in_force_from)
        # Prose after the article's last paragraph with no provision of its own.
        if _is_text(article.get("trailing_text")):
            label = article.get("label") or article["id"]
            closing = _closing_id(article["id"], taken)
            _own(owners, article["id"] + ".trailing_text", closing)
            extra = {"in_force_from": in_force_from} if in_force_from else {}
            out.append(provision(NAME, document_id, closing, label, article["trailing_text"], url, **extra))
        mark_descendants(out, start, article)
        place(out[start:], article.get("title"), divisions.get(article["id"], ()))
    for annex in data.get("annexes", []):
        start = len(out)
        for n, part in enumerate(annex.get("parts", []), 1):
            _add_points(part.get("items", []), document_id, url, out, taken, owners)
            # The parser keeps a part's lead-in and closing prose in one field, so
            # its position among the items is not recoverable; it follows them.
            if _is_text(part.get("trailing_text")):
                unit_id = _text_id(annex["id"], n, taken)
                _own(owners, f"{annex['id']}.part{n}.trailing_text", unit_id)
                label = part.get("label") or annex.get("label") or annex["id"]
                out.append(provision(NAME, document_id, unit_id, label, part["trailing_text"], url))
        place(out[start:], annex.get("title"), [annex.get("label") or annex["id"]])
    # `preliminary` and `explanatory_notes` are deliberately not flattened:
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
    """Delegates to the Irish entry point. Network, no browser needed.

    Imported lazily so reading cached output never pulls in the fetch stack.
    """
    from sources.ie.ingest import ingest as ie_ingest

    return ie_ingest(ref, force=force)
