"""The ESMA documents this repo knows how to ingest, declared.

Same shape as sources/eba/documents/: one entry per document, a reference
not listed here is refused rather than guessed at. ESMA references are
"ESMA<n>-<n>-<n>" (ESMA35-43-3448); a Q&A or a differently numbered document
is a new entry plus, if it prints its structure differently, a new scheme.

HOW TO ADD A DOCUMENT: create one module in this package, `<slug_with_underscores>.py`,
that defines `DOCUMENT = GuidanceDocument(...)` (copy the nearest sibling; the record and
the publisher licence live in `_model.py`). Nothing else is edited: every module not
starting with an underscore is discovered below and keyed by its `slug`.
"""

import importlib
import pkgutil
import re

from sources.esma.documents._model import GuidanceDocument, DISCLAIMER, LICENCE


def _discover() -> dict[str, GuidanceDocument]:
    found = {}
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        doc = importlib.import_module(f"{__name__}.{info.name}").DOCUMENT
        if doc.slug in found:
            raise ValueError(f"duplicate document slug {doc.slug!r} (module {info.name})")
        found[doc.slug] = doc
    return dict(sorted(found.items()))


DOCUMENTS = _discover()


class UnresolvableReference(ValueError):
    pass


def resolve(reference: str) -> GuidanceDocument:
    """"ESMA35-43-3448", "esma35-43-3448" and "ESMA35 43 3448" are the same
    document. Anything else is refused."""
    key = re.sub(r"[^a-z0-9]+", "-", (reference or "").strip().lower()).strip("-")
    if key not in DOCUMENTS:
        raise UnresolvableReference(
            f"{reference!r} is not a document sources.esma can ingest; known: "
            + ", ".join(d.reference for d in DOCUMENTS.values())
        )
    return DOCUMENTS[key]
