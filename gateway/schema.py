"""The gateway's two data shapes: the flat Provision primitive (tier 1)
and the response envelope every verb returns.

Pure data — no I/O, no knowledge of any source. See
docs/specs/prd-v2-gateway.md sections 4.2 and 4.3.

Both flatteners this primitive generalises already existed before the
gateway did: common/query.py::_iter_citable_units (EU/UK) and
sources/fca/query.py::_iter_cached_provisions (FCA) independently
arrived at the same tuple.
"""

# "partial" is a corpus-wide read (search/define) that found something but
# could not read every document; the unread ones are in result.skipped.
# "unsupported" is a status, not an error: `define` against FCA is a
# capability that source doesn't offer, not a failure. Conflating the two
# teaches consumers to treat real errors as noise.
STATUSES = (
    "ok",
    "partial",
    "not_cached",
    "not_found",
    "too_large",
    "blocked",
    "unsupported",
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


def response(status, source=None, provisions=None, document=None, result=None, error=None, hint=None):
    """The single envelope every verb returns. Never raises, always has
    all seven keys, and `provisions` is always a list so a consumer can
    iterate it unconditionally."""
    return {
        "status": status,
        "source": source,
        "provisions": [] if provisions is None else provisions,
        "document": document,
        "result": result,
        "error": error,
        "hint": hint,
    }
