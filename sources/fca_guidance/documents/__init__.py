"""The FCA guidance documents this repo knows how to ingest, declared.

One entry per document: where it lives, what it is, and which layout and
numbering scheme read it. A reference not listed here is refused rather than
guessed at: the body region and heading typography are specific to each PDF.

Recognising the publisher from a reference: FCA references are `FGyy/nn`
(finalised guidance), `PSyy/nn` (policy statement) and `CPyy/nn` (consultation
paper) and `GCyy/nn` (guidance consultation); the lookup below accepts them in
any spacing/case ("FG24/6", "fg24-6", "FG 24 6"). A letter or report the FCA gives
no number is found by its slug or its whole `reference`, in any case or punctuation.

HOW TO ADD A DOCUMENT: create one module in this package, `<slug_with_underscores>.py`,
that defines `DOCUMENT = GuidanceDocument(...)` (copy the nearest sibling; the record and
the publisher licence live in `_model.py`). Nothing else is edited: every module not
starting with an underscore is discovered below and keyed by its `slug`.
"""

import importlib
import pkgutil
import re

from sources.fca_guidance.documents._model import GuidanceDocument, LICENCE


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
# an id a document was registered under before, mapped to the document: typed exactly (any case), it still resolves
FORMER_SLUGS = {former.casefold(): doc for doc in DOCUMENTS.values() for former in doc.former_slugs}


class UnresolvableReference(ValueError):
    pass


_REFERENCE = re.compile(r"(?:fca[\s_-]*)?(fg|ps|cp|gc)\s*(\d{2})\s*[/\s_-]\s*(\d{1,3})", re.I)
_FCG = re.compile(r"(?:fca[\s_-]*)?fcg", re.I)


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text).strip().casefold()


def resolve(reference: str) -> GuidanceDocument:
    """"FG24/6", "fg24-6", "FG 24 6" and the slug are the same document; a former slug (exact) too."""
    ref = (reference or "").strip()
    if ref.casefold() in FORMER_SLUGS:  # only the old id itself: "FG17/6" is a different paper and is not held
        return FORMER_SLUGS[ref.casefold()]
    m = _REFERENCE.fullmatch(ref)
    key = f"fca-{m.group(1).lower()}{m.group(2)}-{int(m.group(3))}" if m else ("fca-fcg" if _FCG.fullmatch(ref) else None)
    if key is None:
        key = next((d.slug for d in DOCUMENTS.values() if _plain(ref) in (_plain(d.slug), _plain(d.reference))), None)
    if key not in DOCUMENTS:
        raise UnresolvableReference(
            f"{reference!r} is not a document sources.fca_guidance can ingest; known: "
            + ", ".join(d.reference for d in DOCUMENTS.values())
        )
    return DOCUMENTS[key]


def former_id_note(reference: str) -> str | None:
    """What to tell a caller who cited a document by an id it no longer has, or None. `reference` may carry a
    pinpoint after a comma or space ("fca-fg17-6, paragraph 8.12")."""
    head = re.split(r"[,\s]", (reference or "").strip(), maxsplit=1)[0].casefold()
    doc = FORMER_SLUGS.get(head)
    if doc is None:
        return None
    return (f"{head!r} is the former id of {doc.title.split(':')[0]!r}, now {doc.slug!r}; cite it by the new id. "
            f"Its paragraph ids and labels are unchanged.")


# Numbers that look like a registered paper's but belong to another paper this repo does not hold: (prefix, yy, n) -> text.
UNHELD_NUMBERS = {
    ("fg", "17", 6): ("FG17/6 is a different FCA paper (the 2017 guidance on politically exposed persons) and it is not held. "
                      "If the payments and e-money Approach Document was meant, its id is 'fca-payments-approach'."),
}


def unheld_note(reference: str) -> str | None:
    """The hint for a citation of a paper number that is known and not held, or None. Any spelling, with or without a
    pinpoint ("FG17/6", "fg17-6", "FG 17 6, paragraph 8.12", "FG17/6 10.7"); the old slug `fca-fg17-6` is not this."""
    ref = (reference or "").strip()
    if re.split(r"[,\s]", ref, maxsplit=1)[0].casefold() in FORMER_SLUGS:
        return None
    m = _REFERENCE.match(ref)
    if not m or (m.end() < len(ref) and not re.match(r"[\s,]", ref[m.end()])):
        return None
    return UNHELD_NUMBERS.get((m.group(1).lower(), m.group(2), int(m.group(3))))


def current_ref(reference: str) -> str:
    """`reference` with a leading former id swapped for the document's current id (for an ingest hint)."""
    head, sep, rest = (reference or "").strip().partition(",")
    first, space, tail = head.partition(" ")
    doc = FORMER_SLUGS.get(first.casefold())
    return f"{doc.slug}{space}{tail}{sep}{rest}" if doc else reference


def _check_former_slugs() -> None:
    """Fail at load if a former id could also be a live id or the id a registered reference generates: the alias would
    then hide or steal a real document."""
    generated = set()
    for doc in DOCUMENTS.values():
        m = _REFERENCE.fullmatch(doc.reference.strip())
        if m:
            generated.add(f"fca-{m.group(1).lower()}{m.group(2)}-{int(m.group(3))}")
    for doc in DOCUMENTS.values():
        for former in doc.former_slugs:
            if former.casefold() in {s.casefold() for s in DOCUMENTS} | generated:
                raise ValueError(f"former slug {former!r} of {doc.slug!r} is also a live slug or the id a registered reference generates")


_check_former_slugs()


def landing_options(slug: str) -> dict:
    """The document's own `LANDING` declarations for common.landing.check_landing ({} if it has none)."""
    return getattr(importlib.import_module(f"{__name__}.{slug.replace('-', '_')}"), "LANDING", {})
