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
from sources.fca.citation import UnparsableCitation, derive_chapter_id, sourcebook_of
from sources.fca.crawl import FCA_CACHE_DIR, cached_chapter
from sources.fca.glossary import GLOSSARY_ID
from sources.fca.query import strip_html
from sources.fca.sourcebooks import is_sourcebook

NAME = "fca"
LAYERS = ("rules",)  # what every document of this source is (gateway/README.md, "Layers")
CAPABILITIES = frozenset({"get", "search", "validate", "ingest", "define"})

_CHAPTER_RE = re.compile(r"^([a-z]+)(\d+[a-z]?)$")
# A rule name is "<sourcebook> <chapter>.<section>.<rule>" ("SYSC 8.1.-2", "PRIN 3.2.2-A", "MCOB 7A.4.-1"): the
# section is the token between the first and second dot, compared whole, so section 8.1 never takes 8.10.
_RULE_NAME = re.compile(r"^([A-Z][A-Z0-9-]*(?: App)? -?[0-9]+[A-Z]*(?:-[A-Z])?)\.([^.\s]+)\.\S")
_TYPED_CITATION = re.compile(r"^([A-Z]+\s*[1-9]\d*[A-Z]?(?:\.\d+[A-Z]?){2,})\s*(UK|[RGED])$", re.I)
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


def resolve(ref):
    """Claims only references whose sourcebook code is a real Handbook sourcebook."""
    resolved = resolve_explicit(ref)
    if resolved is None or not is_sourcebook(sourcebook_of(resolved[0])):
        return None
    return resolved


def resolve_explicit(ref):
    """Any letters-then-digits code, for an explicit source="fca": a new sourcebook is never unreachable."""
    try:
        chapter_id, provision_name = derive_chapter_id(normalise_provision(ref))
    except UnparsableCitation:
        return None
    return chapter_id, provision_name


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
    chapter_ref = f"{chapter[1].upper()} {chapter[2].upper()}" if chapter else None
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
            )
        )
        # the API holds rules only: the section and the chapter are cited too, so each is the rules inside it
        rule = _RULE_NAME.match(name)
        refs = [f"{rule[1]}.{rule[2]}"] if rule else []
        refs += [chapter_ref] if chapter_ref else []
        if refs:
            out[-1]["ancestor_refs"] = refs
        # the Handbook gives a provision no heading of its own: it stands in a chapter, section and sub-section
        place(out[-1:], None, [item[key] for key in ("ChapterName", "SectionName", "SubSectionName") if item.get(key)])
    return out


def not_found_hint(document_id, wanted):
    """What a reader can cite instead: the sections the chapter holds, in reading order."""
    names = (_RULE_NAME.match(u["id"]) for u in provisions(document_id) or ())
    sections = list(dict.fromkeys(f"{m[1]}.{m[2]}" for m in names if m))
    if not sections:
        return None
    shown = ", ".join(sections[:40]) + (f" and {len(sections) - 40} more" if len(sections) > 40 else "")
    return f"{document_id} holds sections {shown}; cite a section (a whole section is returned) or a rule (\"{sections[0]}.1\")"


def ingest(ref, force=False):
    """Fetch and cache the chapter this reference names. Network.

    Imported lazily so reading the cache never pulls in the HTTP stack.
    """
    from sources.fca.crawl import crawl_chapter

    resolved = resolve_explicit(ref)
    if resolved is None:
        return {"status": "error", "error": f"{ref!r} is not an FCA Handbook citation"}
    chapter_id, _provision_name = resolved
    data = crawl_chapter(chapter_id)
    return {
        "status": "ok",
        "id": chapter_id,
        "path": str(FCA_CACHE_DIR / sourcebook_of(chapter_id) / f"{chapter_id}.json"),
        "provision_count": len(data.get("provision", [])),
        "error": None,
    }
