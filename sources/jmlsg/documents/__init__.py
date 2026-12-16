"""The JMLSG guidance documents this repo knows how to ingest, declared.

JMLSG (Joint Money Laundering Steering Group) publishes its Guidance in three
Parts: I (general), II (sectoral) and III (specialist; in force but "under review"
on the current-guidance page, checked 2026-11-21, to be replaced when JMLSG publishes
the update). A reference not listed here is refused, never guessed at.

Recognising the publisher from a reference: "JMLSG Part I", "jmlsg part 1",
"JMLSG-Part-II", "JMLSG Part I, 5.3.94A" (the paragraph is the gateway's job;
this registry reads the document half only). Part numbers accept roman or
arabic.

HOW TO ADD A DOCUMENT: create one module in this package, `<slug_with_underscores>.py`,
that defines `DOCUMENT = GuidanceDocument(...)` (copy the nearest sibling; the record and
the publisher licence live in `_model.py`). Nothing else is edited: every module not
starting with an underscore is discovered below and keyed by its `slug`.
"""

import importlib
import pkgutil
import re

from sources.jmlsg.documents._model import GuidanceDocument, LICENCE, LANDING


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


_PART_SLUG = {"1": "jmlsg-part-1", "i": "jmlsg-part-1", "2": "jmlsg-part-2", "ii": "jmlsg-part-2",
              "3": "jmlsg-part-3", "iii": "jmlsg-part-3"}


def resolve(reference: str) -> GuidanceDocument:
    """"JMLSG Part I", "jmlsg part 1" and "JMLSG-Part-I" are the same document;
    a trailing paragraph ("JMLSG Part I, 5.3.94A") is not part of the document
    reference and is refused here (the gateway splits it off first)."""
    m = re.fullmatch(r"\s*jmlsg[\s\-_]*part[\s\-_]*(i{1,3}|[1-3])\s*", reference or "", re.I)
    slug = _PART_SLUG.get(m[1].lower()) if m else None
    if slug:
        return DOCUMENTS[slug]
    raise UnresolvableReference(
        f"{reference!r} is not a document sources.jmlsg can ingest; known: "
        + ", ".join(d.reference for d in DOCUMENTS.values())
    )
