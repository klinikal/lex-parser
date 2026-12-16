"""Titles an FCA document's contents page words differently from its printed heading (independent title -> printed title).

common/sections.py compares titles exactly; a pair is declared here, with the reason, or it is a different section."""

SECTION_TITLE_VARIANTS = {
    "fca-ps25-12": {
        # the contents page carries the closing words "and our response" the chapter heading does not, and "the"
        "Feedback on the Post-Repeal Regime and our response": "Feedback on the Post-Repeal Regime",
        "Feedback on cost benefit analysis and our response": "Feedback on the cost benefit analysis and our response",
    },
}

# New documents declare their variants as `SECTION_VARIANTS = {...}` in their own `documents/<slug>.py` module, so
# adding a document never edits this shared table.
from sources.fca_guidance.documents import DOCUMENTS as _DOCUMENTS  # noqa: E402
import importlib as _importlib  # noqa: E402

for _slug in _DOCUMENTS:
    _v = getattr(_importlib.import_module(f"sources.fca_guidance.documents.{_slug.replace('-', '_')}"), "SECTION_VARIANTS", None)
    if _v:
        SECTION_TITLE_VARIANTS[_slug] = {**SECTION_TITLE_VARIANTS.get(_slug, {}), **_v}
