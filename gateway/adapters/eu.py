"""EU adapter: cached EUR-Lex output -> flat provisions.

Reads only. Imports sources.eu but never modifies it. Cached EU output
lives in three directories with two naming schemes — output/*.json uses
friendly slugs (mica, gdpr, psd2, dora), output/secondary/ and
output/ondemand/ are CELEX-named — so resolve() checks stems first, then
falls back to the CELEX each parsed document records for itself (and, as an
optional extra, to conversion-index.json) for the slug mapping.
"""

import datetime
import json
import re

from common.paths import CONVERSION_INDEX_PATH, OUTPUT_DIR, SOURCE_DIR
from gateway.schema import mark_descendants, place, provision
from sources.eu.resolve import UnresolvableReference
from sources.eu.resolve import resolve as eu_resolve

NAME = "eu"
LAYERS = ("legislation",)  # what every document of this source is (gateway/README.md, "Layers")
BARE_KINDS = ("Article",)  # what a bare number in provision= means here (verbs._bare_number)
CAPABILITIES = frozenset({"get", "search", "define", "validate", "ingest"})

# 3YYYYXNNNN (original) or 0YYYYXNNNN-YYYYMMDD (consolidated version).
_CELEX_RE = re.compile(r"^(?:3\d{4}[A-Z]\d{4}|0\d{4}[A-Z]\d{4}-\d{8})$")


_ONDEMAND = OUTPUT_DIR / "ondemand"


def _paths():
    """document_id -> path, for every cached EU document."""
    found = {}
    # ondemand/ first: it is only ever written by an explicit `ingest`, so on a
    # stem collision with secondary/ it is the fresher parse and must win.
    for directory in (_ONDEMAND, OUTPUT_DIR, OUTPUT_DIR / "secondary"):
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*.json")):
            found.setdefault(path.stem, path)
    return found


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    files = [CONVERSION_INDEX_PATH] if CONVERSION_INDEX_PATH.exists() else []
    for directory in (_ONDEMAND, OUTPUT_DIR, OUTPUT_DIR / "secondary"):
        if directory.exists():
            files += sorted(directory.glob("*.json"))
    return files


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return _paths()


def shared_files():
    """Files every EU document's units depend on (the slug -> CELEX map gives each its URL)."""
    return [CONVERSION_INDEX_PATH] if CONVERSION_INDEX_PATH.exists() else []


def _index_entries():
    """Base-regulation entries from the optional private conversion index.

    conversion-index.json lives outside code/ and may not exist at all —
    same graceful degradation sources/eu/ingest.py already does.
    """
    if not CONVERSION_INDEX_PATH.exists():
        return []
    try:
        index = json.loads(CONVERSION_INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return index.get("base_regulations", [])


_RECORDED = {}  # path -> (mtime, size, the CELEX the document records, or None)


def _recorded_celex(path):
    """The `celex` a parsed document records for itself, read once per file version."""
    try:
        stat = path.stat()
        seen = _RECORDED.get(path)
        if seen and seen[:2] == (stat.st_mtime_ns, stat.st_size):
            return seen[2]
        celex = json.loads(path.read_text(encoding="utf-8")).get("celex")
    except (OSError, ValueError, AttributeError):
        return None
    celex = celex if isinstance(celex, str) and _CELEX_RE.match(celex) else None
    _RECORDED[path] = (stat.st_mtime_ns, stat.st_size, celex)
    return celex


def _celex_for(document_id):
    if _CELEX_RE.match(document_id):
        return document_id
    for entry in _index_entries():
        if entry.get("slug") == document_id:
            return entry.get("celex")
    return None


def _slugs_recording(celex, paths):
    """Cached documents under a friendly id that record this CELEX for themselves."""
    return sorted(i for i, path in paths.items() if not _CELEX_RE.match(i) and _recorded_celex(path) == celex)


def _url_for(document_id):
    celex = _celex_for(document_id)
    if not celex:
        return None
    return f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}"


def documents():
    return sorted(_paths())


def resolve(ref):
    paths = _paths()
    if ref in paths:
        # A friendly slug (output/mica.json) names the same act as its CELEX.
        # If an explicit ingest has since written output/ondemand/<celex>.json,
        # that is the fresher parse, so the slug follows it.
        celex = _celex_for(ref)
        if celex and celex != ref and paths.get(celex, None) == _ONDEMAND / f"{celex}.json":
            return celex, None
        return ref, None
    try:
        celex = eu_resolve(ref)
    except UnresolvableReference:
        return None
    if celex in paths:
        return celex, None
    for entry in _index_entries():
        if entry.get("celex") == celex and entry.get("slug") in paths:
            return entry["slug"], None
    # Without the index: the cached document that says it is this act. Two
    # cached ids claiming one CELEX is not resolved by guessing.
    recorded = _slugs_recording(celex, paths)
    if len(recorded) == 1:
        return recorded[0], None
    # Resolvable as EU but not cached. Returning the CELEX is correct —
    # get() turns this into `not_cached` plus the exact ingest call.
    return celex, None


def resolve_loose(ref):
    """A short name typed in another case (`MiCA` for `mica`), only when exactly one cached id folds to it.

    Tried by the registry after every adapter has declined the reference as typed, so it never
    changes what already resolves. Two cached ids that fold alike are not guessed between."""
    wanted = ref.strip().casefold()
    stems = [i for i in _paths() if i.casefold() == wanted]
    return resolve(stems[0]) if len(stems) == 1 else None


def uncached_hint(document_id):
    """Suggest cached acts with the same number but another instrument type; never substitute them."""
    from common.atomic import failed_parse_note

    for directory in (_ONDEMAND, OUTPUT_DIR, OUTPUT_DIR / "secondary"):
        note = failed_parse_note(directory / f"{document_id}.json")
        if note:
            return note
    if not re.fullmatch(r"3\d{4}[RLD]\d{4}", document_id):
        return None
    paths = _paths()
    cached = set(paths) | {c for path in paths.values() if (c := _recorded_celex(path))}
    alternatives = []
    for letter, kind in (("R", "Regulation"), ("L", "Directive"), ("D", "Decision")):
        celex = document_id[:5] + letter + document_id[6:]
        if letter != document_id[5] and celex in cached:
            alternatives.append(f"{kind} {document_id[1:5]}/{int(document_id[6:])} ({celex})")
    if alternatives:
        return "Cached with a different instrument type: " + "; ".join(alternatives) + ". Check the instrument type and use that reference if intended."
    return None


def document(document_id):
    path = _paths().get(document_id)
    if path is None:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


_DATE_LINE = re.compile(r"^of\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$")


_TITLE_BLOCKS = {}  # page path -> ((mtime_ns, size), lines): `get` asks for the facts on every call


def _title_block(document_id):
    """The act's own title block (`oj-doc-ti` paragraphs) from its cached source page, or [] when there is none:
    a consolidated text has no title block, and a page that is not cached cannot be read. A page is parsed once
    per process and file version."""
    for directory in (SOURCE_DIR, SOURCE_DIR / "secondary"):
        page = directory / f"{document_id}.html"
        if page.is_file():
            stat = page.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            held = _TITLE_BLOCKS.get(page)
            if held is None or held[0] != stamp:
                from sources.eu.core import load

                lines = (" ".join(p.get_text(" ", strip=True).split())
                         for p in load(page).find_all("p", class_="oj-doc-ti"))
                held = _TITLE_BLOCKS[page] = (stamp, [line for line in lines if line])
            return held[1]
    return []


def facts(document_id):
    """The document facts the index keeps (gateway/README.md, "Document facts"); a key not stated is absent.

    `act` is the first line of the title block ("REGULATION (EU) 2023/1114 OF THE EUROPEAN PARLIAMENT ..."),
    `date` the ISO date of its "of 31 May 2023" line, `title` the descriptive line after it ("on markets in
    crypto-assets, ..."). `source_check` is the report the parse gate wrote into the output (words compared and
    the exclusions it declared), as the output holds it."""
    path = _paths().get(document_id)
    data = json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
    found = {"celex": data.get("celex")}
    block = _title_block(document_id)
    if len(block) >= 3:
        found["act"], found["title"] = block[0], block[2]
        match = _DATE_LINE.match(block[1])
        if match:
            try:
                found["date"] = datetime.datetime.strptime(" ".join(match.groups()), "%d %B %Y").date().isoformat()
            except ValueError:
                pass  # a month the page spells in another language: no date, not a guess
    if data.get("source_check"):
        found["source_check"] = data["source_check"]
    return {k: v for k, v in found.items() if v not in (None, "")}


def _full_text(node):
    return " ".join(t for t in (node.get("text", ""), node.get("trailing_text", "")) if t)


def _all_ids(tree):
    if isinstance(tree, dict):
        found = {tree["id"]} if isinstance(tree.get("id"), str) else set()
        for value in tree.values():
            found |= _all_ids(value)
        return found
    if isinstance(tree, list):
        return set().union(set(), *(_all_ids(value) for value in tree))
    return set()


def _closing_id(node_id, taken, suffix="closing"):
    """`<id>-<suffix>`, extended (-2, -3, ...) while a real or earlier id holds it."""
    candidate, n = f"{node_id}-{suffix}", 1
    while candidate in taken:
        n += 1
        candidate = f"{node_id}-{suffix}-{n}"
    taken.add(candidate)
    return candidate


def _add_node(node, children, document_id, url, out, taken, owners):
    nid = node["id"]
    label = node.get("label") or nid
    text = node.get("text", "") if children else _full_text(node)
    out.append(provision(NAME, document_id, nid, label, text, url))
    owners[nid + ".text"] = nid
    owners[nid + ".trailing_text"] = nid
    start = len(out)
    _add_points(children, document_id, url, out, taken, owners, node)
    if children and node.get("trailing_text"):
        closing = _closing_id(nid, taken)
        out.append(provision(NAME, document_id, closing, label, node["trailing_text"], url))
        owners[nid + ".trailing_text"] = closing
    mark_descendants(out, start, node)


def _add_points(points, document_id, url, out, taken, owners, owner=None):
    """Serve `points` in order. Text printed between two of an owner's lists (`owner["interstitial"]`) is a
    unit of its own, `<owner id>.cont_<n>`, kind "continuation", placed after the point it follows."""
    between = {}
    for k, item in enumerate((owner or {}).get("interstitial") or [], 1):
        between.setdefault(item["after"], []).append((k, item["text"]))
    for point in points:
        _add_node(point, point.get("sub_points", []), document_id, url, out, taken, owners)
        for k, text in between.pop(point["id"], []):
            cont = f"{owner['id']}.cont_{k}"
            while cont in taken:
                cont += "-2"
            taken.add(cont)
            owners[f"{owner['id']}.interstitial{k}"] = cont
            out.append(provision(NAME, document_id, cont, f"{owner.get('label') or owner['id']}, continued" + (f" {k}" if k > 1 else ""),
                                 text, url, kind="continuation"))


def _build(data, document_id, url):
    """The served units, and for every field the exact unit id it was served in.

    `owners` maps a field's `where` key (as `_fields` names it) to the id
    `provisions()` allocated for it, including any `-2` extension, so the
    containment check never has to guess a generated id.
    """
    out, owners = [], {}
    taken = _all_ids(data)
    for recital in data.get("recitals", []):
        # Recitals carry no `label` key at all — construct one.
        out.append(provision(NAME, document_id, recital["id"], f"Recital {recital['number']}", _full_text(recital), url))
        owners[recital["id"] + ".text"] = owners[recital["id"] + ".trailing_text"] = recital["id"]
    for article in data.get("articles", []):
        start = len(out)
        aid = article.get("id", "?")
        label = article.get("label") or aid
        # The heading ("Subject matter") is statute text with no paragraph to
        # sit in, so it is its own unit ahead of the article's paragraphs.
        if article.get("title"):
            unit_id = owners[aid + ".title"] = _closing_id(aid, taken, "title")
            out.append(provision(NAME, document_id, unit_id, label, article["title"], url))
        for paragraph in article.get("paragraphs", []):
            _add_node(paragraph, paragraph.get("points", []), document_id, url, out, taken, owners)
        # Prose after the article's last paragraph, with no paragraph of its own.
        if article.get("trailing_text"):
            unit_id = owners[aid + ".trailing_text"] = _closing_id(aid, taken)
            out.append(provision(NAME, document_id, unit_id, label, article["trailing_text"], url))
        mark_descendants(out, start, article)
        place(out[start:], article.get("title"))
    for annex in data.get("annexes", []):
        xid = annex["id"]
        annex_label = annex.get("label") or xid
        start = len(out)
        if annex.get("title"):
            unit_id = owners[xid + ".title"] = _closing_id(xid, taken, "title")
            out.append(provision(NAME, document_id, unit_id, annex_label, annex["title"], url))
        for n, part in enumerate(annex.get("parts", []), 1):
            if part.get("title"):
                unit_id = owners[f"{xid}.part{n}.title"] = _closing_id(xid, taken, f"part-{n}-title")
                out.append(provision(NAME, document_id, unit_id, part.get("label") or annex_label, part["title"], url))
            _add_points(part.get("items", []), document_id, url, out, taken, owners)
            # The parser keeps a part's lead-in and closing prose in one field, so
            # its position among the items is not recoverable; it follows them.
            if part.get("trailing_text"):
                unit_id = owners[f"{xid}.part{n}.trailing_text"] = _closing_id(xid, taken, f"text-{n}")
                out.append(provision(NAME, document_id, unit_id, part.get("label") or annex_label, part["trailing_text"], url))
        # A literal data table (minimum capital, fee schedules...). Its position
        # among the parts is not recoverable, so it follows them.
        table = _table_text(annex.get("data_table"))
        if table:
            unit_id = _closing_id(xid, taken, "table")
            out.append(provision(NAME, document_id, unit_id, annex_label, table, url))
            for n in range(1, len(annex["data_table"]) + 1):
                owners[f"{xid}.data_table[{n}]"] = unit_id
        place(out[start:], annex.get("title"), [annex_label])
    return out, owners


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id, _url_for(document_id))[0]


def _row_text(row):
    return " | ".join(" ".join(str(cell).split()) for cell in row)


def _table_text(rows):
    """Rows on their own lines, cells joined by ' | ' (the UK flattening).

    Row/column structure is not preserved; rows with no words are dropped.
    """
    lines = [_row_text(row) for row in rows or []]
    return "\n".join(line for line in lines if line.strip(" |"))


def _fields(data):
    """Every (where, text) pair the parser holds as statutory text."""
    def node_fields(node):
        for key in ("text", "trailing_text"):
            yield node["id"] + "." + key, node.get(key)
        for k, item in enumerate(node.get("interstitial") or [], 1):
            yield f"{node['id']}.interstitial{k}", item["text"]
        for child in node.get("points", []) + node.get("sub_points", []):
            yield from node_fields(child)

    for recital in data.get("recitals", []):
        yield from node_fields(recital)
    for article in data.get("articles", []):
        aid = article.get("id", "?")
        yield aid + ".title", article.get("title")
        for paragraph in article.get("paragraphs", []):
            yield from node_fields(paragraph)
        yield aid + ".trailing_text", article.get("trailing_text")
    for annex in data.get("annexes", []):
        annex_id = annex.get("id", "?")
        yield annex_id + ".title", annex.get("title")
        for n, row in enumerate(annex.get("data_table") or [], 1):
            yield f"{annex_id}.data_table[{n}]", _row_text(row)
        for n, part in enumerate(annex.get("parts", []), 1):
            yield f"{annex_id}.part{n}.title", part.get("title")
            yield f"{annex_id}.part{n}.trailing_text", part.get("trailing_text")
            for item in part.get("items", []):
                yield from node_fields(item)


def unserved_text(data, units):
    """Text fields of a parsed document that their own served unit lacks.

    Containment, per unit: every non-empty `text`/`trailing_text` of a recital,
    paragraph, point, sub-point or annex item, an article's `title` and
    `trailing_text`, an annex's and annex part's `title`, an annex part's
    `trailing_text` and every `data_table` row must appear (whitespace-
    normalised) inside the one unit `provisions()` allocated to that field,
    found by exact id (`_build` records it, so a `-2` extension is followed and
    a real unit with a lookalike id cannot stand in). A node with children has
    its `trailing_text` checked against its `-closing` unit, not its lead-in.
    Returns the (where, text) pairs missing. Named exclusions: `terms_used` and
    `definitions` (served by `define`; the definitions repeat article text),
    and labels.
    """
    owners = _build(data, "-", None)[1]
    by_id = {}
    for u in units:
        by_id.setdefault(u["id"], []).append(" ".join(u["text"].split()))
    missing = []
    for where, text in _fields(data):
        text = " ".join((text or "").split())
        if not text.strip(" |"):
            continue
        if not any(text in t for t in by_id.get(owners.get(where), [])):
            missing.append((where, text))
    return missing


def warnings(document_id):
    """Say so when another cached output records the same CELEX (one act held twice is two documents in search
    and in the index), or when a same-named file in another output directory is shadowed by this one."""
    paths = _paths()
    if document_id not in paths:
        return []
    out = []
    celex = _recorded_celex(paths[document_id])
    twins = sorted(i for i, path in paths.items() if i != document_id and celex and _recorded_celex(path) == celex)
    if twins:
        out.append(f"{celex} is cached twice, as {document_id!r} and as {', '.join(map(repr, twins))}: the same act "
                   "appears in search once per copy. Remove one output file.")
    shadowed = [d for d in (_ONDEMAND, OUTPUT_DIR, OUTPUT_DIR / "secondary")
                if (d / f"{document_id}.json").is_file() and d / f"{document_id}.json" != paths[document_id]]
    if shadowed:
        out.append(f"{document_id!r} also exists in {', '.join(str(d) for d in shadowed)}: that copy is not served. "
                   "Remove one output file.")
    return out


def definitions(document_id=None):
    data = document(document_id) if document_id else None
    return list(data.get("definitions", [])) if data else []


def definition_document_id(document_id):
    """One cached identity per act/version for definitions, without changing get's document IDs."""
    paths = _paths()
    celex = _celex_for(document_id)
    if celex is None and document_id in paths:
        celex = _recorded_celex(paths[document_id])
    resolved = resolve(celex) if celex else None
    return resolved[0] if resolved and resolved[0] in paths else document_id


def ingest(ref, force=False):
    """Delegates to the existing on-demand entry point. Network + Playwright.

    Imported lazily so that reading cached output never pulls in the
    fetch stack.
    """
    from sources.eu.ingest import ingest as eu_ingest

    return eu_ingest(ref, force=force)
