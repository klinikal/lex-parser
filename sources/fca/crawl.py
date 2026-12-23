"""Crawl and cache FCA Handbook provisions, one chapter (or one sourcebook)
at a time. output/fca/<sourcebook>/<chapter_id>.json is a regenerable
cache, never hand-edited — same rule as output/uk/*.json.

crawl_chapter is the unit both a single lookup (sources.fca.lookup, cache
miss) and a full crawl go through. crawl_sourcebook scales the same
function from "one pilot chapter" to "every chapter in a sourcebook" —
running it over every sourcebook name is the full-Handbook-mirror
playbook (see README.md), deliberately not done here.
"""

import json
import os
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

from common.paths import OUTPUT_DIR
from sources.fca.citation import UnparsableCitation, sourcebook_of
from sources.fca.fetch import post_json
from sources.fca.tree import chapter_ids_for_sourcebook

FCA_CACHE_DIR = OUTPUT_DIR / "fca"

_CRAWL_PACING_SECONDS = 0.5  # rate-limit courtesy between chapters in a sourcebook crawl

# Matches the API's own documented chapter_id constraint (1-64 chars,
# letters/numbers/./_/-). Enforced here, not just trusted from the
# caller, because chapter_id flows straight into a filesystem path below
# — an unvalidated "../../etc/passwd"-style value would let a caller
# write outside FCA_CACHE_DIR.
_CHAPTER_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class InvalidChapterId(ValueError):
    """chapter_id doesn't match the API's own allowed pattern."""


def _validated(chapter_id: str) -> str:
    if not _CHAPTER_ID_RE.match(chapter_id):
        raise InvalidChapterId(
            f"chapter_id {chapter_id!r} must be 1-64 chars of letters, numbers, '.', '_', or '-'"
        )
    return chapter_id


def _chapter_path(chapter_id: str) -> Path:
    _validated(chapter_id)
    try:
        return FCA_CACHE_DIR / sourcebook_of(chapter_id) / f"{chapter_id}.json"
    except UnparsableCitation:
        # nine Handbook chapters (e.g. `dispintro`, `ipruinvannexa`) have no digit, so no derivable folder:
        # the bulk loader files them under their sourcebook, found here by name
        return next(iter(sorted(FCA_CACHE_DIR.glob(f"*/{chapter_id}.json"))), FCA_CACHE_DIR / "_other" / f"{chapter_id}.json")


def cached_chapter(chapter_id: str) -> dict | None:
    path = _chapter_path(chapter_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def write_json_atomic(path: Path, data) -> None:
    """Write `data` as JSON via a temp file in the same folder and a rename, so a reader (the gateway index
    reads these files) never sees a half-written chapter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def is_bulk_converted(data: dict | None) -> bool:
    """True for a chapter the bulk loader wrote (units, links, resolved targets); the plain crawl shape lacks this."""
    return bool(data) and "converter_version" in data.get("_meta", {})


def crawl_chapter(chapter_id: str, timeline_date: str | None = None, cache: bool = True) -> dict:
    """Fetch one chapter's provisions live, optionally caching them.

    cache=False for a dated (timeline_date) fetch — the on-disk cache is
    a single dateless slot per chapter (today's data), so writing a
    historical snapshot into it would silently corrupt future
    date-less/current lookups for that chapter. See sources.fca.lookup,
    the caller that actually sets this.

    A chapter the bulk loader already converted is never overwritten with
    this plain shape: the fetched data is returned with
    `_meta["kept_existing"]` set and the file is left alone.
    """
    body = {"chapter_id": chapter_id}
    if timeline_date:
        body["timeline_date"] = timeline_date
    result = post_json("/get_latest_handbook_provisions", body)
    provisions = result.get("provision", [])

    data = {
        "chapter_id": chapter_id,
        "provision": provisions,
        "_meta": {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "provision_count": len(provisions),
            "timeline_date": timeline_date or date.today().isoformat(),
        },
    }

    if cache:
        path = _chapter_path(chapter_id)
        if path.exists() and is_bulk_converted(json.loads(path.read_text(encoding="utf-8"))):
            # the plain shape has no units, links or targets: never replace a bulk-converted chapter with it
            # (refresh those with sources/fca/scripts/bulk.py)
            data["_meta"]["kept_existing"] = True
        else:
            write_json_atomic(path, data)
    return data


def crawl_sourcebook(sourcebook_name: str, timeline_date: str | None = None) -> list[dict]:
    """Discover every chapter in a sourcebook (one tree fetch) and crawl
    each of them, paced to be a courteous rate-limit citizen. This is the
    full-mirror mechanism — call it once per sourcebook to mirror the
    whole Handbook, see README.md.

    A dated (timeline_date) sourcebook crawl is never cached, same reason
    as a dated single-chapter lookup (crawl_chapter's own docstring): the
    on-disk cache is a single dateless slot per chapter, so writing a
    historical snapshot into it would corrupt every future undated lookup
    of that chapter. Caller gets the fetched data back either way — it's
    only the disk write that's skipped.
    """
    chapter_ids = chapter_ids_for_sourcebook(sourcebook_name, timeline_date=timeline_date)
    results = []
    for i, chapter_id in enumerate(chapter_ids):
        if i:
            time.sleep(_CRAWL_PACING_SECONDS)
        results.append(
            crawl_chapter(chapter_id, timeline_date=timeline_date, cache=not timeline_date)
        )
    return results
