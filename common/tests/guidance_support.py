"""Shared helpers for the registry-driven guidance tests: every registered document of every publisher is a case.

`cases()` lists (issuer, slug) for EBA, ESMA, FCA and JMLSG from their own registries, so a new document is tested by
being registered; `pdf_for` finds its committed (or user-fetched) fixture PDF, skipping the test when a licensed one is absent.
"""

import collections
import re
from importlib import import_module
from pathlib import Path


import pytest

from common.licensed_fixtures import require

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = {"eba": "sources.eba", "esma": "sources.esma", "fca": "sources.fca_guidance", "jmlsg": "sources.jmlsg"}
# one PDF shared by two registered documents; JMLSG prints its parts in roman numerals
SHARED_PDF = {"eba-gl-2024-14": "EBA-GL-2024-14-15", "eba-gl-2024-15": "EBA-GL-2024-14-15",
              "jmlsg-part-1": "JMLSG-Part-I", "jmlsg-part-2": "JMLSG-Part-II", "jmlsg-part-3": "JMLSG-Part-III"}


def fixtures_dir(issuer):
    return ROOT / PACKAGES[issuer].replace(".", "/") / "tests" / "fixtures"


def documents(issuer):
    return import_module(f"{PACKAGES[issuer]}.documents")


def cases():
    """Every registered document as (issuer, slug), in registry order."""
    return [(issuer, slug) for issuer in PACKAGES for slug in documents(issuer).DOCUMENTS]


def case_id(case):
    return case[1]


# The per-change suite runs each whole-document check on ONE representative document per publisher (the same ones the
# mutation tests use), as a regression guard for the shared code. Every other registered document's run of the same check
# is marked `documents`: deselected by default, run when a document is added or re-checked (`-m documents`).
REPRESENTATIVE = {"eba-gl-2019-02", "esma35-43-3448", "fca-ps26-12", "jmlsg-part-1"}


def tiered(cases, key=case_id):
    """`cases` as pytest params, all but the representative ones marked `documents`."""
    return [pytest.param(c, id=key(c), marks=() if key(c) in REPRESENTATIVE else pytest.mark.documents) for c in cases]


def pdf_path(issuer, slug):
    stem = SHARED_PDF.get(slug) or (slug[4:].upper() if issuer == "fca" else slug.upper())
    return fixtures_dir(issuer) / f"{stem}.pdf"


def pdf_for(issuer, slug):
    """The fixture PDF, or a skip naming it (the FCA and JMLSG ones are not shipped)."""
    return require(pdf_path(issuer, slug))


_BUILT: dict = {}


def built(issuer, slug):
    """(doc, data, body, pdf) built once per session through the publisher's own `export.build`."""
    if (issuer, slug) not in _BUILT:
        pdf = pdf_for(issuer, slug)
        doc = documents(issuer).DOCUMENTS[slug]
        data, body = import_module(f"{PACKAGES[issuer]}.export").build(pdf, doc)
        _BUILT[(issuer, slug)] = (doc, data, body, pdf)
    return _BUILT[(issuer, slug)]


def paragraphs(data):
    """Every numbered paragraph of an output, by printed number."""
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def tag_counts(reader, first_page=None, last_page=None, names=None):
    """Counter of the PDF's structure-tree tags (`/S` names) on pages first_page..last_page (1-based; None = all, and then
    elements with no page count too). `names`: a prefix tuple or exact tags to keep. The one tag-tree walk the guidance
    tests share (it used to be pasted into every per-document file)."""
    import pypdf

    pg = {p.indirect_reference.idnum: i + 1 for i, p in enumerate(reader.pages)}
    tags = collections.Counter()

    def walk(node, page=None):
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid, page)
            return
        if not isinstance(node, pypdf.generic.DictionaryObject):
            return
        if "/Pg" in node:
            page = pg.get(getattr(node.raw_get("/Pg"), "idnum", None), page)
        name = str(node.get("/S", ""))
        in_range = first_page is None or (first_page <= (page or 0) <= (last_page or len(reader.pages)))
        if in_range and name and (names is None or name.startswith(tuple(names))):
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"], page)

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    return tags


def letters(text):
    import unicodedata

    return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold())


def section_inputs(issuer, slug):
    """(pdf, headings, levels, layout, variants, unlisted, declared) for the sections checks, read as scripts/ingest_guidance.py reads them."""
    from common.narrative import split

    doc, _, body, pdf = built(issuer, slug)
    n = split(body, doc.scheme)
    mod = import_module(f"{PACKAGES[issuer]}.section_variants")
    variants = mod.SECTION_TITLE_VARIANTS.get(slug)
    unlisted = getattr(mod, "UNLISTED", {}).get(slug, ())
    return pdf, n.headings, n.heading_levels, doc.layout, variants, unlisted, getattr(doc, "declared_sections", ())


def esma_served_tokens(data):
    """ESMA's served words in reading order: bullets as the bullet they print, table cells without our " | " separator,
    trailing punctuation joined to its word (the form of its committed poppler sequences)."""
    parts = []

    def walk(node):
        key = node.get("key") or ""
        parts.append("•" if key.isdigit() else key)
        parts.append(node.get("text") or "")
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)
        parts.append(node.get("trailing_text") or "")

    for art in data["articles"]:
        for p in art["paragraphs"]:
            parts.append(p.get("number") or "")
            walk(p)
    merged = []
    for t in (t for t in " ".join(parts).split() if t != "|"):
        if merged and re.fullmatch(r"[,.;:)]+", t):
            merged[-1] += t
        else:
            merged.append(t)
    return merged
