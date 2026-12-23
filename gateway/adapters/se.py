"""Swedish adapter: cached lagen.nu-derived output -> flat provisions.

Reads only, same shape as the UK adapter. Two differences worth knowing:

`definitions` is absent and "define" is not in CAPABILITIES. Swedish statutes
do define terms ("I denna lag avses med ..."), but lagen.nu does not mark them
up, so a glossary here would have to be invented. Omitting the verb is honest;
returning an empty list would read as "this act defines nothing".

`ingest` performs no network call — Sweden is served from the local mirror
under source_documents/se/ (see sources/se/README.md), so an ingest is a read,
a map and a write.

document_id is the lagen.nu URI path ("2017:630", "fffs/2017:2"), because that
is what a caller cites and what sources.se.resolve produces.
"""

import json
import re

from common.paths import OUTPUT_DIR
from gateway.schema import place, provision
from sources.se.resolve import UnresolvableReference, normalise_label, pinpoint
from sources.se.resolve import resolve as se_resolve
from sources.se.resolve import slug

NAME = "se"
LAYERS = ("legislation", "rules")  # the first is the default; layer_of tells the rest
CAPABILITIES = frozenset({"get", "search", "validate", "ingest"})

SE_OUTPUT_DIR = OUTPUT_DIR / "se"


_STEM = re.compile(r"([a-z]+)-(\d{4})-(\d+)")  # what slug() writes: sfs-2017-630, fffs-2017-2


def _path_for(document_id):
    return SE_OUTPUT_DIR / f"{slug(document_id)}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(SE_OUTPUT_DIR.glob("*.json")) if SE_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


def layer_of(document_id):
    """`rules` for an FFFS regulation (the Swedish FSA's own, `fffs/...`), `legislation` for a statute (SFS)."""
    document_id = str(document_id)
    if document_id.startswith("fffs/"):
        return "rules"
    if re.fullmatch(r"\d{4}:\d+", document_id):
        return "legislation"
    raise ValueError(f"se document {document_id!r} is neither an SFS statute nor an FFFS regulation: give it a layer")


def documents():
    if not SE_OUTPUT_DIR.exists():
        return []
    ids = []
    for path in sorted(SE_OUTPUT_DIR.glob("*.json")):
        found = _STEM.fullmatch(path.stem)
        if found is None:  # a stray file is not a document; it must not take the whole source down
            continue
        series, year, number = found.groups()
        ids.append(f"{year}:{number}" if series == "sfs" else f"{series}/{year}:{number}")
    return ids


def resolve(ref):
    try:
        document_id, _uri = se_resolve(ref)
    except UnresolvableReference:
        return None
    return document_id, pinpoint(ref)


def normalise_provision(provision):
    """An explicit provision= gets the case-fold pinpoint() applies to a reference ("3 kap. 8 A §" == "3 kap. 8 a §")."""
    if "§" not in provision:
        return provision  # a unit id is matched as given
    return re.sub(r"\bkap\b\.?", "kap.", normalise_label(provision))  # "3 kap 1 §" == "3 kap. 1 §"


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _full_text(node):
    return " ".join(t for t in (node.get("text", ""), node.get("trailing_text", "")) if t)


def _text_with_points(node):
    """A stycke's own text followed by its list items, so citing the provision
    returns the list it introduces ("...ska tillämpas:" and the items), not
    just the lead-in. Items stay separately citable as their own units too."""
    parts = [_full_text(node)]
    for point in node.get("points", []) or node.get("sub_points", []):
        parts.append(_text_with_points(point))
    return " ".join(t for t in parts if t)


def _add_points(points, document_id, url, out):
    for point in points:
        out.append(
            provision(
                NAME,
                document_id,
                point["id"],
                point.get("label") or point["id"],
                _full_text(point),
                url,
            )
        )
        _add_points(point.get("sub_points", []), document_id, url, out)


_CHAPTER = re.compile(r"(\d+ ?[a-z]? ?kap\.)")  # "3 kap." in "3 kap. 8 a §": the chapter a Swedish label names


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return build_provisions(data, document_id)


def build_provisions(data, document_id):
    """The flat provisions of one document's JSON `data` (what `provisions` serves from the cached file); lets
    ingest gate a parse before anything is written."""
    meta = data.get("document") or {}
    url = meta.get("source_url") or meta.get("uri")
    out = []
    # Text before the first provision — an FFFS's ingress (which statute it
    # is made under), a statute's enacting formula. Served, unlike the UK
    # adapter's `preliminary`: this is the instrument's own text, not
    # commentary, and every text-bearing node in the source must reach the
    # query path (sources/se/invariants.py::check_se_document).
    if data.get("preliminary"):
        out.append(provision(NAME, document_id, "preliminary", "Ingress", data["preliminary"], url))
    # Swedish instruments have no recitals; the loop is a no-op but keeps this
    # adapter shaped identically to the EU and UK ones.
    for recital in data.get("recitals", []):
        out.append(
            provision(NAME, document_id, recital["id"], f"Recital {recital['number']}", _full_text(recital), url)
        )
    for article in data.get("articles", []):
        start = len(out)
        # A provision awaiting an amendment appears twice under one number.
        # Both are carried, each tagged with the date that resolves it, so a
        # caller is never handed a date-dependent answer without the date.
        # `title` is the rubrik over the provision. Not searched (FTS indexes
        # text only, as for EU/UK headings) but carried so the heading is
        # reachable from the unit it titles.
        status = {
            key: article[key]
            for key in ("in_force_from", "ceases", "type", "title")
            if article.get(key)
        }
        if article.get("type") == "upphavd":
            status["number"] = article.get("number")  # lets the gate prove a stub's number is its printed one
        paragraphs = article.get("paragraphs", [])
        # Swedish citation works at two levels: "1 kap. 2 §" is the whole
        # provision, "1 kap. 2 § andra stycket" one sub-paragraph of it. Both
        # are real citations a caller may hold, so both are addressable. When
        # a provision has a single stycke the two collapse (the stycke already
        # carries the provision's own label) and only one unit is emitted.
        if len(paragraphs) > 1:
            out.append(
                provision(
                    NAME,
                    document_id,
                    article["id"],
                    article.get("label") or article["id"],
                    " ".join(_text_with_points(p) for p in paragraphs),
                    url,
                    **status,
                )
            )
        last = len(paragraphs) - 1
        for position, paragraph in enumerate(paragraphs):
            text = _text_with_points(paragraph)
            # Text sitting on the provision itself rather than in a stycke —
            # a stray table between two provisions. Carried on the last
            # sub-paragraph because it has no unit of its own; without this it
            # existed in the document tree and nowhere in the flat list, so
            # `get`/`search`/`validate` could not see it at all.
            if position == last and article.get("trailing_text"):
                text = " ".join(t for t in (text, article["trailing_text"]) if t)
            out.append(
                provision(
                    NAME,
                    document_id,
                    paragraph["id"],
                    paragraph.get("label") or paragraph["id"],
                    text,
                    url,
                    **status,
                )
            )
            _add_points(paragraph.get("points", []), document_id, url, out)
        chapter = _CHAPTER.search(article.get("label") or "")
        place(out[start:], article.get("title"), [" ".join(chapter.group(1).split())] if chapter else ())
    for annex in data.get("annexes", []):
        start = len(out)
        for position, part in enumerate(annex.get("parts", []), start=1):
            # The part's own heading is a citable unit: FFFS form annexes are
            # organised entirely by heading ("Ansökan ägarprövning – fysisk
            # person", "1.1 Grundläggande uppgifter"), and dropping them left
            # the form's structure unsearchable.
            if part.get("title"):
                out.append(
                    provision(
                        NAME,
                        document_id,
                        # Positional, because the heading text is NOT unique:
                        # FFFS 2023:12 carries four separate application forms,
                        # each with its own "1 Allmänt". The labels repeat
                        # because the source repeats them; the ids must not.
                        f"{annex.get('id')}.p{position}",
                        part["title"],
                        part["title"],
                        url,
                    )
                )
            _add_points(part.get("items", []), document_id, url, out)
        place(out[start:], annex.get("title"), [annex.get("label") or annex.get("id")])
    # Transitional provisions (övergångsbestämmelser), one per amending
    # instrument. Unlike UK explanatory notes these are binding — they say
    # from when, and to whom, an amended rule applies — so they are served.
    for position, note in enumerate(filter(None, (data.get("explanatory_notes") or "").split("\n\n")), start=1):
        out.append(
            provision(
                NAME,
                document_id,
                f"overgangsbestammelser.{position}",
                f"Övergångsbestämmelser {position}",
                note,
                url,
            )
        )
    return out


def ingest(ref, force=False):
    """Delegates to the existing Swedish entry point. Reads the local mirror.

    Imported lazily so reading cached output never pulls in the gzip/mapping
    stack, matching the other adapters.
    """
    from sources.se.ingest import ingest as se_ingest

    return se_ingest(ref, force=force)
