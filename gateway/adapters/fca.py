"""FCA adapter: cached Handbook chapters -> flat provisions.

Reads only. Three things make this adapter shaped differently from the
legislation ones, all of them real properties of the source:

  * References are provision-level ("COBS 4.12A.1"), so resolve() returns
    a provision label alongside the chapter id.
  * There is no rich tree — the API returns a flat provision list with
    HTML Content blobs — so document() is always None. This is exactly
    what tier 2 being optional is for.
  * `define` reads the Glossary, held as the one document `glossary`
    (output/fca/glossary/glossary.json; one unit per term) by the bulk loader
    (sources/fca/README.md).
"""

import re

from gateway.schema import place, provision
from sources.fca.chapters import locate
from sources.fca.citation import CHAPTER_TOKEN_RE, KIND_RE, UnparsableCitation, derive_chapter_id
from sources.fca.crawl import FCA_CACHE_DIR, cached_chapter
from sources.fca.glossary import GLOSSARY_ID
from sources.fca.query import strip_html
from sources.fca.sourcebooks import is_sourcebook

NAME = "fca"
LAYERS = ("rules",)  # what every document of this source is (gateway/README.md, "Layers")
CAPABILITIES = frozenset({"get", "search", "validate", "ingest", "define"})

_CHAPTER_RE = re.compile(r"^([a-z]+)(\d+[a-z]?)$")
_CHAPTER_TOKEN = CHAPTER_TOKEN_RE.replace("A-Za-z", "A-Z")
# A provision name starts with its chapter: "<sourcebook> [App|Sch|Schedule|TP ]<chapter>" ("COBS 4", "DISP App 5",
# "MAR 5-A", "RFCCBS -1"), then ".<section>.<rule>" ("SYSC 8.1.-2", "PRIN 3.2.2-A", "MCOB 7A.4.-1"), or an Annex.
# The section is the token between the first and second dot, compared whole, so section 8.1 never takes 8.10.
_CHAPTER_OF_NAME = re.compile(rf"^([A-Z][A-Z0-9-]*(?: {KIND_RE})? {_CHAPTER_TOKEN})(?=[. ]|$)")
_RULE_NAME = re.compile(rf"^([A-Z][A-Z0-9-]*(?: {KIND_RE})? {_CHAPTER_TOKEN})\.([^.\s]+)\.\S")
_TYPED_CITATION = re.compile(
    rf"^([A-Z]+(?:-[A-Z]+)?\s*(?:{KIND_RE}\s+)?{CHAPTER_TOKEN_RE}(?:\.\d+[A-Z]?){{2,}})\s*(UK|[RGED])$", re.I)
_TYPE_CODES = {"rules": "R", "guidance": "G", "evidential provisions": "E",
               "directions": "D", "uk legislative provisions": "UK"}


def normalise_provision(ref):
    """An exact cached label wins; only an absent label is read as a type-suffixed citation."""
    match = _TYPED_CITATION.fullmatch(ref.strip())
    if not match:
        return ref
    exact, names = _chapter_names(ref)
    return exact if exact in names else derive_chapter_id(match[1].strip())[1]


def _chapter_names(ref):
    chapter, exact = derive_chapter_id(ref)
    data = cached_chapter(chapter) or {}
    return exact, {item.get("ProvisionName"): item for item in data.get("provision", [])}


def citation_warnings(ref, units):
    match = _TYPED_CITATION.fullmatch(ref.strip())
    if not match:
        return []
    exact, names = _chapter_names(ref)
    bare = derive_chapter_id(match[1].strip())[1]
    wanted = exact if exact in names else bare
    warnings = []
    for unit in units:
        if unit["source"] != NAME or unit["id"].casefold() != wanted.casefold():
            continue
        if exact in names:
            other = names.get(bare, {}).get("ProvisionType", "")
            if _TYPE_CODES.get(other.casefold()) == match[2].upper():
                warnings.append(f"{exact} is an exact provision label; the citation could also be read as {bare} "
                                f"with type {match[2].upper()}. The exact label is returned.")
            continue
        actual = unit.get("provision_type")
        code = _TYPE_CODES.get((actual or "").casefold())
        if code and code != match[2].upper():
            warnings.append(f"{ref}: requested type {match[2].upper()}, but {unit['label']} is {actual} ({code}).")
    return warnings


def _url_for(chapter_id):
    """Chapter-level Handbook URL. Section-level URLs are deliberately not
    constructed: the site returns HTTP 200 for nonexistent sections, so a
    section URL cannot be verified and could silently be wrong.
    """
    match = _CHAPTER_RE.match(chapter_id)
    if not match:
        return None
    sourcebook, chapter = match.group(1), match.group(2)
    return f"https://www.handbook.fca.org.uk/handbook/{sourcebook.upper()}/{chapter.upper()}/"


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    from sources.fca import crawl

    # documents() lists this module's directory; cached_chapter() reads crawl's
    roots = {FCA_CACHE_DIR, crawl.FCA_CACHE_DIR}
    return sorted(path for root in roots if root.exists() for path in root.glob("*/*.json"))


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    if not FCA_CACHE_DIR.exists():
        return {}
    return {path.stem: path for path in FCA_CACHE_DIR.glob("*/*.json")}


def documents():
    if not FCA_CACHE_DIR.exists():
        return []
    return sorted(path.stem for path in FCA_CACHE_DIR.glob("*/*.json"))


def facts(document_id):
    """The document facts the index keeps (gateway/README.md, "Document facts"): the chapter's own name and
    sourcebook as the Handbook API prints them on its provisions, the date of the cached timeline, and the day
    this chapter itself was fetched (`fetched_at`, absent where the copy does not record it)."""
    data = cached_chapter(document_id)
    if not data:
        return {}
    first = next((p for p in data.get("provision", []) if isinstance(p, dict)), {})
    found = {"title": first.get("ChapterName"), "sourcebook": first.get("SourcebookName"),
             "timeline_date": (data.get("_meta") or {}).get("timeline_date"),
             "fetched_at": str((data.get("_meta") or {}).get("fetched_at") or "")[:10]}
    return {k: v for k, v in found.items() if v not in (None, "")}


def _code(provision_name):
    """The sourcebook code a provision name starts with ("IPRU-INV 1.1.2" is IPRUINV, "DISP App 5.1" is DISP)."""
    return provision_name.split()[0].replace("-", "")


def resolve(ref):
    """Claims only references whose sourcebook code is a real Handbook sourcebook."""
    resolved = resolve_explicit(ref)
    if resolved is None or not is_sourcebook(_code(resolved[1])):
        return None
    return resolved


def resolve_explicit(ref):
    """Any letters-then-digits code, for an explicit source="fca": a new sourcebook is never unreachable.

    The cache decides where a cited provision lives when it holds the citation (`MAR 5-A.1.1` is in `mar5a2`,
    which no rule derives); otherwise the rule's chapter id stands and the chapter is simply not cached."""
    normalised = normalise_provision(ref)
    found = locate(normalised)
    if found is not None:
        return found
    try:
        return derive_chapter_id(normalised)
    except UnparsableCitation:
        return None


def _compact(text):
    return re.sub(r"[\s-]", "", text).casefold()


def names_document(document_id, label):
    """True if `label` names the whole chapter `document_id` ("CASS 13" for cass13), not a provision in it."""
    return label is not None and label.replace(" ", "").casefold() == document_id


def _held():
    """(chapter ids, sourcebook codes, whole): the cached Handbook chapters (not the Glossary), and whether the bulk
    loader filed them (it is the only thing that writes the Glossary, sources/fca/bulk.py)."""
    paths = cache_paths()
    chapters = {d: p for d, p in paths.items() if d != GLOSSARY_ID}
    return sorted(chapters), sorted({p.parent.name.upper() for p in chapters.values()}), GLOSSARY_ID in paths


def not_searched():
    """The gap in what a search of this source reads, for result.not_searched. After the bulk load the Handbook
    chapters are all held and the gap is the Technical Standards (docs/sources.md); otherwise it is every chapter not cached."""
    chapters, books, whole = _held()
    if whole:
        return [{"document_id": None, "reason": "not_held",
                 "detail": f"FCA Handbook: {len(chapters)} chapters of {len(books)} sourcebooks are held (the bulk load). "
                           "Technical Standards are not loaded, so they are not searched. A search reads the cache and never fetches."}]
    held = f"only {len(chapters)} chapter(s) are cached, of {', '.join(books)}" if chapters else "no chapter is cached"
    return [{
        "document_id": None, "reason": "not_cached",
        "detail": f"FCA Handbook: {held}. A search reads the cache and never fetches, so every other chapter is not "
                  "searched: no hit here is not proof that no rule exists. Ingest a chapter to include it.",
    }]


def scope_warning():
    """result.warnings text for a narrowed search of this source: the same facts as `not_searched`."""
    chapters, _books, whole = _held()
    if whole:
        return (f"FCA Handbook: search reads the {len(chapters)} loaded chapters and never fetches; "
                "Technical Standards are not loaded")
    return (f"FCA Handbook: search reads the {len(chapters)} cached chapter(s) only and never fetches; "
            "an uncached chapter is not searched (ingest it to include it)")


def document(document_id):
    """Always None — the FCA API returns no document tree to expose."""
    return None


def definitions(document_id=None):
    data = cached_chapter(document_id) if document_id == GLOSSARY_ID else None
    return list(data.get("definitions", [])) if data else []


def provisions(document_id):
    data = cached_chapter(document_id)
    if data is None:
        return None
    if document_id == GLOSSARY_ID:  # one unit per defined term, so a term can be got and searched like a provision
        return [provision(NAME, document_id, e["term_id"], f"Glossary: {e['term']}", e["text"], None, provision_type="Glossary")
                for e in data.get("definitions", [])]
    url = _url_for(document_id)
    chapter = _CHAPTER_RE.match(document_id)
    id_ref = f"{chapter[1].upper()} {chapter[2].upper()}" if chapter else None
    out = []
    for item in data.get("provision", []):
        name = item.get("ProvisionName")
        if not name:
            continue
        out.append(
            provision(
                NAME,
                document_id,
                name,
                name,
                strip_html(item.get("Content", "")),
                url,
                provision_type=item.get("ProvisionType"),
                # the FCA's own date for this provision's current wording; the chapter's cached_as_of is the day it was fetched
                **({"provision_date": item["ProvisionDate"]} if item.get("ProvisionDate") else {}),
            )
        )
        # the API holds rules only: the section and the chapter are cited too, so each is the rules inside it
        rule = _RULE_NAME.match(name)
        refs = [f"{rule[1]}.{rule[2]}"] if rule else []
        # the chapter as the name spells it (so `DISP App 5` and `MAR 5-A`, whose ids say otherwise), and the
        # compact id form ("DISPAPP 5") when it names the same chapter
        of_name = _CHAPTER_OF_NAME.match(name)
        refs += [of_name[1]] if of_name else []
        if id_ref and (not of_name or id_ref != of_name[1] and _compact(id_ref) == _compact(of_name[1])):
            refs.append(id_ref)
        if refs:
            out[-1]["ancestor_refs"] = refs
        # the Handbook gives a provision no heading of its own: it stands in a chapter, section and sub-section
        place(out[-1:], None, [item[key] for key in ("ChapterName", "SectionName", "SubSectionName") if item.get(key)])
    return out


def cache_date(document_id):
    """The day the cached chapter was fetched: its own record, else the file's modification time."""
    from datetime import datetime, timezone

    data = cached_chapter(document_id) or {}
    meta = data.get("_meta", {})
    stamp = meta.get("fetched_at") or meta.get("timeline_date")
    if stamp:
        return str(stamp)[:10]
    path = cache_paths().get(document_id)
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat() if path else None


def _refresh_advice(document_id):
    from sources.fca.crawl import is_bulk_converted

    day = cache_date(document_id)
    when = f" as of {day}" if day else ""
    how = ("refresh with sources/fca/scripts/bulk.py (the chapter is bulk-loaded)"
           if is_bulk_converted(cached_chapter(document_id)) else "ingest it with force=True to refresh")
    return f"{document_id} is cached{when}; a newer provision would not be in it: {how}"


def not_found_hint(document_id, wanted):
    """What a reader can cite instead: the sections the chapter holds, in reading order, and how to refresh."""
    held = _sections_hint(document_id, wanted)
    return f"{held}. {_refresh_advice(document_id)}" if held else _refresh_advice(document_id)


def _sections_hint(document_id, wanted):
    names = (_RULE_NAME.match(u["id"]) for u in provisions(document_id) or ())
    sections = list(dict.fromkeys(f"{m[1]}.{m[2]}" for m in names if m))
    if not sections:
        return None
    shown = ", ".join(sections[:40]) + (f" and {len(sections) - 40} more" if len(sections) > 40 else "")
    return f"{document_id} holds sections {shown}; cite a section (a whole section is returned) or a rule (\"{sections[0]}.1\")"


def ingest(ref, force=False):
    """Fetch and cache the chapter this reference names. Network, and only when the chapter is not cached or
    `force` is set. A bulk-converted chapter is never replaced by the plain crawl shape (refresh those with
    sources/fca/scripts/bulk.py).

    Imported lazily so reading the cache never pulls in the HTTP stack.
    """
    from sources.fca.crawl import _chapter_path, crawl_chapter
    from sources.fca.fetch import FcaApiError

    resolved = resolve_explicit(ref)
    if resolved is None:
        return {"status": "error", "error": f"{ref!r} is not an FCA Handbook citation"}
    chapter_id, _provision_name = resolved
    path = _chapter_path(chapter_id)
    cached = cached_chapter(chapter_id)
    if cached is not None and not force:
        return {"status": "ok", "id": chapter_id, "path": str(path), "cached": True, "cached_as_of": cache_date(chapter_id),
                "note": "already cached, no fetch made; call ingest with force=True to refresh",
                "provision_count": len(cached.get("provision", [])), "error": None}
    try:
        data = crawl_chapter(chapter_id)
    except FcaApiError as error:
        return {"status": "error", "id": chapter_id, "error": f"{type(error).__name__}: {error}"}
    answer = {"status": "ok", "id": chapter_id, "path": str(path), "provision_count": len(data.get("provision", [])),
              "error": None}
    if data["_meta"].get("kept_existing"):
        answer["cached"] = True
        answer["note"] = ("the cached chapter is bulk-converted (units, links) and was kept; "
                          "refresh it with sources/fca/scripts/bulk.py")
    return answer
