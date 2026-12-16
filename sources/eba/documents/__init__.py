"""The EBA documents this repo knows how to ingest, declared.

One entry per document: where it lives, what it is, and which layout and
numbering scheme read it. Adding a guideline is adding an entry here (plus a
scheme if it prints its structure differently) — nothing in fetch/ingest
changes. A reference not listed here is refused rather than guessed at: the
body region (page range) and heading list are specific to each PDF, so an
unreviewed document would parse to the wrong thing.

HOW TO ADD A DOCUMENT: create one module in this package, `<slug_with_underscores>.py`,
that defines `DOCUMENT = GuidanceDocument(...)` (copy the nearest sibling; the record and
the publisher licence live in `_model.py`). Nothing else is edited: every module not
starting with an underscore is discovered below and keyed by its `slug`.
"""

import importlib
import pkgutil
import re

from sources.eba.documents._model import GuidanceDocument, LICENCE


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
    """"EBA/GL/2022/15", "eba-gl-2022-15" and "EBA GL 2022 15" are the same
    document. Anything else is refused."""
    key = re.sub(r"[^a-z0-9]+", "-", (reference or "").strip().lower()).strip("-")
    if key not in DOCUMENTS:
        raise UnresolvableReference(
            f"{reference!r} is not a document sources.eba can ingest; known: "
            + ", ".join(d.reference for d in DOCUMENTS.values())
        )
    return DOCUMENTS[key]


def amendments_of(doc: GuidanceDocument) -> list[tuple[str, ...]]:
    """(reference, state, applies_from) for every amending document of `doc`: the hand-listed
    incorporated ones, then every registry document that `amends` this reference and is not already
    incorporated, as "applicable_not_incorporated" with that document's own applies_from."""
    out = list(doc.amended_by)
    done = {entry[0] for entry in out}
    for other in DOCUMENTS.values():
        if doc.reference in other.amends and other.reference not in done:
            out.append((other.reference, "applicable_not_incorporated", other.applies_from))
    return out
