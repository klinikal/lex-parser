"""The gateway's two data shapes: the flat Provision primitive (tier 1)
and the response envelope every verb returns.

Pure data — no I/O, no knowledge of any source. See
docs/specs/prd-v2-gateway.md sections 4.2 and 4.3.

Both flatteners this primitive generalises already existed before the
gateway did: common/query.py::_iter_citable_units (EU/UK) and
sources/fca/query.py::_iter_cached_provisions (FCA) independently
arrived at the same tuple.
"""

import re

# "partial" is a corpus-wide read (search/define) that found something but
# could not read every document; the unread ones are in result.skipped.
# "unsupported" is a status, not an error: `define` against FCA is a
# capability that source doesn't offer, not a failure. Conflating the two
# teaches consumers to treat real errors as noise.
# "not_run" is a search that was refused before it ran, because every query was only very common words:
# not an absence ("not_found") and not a failure; error and hint say what to add.
# "ambiguous" is a reference by name (a title or an abbreviation) that more than one cached document carries and the
# call did not choose between: nothing was read, result.candidates lists the documents, hint says how to choose.
STATUSES = (
    "ok",
    "partial",
    "not_cached",
    "not_found",
    "ambiguous",
    "too_large",
    "blocked",
    "unsupported",
    "not_run",
    "error",
)


def provision(source, document_id, id, label, text, url=None, **extra):
    """One citable unit, in the shape every source must be able to emit."""
    unit = {
        "source": source,
        "document_id": document_id,
        "id": id,
        "label": label,
        "text": text,
        "url": url,
    }
    unit.update(extra)
    return unit


def mark_descendants(units, start, parent):
    """Record actual tree membership, including generated titles and closing units.

    A label can be shared by several units and real IDs can look like generated
    IDs. Neither string prefixes nor suffixes reliably identify descendants.
    """
    refs = [ref for ref in (parent.get("id"), parent.get("label")) if ref]
    if refs:
        for unit in units[start:]:
            unit.setdefault("ancestor_refs", []).extend(refs)


def place(units, heading=None, within=()):
    """Record where each of `units` stands: the heading of the provision it belongs to and the labels of the
    divisions around it, outermost first. Kept on the unit as the private key `_place` (`response` removes it
    from every verb's answer); a search hit reads it as `heading` and `within`. A unit already placed (by a
    nested division) keeps its own place."""
    if heading or within:
        value = [heading or None, list(within)]
        for unit in units:
            unit.setdefault("_place", value)


# Whose law each source serves. Stamped on every provision a verb returns, so a
# caller never has to infer jurisdiction from a source code or a short title
# ("Data Protection Act 2018" is both a UK and an Irish Act).
JURISDICTIONS = {
    "eu": "European Union",
    "uk": "United Kingdom",
    "fca": "United Kingdom",
    "se": "Sweden",
    "nl": "Netherlands",
    "ie": "Ireland",
    "ca": "Canada (federal)",
    "au": "Australia (Commonwealth)",
}
GUIDANCE_JURISDICTIONS = {
    "eba": "European Union",
    "esma": "European Union",
    "fca": "United Kingdom",
    "jmlsg": "United Kingdom",
    "fca_web": "United Kingdom",
}


def jurisdiction_for(unit):
    """The jurisdiction of one provision, or None if its source is unknown."""
    source = unit.get("source")
    if source == "guidance":
        return GUIDANCE_JURISDICTIONS.get(str(unit.get("issuer")).lower())
    return JURISDICTIONS.get(source)


LAYERS = ("legislation", "rules", "guidance")  # what kind of instrument a document is; see gateway/README.md


def layer_for(unit):
    """The layer of one provision, from its source and document; None if its source is unknown."""
    from gateway import registry  # registry imports the adapters, which import this module
    try:
        return registry.layer_of(unit.get("source"), unit.get("document_id"))
    except ValueError:
        return None  # an unclassified document (the adapter's layer_of says which); the index records it as an error


def response(status, source=None, provisions=None, document=None, result=None, error=None, hint=None):
    """The single envelope every verb returns. Never raises, always has
    all seven keys, and `provisions` is always a list so a consumer can
    iterate it unconditionally."""
    provisions = [] if provisions is None else provisions
    for unit in provisions:
        if isinstance(unit, dict) and "source" in unit:
            unit.pop("_place", None)  # search reads it as heading and within; no other verb shows it
            unit.setdefault("jurisdiction", jurisdiction_for(unit))
            unit.setdefault("layer", layer_for(unit))
    return {
        "status": status,
        "source": source,
        "provisions": provisions,
        "document": document,
        "result": result,
        "error": error,
        "hint": hint,
    }


# Sources whose labels are never matched by a looser spelling: Swedish and Dutch labels carry letters that
# are part of the number ("8 a §", "3:17a"), and a guidance label is an issuer's own paragraph number.
EXACT_LABEL_ONLY = ("se", "nl", "guidance")

_ABBREVIATED_LABEL = re.compile(r"^(art|sec|s|reg)(?:\.\s*|\s+)(?=\S)")
_LABEL_WORD = {"art": "article", "sec": "section", "s": "section", "reg": "regulation"}


def label_key(label):
    """A label with case, spacing and a leading standard abbreviation (art, art., s, s., sec, reg, reg.) folded away.

    Only the first word is expanded, and only before something else: "s 5" is "section 5" and never "schedule 5",
    and "Article 5(1)" keeps its "(1)" so it never folds to "Article 5"."""
    key = " ".join(str(label).casefold().split())
    return _ABBREVIATED_LABEL.sub(lambda m: _LABEL_WORD[m.group(1)] + " ", key)


_BARE_PARAGRAPH = re.compile(r"\d[\w.]*")


def paragraph_id(wanted):
    """The guidance paragraph id a bare paragraph number names ("10.7" -> "p10.7"), else None.

    Guidance paragraphs are ids "p<number>" and labels "paragraph <number>"; a caller holding only the
    number is taken to mean the id. Ids are unique in a document, so this names at most one paragraph:
    a number that is also an Annex paragraph still means the main-text one ("Annex I, paragraph 1" is
    the Annex's), and a number the main text lacks stays not_found."""
    return "p" + wanted if isinstance(wanted, str) and _BARE_PARAGRAPH.fullmatch(wanted) else None


def folded_ref(refs, wanted):
    """The one reference in `refs` (ids, labels, ancestor references) that `wanted` names by case or abbreviation
    alone, else None (none, or more than one different spelling)."""
    key = label_key(wanted)
    found = {ref for ref in refs if isinstance(ref, str) and label_key(ref) == key}
    return found.pop() if len(found) == 1 else None
