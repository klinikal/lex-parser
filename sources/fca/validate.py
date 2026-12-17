"""Validate a citation/quote an agent produces against the real API —
existence and, if a quote is given, content match. Never raises for bad
input: a citation that's well-formed but doesn't exist, and a citation
that isn't even shaped like one, both correctly come back "exists":
False — from this function's actual purpose (checking whether an
agent-produced citation is safe to rely on), a garbled non-citation and
a genuine-but-absent one carry the same answer for the caller: don't
cite this. Does raise for a real API failure (auth/rate-limit/server
error) — that means "couldn't check", not "confirmed absent", and
reporting exists=False for it would be as misleading as the bug fixed
in lookup.py's own error handling (see its module docstring).
"""

from sources.fca.citation import UnparsableCitation
from sources.fca.lookup import ProvisionNotFound, lookup
from sources.fca.query import strip_html


def check_citation(citation: str, quote: str | None = None) -> dict:
    """{"citation": ..., "exists": bool, "quote_found": bool | None,
    "provision": dict | None}

    quote_found is None when no quote was given (existence-only check).
    Content match is a normalized-whitespace substring check on the
    provision's HTML-stripped text — not fuzzy matching, so a paraphrase
    correctly fails; only a genuine (near-)verbatim quote passes.
    """
    result = {"citation": citation, "exists": False, "quote_found": None, "provision": None}

    try:
        provision = lookup(citation)
    except (UnparsableCitation, ProvisionNotFound):
        return result

    result["exists"] = True
    result["provision"] = provision

    if quote is not None:
        text = strip_html(provision.get("Content", ""))
        normalized_quote = " ".join(quote.split())
        result["quote_found"] = bool(normalized_quote) and normalized_quote in text

    return result
