"""One-call citation lookup: 'COBS 4.12A.1' -> the actual provision dict.

Cache-first: derive_chapter_id never needs a tree fetch, and if the
chapter's already cached this is a pure local read. A cache miss costs
exactly one API call (crawl_chapter), which also populates the cache for
next time. Falls back to a tree walk only if the derived chapter_id
turns out wrong (unusual sourcebook naming) — same safety net as the
original spike.
"""

from sources.fca.citation import derive_chapter_id
from sources.fca.crawl import cached_chapter, crawl_chapter
from sources.fca.fetch import FcaInvalidRequest, FcaNotFound
from sources.fca.tree import find_chapter_id_by_name


class ProvisionNotFound(Exception):
    """The citation parsed fine but no matching provision was found."""


# Only these shapes mean "the chapter_id itself was wrong" — everything
# else (auth, rate limit, server error) is a real failure that must
# propagate, not get silently reinterpreted as "not found". The API uses
# 400 for an unknown chapter_id, not 404 (see README.md's Known API
# quirks) — this used to be `except FcaApiError`, the base class, which
# also caught FcaAuthError/FcaRateLimited/FcaServerError since they
# subclass it, turning e.g. an auth failure into a misleading
# ProvisionNotFound.
_CHAPTER_NOT_FOUND_ERRORS = (FcaNotFound, FcaInvalidRequest)


def lookup(citation: str, timeline_date: str | None = None, force: bool = False) -> dict:
    """Returns the single provision dict matching `citation`."""
    chapter_id, provision_name = derive_chapter_id(citation)

    # A dated lookup always goes live and is never cached (see crawl_chapter's
    # docstring) — the on-disk cache holds only today's dateless snapshot, so
    # serving it for a historical timeline_date would silently return the
    # wrong date's rules.
    if timeline_date:
        data = crawl_chapter(chapter_id, timeline_date=timeline_date, cache=False)
    else:
        data = None if force else cached_chapter(chapter_id)
        if data is None:
            try:
                data = crawl_chapter(chapter_id)
            except _CHAPTER_NOT_FOUND_ERRORS:
                fallback_id = find_chapter_id_by_name(citation.split(".")[0])
                if not fallback_id:
                    raise ProvisionNotFound(
                        f"chapter_id {chapter_id!r} (derived from {citation!r}) not found, "
                        "and no matching chapter name in the Handbook tree"
                    ) from None
                chapter_id = fallback_id
                try:
                    data = crawl_chapter(chapter_id)
                except _CHAPTER_NOT_FOUND_ERRORS as error:
                    raise ProvisionNotFound(
                        f"chapter_id {chapter_id!r} (from tree fallback) also failed: {error}"
                    ) from error
                # Auth/rate-limit/server errors from either crawl_chapter call
                # are FcaApiError but not in _CHAPTER_NOT_FOUND_ERRORS, so they
                # propagate unchanged rather than being caught here.

    matches = [p for p in data["provision"] if p.get("ProvisionName") == provision_name]
    if not matches:
        available = [p.get("ProvisionName") for p in data["provision"]]
        raise ProvisionNotFound(
            f"No provision named {provision_name!r} in chapter {chapter_id!r}. "
            f"Available: {available[:20]}"
        )
    return matches[0]
