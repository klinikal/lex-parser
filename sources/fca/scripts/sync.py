"""Synchronise the configured FCA Handbook mirror.

    .venv/bin/python sources/fca/scripts/sync.py --dry-run
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root

from sources.fca.citation import UnparsableCitation, derive_chapter_id  # noqa: E402
from sources.fca.crawl import InvalidChapterId, cached_chapter, crawl_chapter  # noqa: E402
from sources.fca.fetch import FcaApiError  # noqa: E402
from sources.fca.scope import SCOPE  # noqa: E402
from sources.fca.tree import chapter_ids_for_sourcebook  # noqa: E402


class EmptyScopeExpansion(Exception):
    """A scope entry that names no chapters — an ``"all"`` entry whose
    sourcebook discovery returned nothing, or a literal empty tuple.
    Silently syncing nothing is the dangerous outcome here: the operator
    asked for a sourcebook and would get an exit 0 that reads as "mirror is
    up to date" while nothing was mirrored at all.
    """


def expand_scope(scope=SCOPE, tree: dict | None = None) -> list[tuple[str, str]]:
    """Return ``(chapter_id, label)`` pairs named by a scope table.

    Raises EmptyScopeExpansion if an entry expands to nothing — a typo'd
    sourcebook name, a tree fetch that came back empty, or an empty tuple.
    A chapter that does not parse raises UnparsableCitation; both are
    configuration errors and main() reports them as such.
    """
    chapters = []
    for sourcebook, configured_chapters in scope:
        if not configured_chapters:
            raise EmptyScopeExpansion(
                f'scope entry ("{sourcebook}", ()) names no chapters - use "all" '
                f"for the whole sourcebook or list the chapters wanted"
            )
        if configured_chapters == "all":
            discovered = list(chapter_ids_for_sourcebook(sourcebook, tree=tree))
            if not discovered:
                raise EmptyScopeExpansion(
                    f'scope entry ("{sourcebook}", "all") expanded to zero '
                    f"chapters - check the sourcebook name and that "
                    f"discovery returned a tree"
                )
            chapters.extend((chapter_id, chapter_id) for chapter_id in discovered)
            continue
        for chapter in configured_chapters:
            chapter_id, label = derive_chapter_id(f"{sourcebook} {chapter}")
            chapters.append((chapter_id, label))
    return chapters


def sync(scope=SCOPE, dry_run: bool = False, tree: dict | None = None) -> list[dict]:
    """Report the configured chapters as dry-run, cached, fetched, or failed."""
    results = []
    for chapter_id, label in expand_scope(scope, tree=tree):
        if dry_run:
            results.append({"status": "dry-run", "chapter_id": chapter_id, "label": label})
            continue

        try:
            if cached_chapter(chapter_id) is not None:
                status = "cached"
            else:
                crawl_chapter(chapter_id)
                status = "fetched"
            results.append({"status": status, "chapter_id": chapter_id, "label": label})
        except (FcaApiError, InvalidChapterId) as error:
            results.append(
                {"status": "failed", "chapter_id": chapter_id, "label": label, "error": str(error)}
            )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synchronise the configured FCA Handbook mirror.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "list the chapters that would be synced without reading the cache or "
            'fetching any chapter; an "all" entry still discovers the sourcebook\'s '
            "chapter list (one read-only tree request)"
        ),
    )
    args = parser.parse_args(argv)

    try:
        results = sync(scope=SCOPE, dry_run=args.dry_run)
    except (EmptyScopeExpansion, UnparsableCitation) as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    for result in results:
        line = f"{result['status']}: {result['label']} ({result['chapter_id']})"
        if result["status"] == "failed":
            line += f": {result['error']}"
        print(line)
    return 1 if any(result["status"] == "failed" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
