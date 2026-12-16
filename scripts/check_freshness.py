#!/usr/bin/env python3
"""Report, per tracked document, whether the upstream text has changed
since it was last fetched. Strictly read-only: never re-parses, never
writes output/, never mutates the freshness manifest.

Usage: check_freshness.py [--source uk|eu|fca] [--include-eu] [--json]
       [--manifest PATH]

stdout is machine-readable (one line per document — JSON with --json,
otherwise "doc_id\\tstatus"); stderr carries human-readable progress,
warnings and the summary.

Exit codes: 0 = all checked documents are current, 1 = at least one is
drifted or unreachable, 2 = script error (bad manifest, unregistered
source, or an unexpected exception from a fetcher).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.freshness import MANIFEST_PATH, ManifestError, check_one, load_manifest  # noqa: E402


def _selected_entries(entries, source, include_eu):
    for entry in entries.values():
        if source is not None and entry.source != source:
            continue
        if entry.source == "eu" and not include_eu:
            continue
        yield entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=("uk", "eu", "fca"), default=None,
                         help="restrict to one source (default: all)")
    parser.add_argument("--include-eu", action="store_true",
                         help="include eu documents (needs Playwright against the EUR-Lex WAF)")
    parser.add_argument("--json", action="store_true", help="emit one JSON object per line to stdout")
    parser.add_argument("--manifest", default=str(MANIFEST_PATH),
                         help=f"path to the freshness manifest (default: {MANIFEST_PATH})")
    args = parser.parse_args(argv)

    try:
        entries = load_manifest(Path(args.manifest))
    except ManifestError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    selected = list(_selected_entries(entries, args.source, args.include_eu))
    if not selected:
        print(
            "no tracked documents matched (manifest empty, or --source/--include-eu excluded everything)",
            file=sys.stderr,
        )
        return 0

    exit_code = 0
    counts = {"current": 0, "drifted": 0, "unreachable": 0}
    for entry in selected:
        print(f"checking {entry.doc_id} ({entry.source})...", file=sys.stderr)
        try:
            result = check_one(entry)
        except Exception as error:  # a fetcher bug, not a fetch outcome — fail loud
            print(f"error: unexpected exception checking {entry.doc_id}: {error!r}", file=sys.stderr)
            return 2

        counts[result.status] += 1
        if result.status != "current":
            exit_code = 1

        if args.json:
            print(json.dumps(asdict(result)))
        else:
            print(f"{result.doc_id}\t{result.status}")
        print(f"{result.doc_id}: {result.status} — {result.detail}", file=sys.stderr)

    print(
        f"summary: {counts['current']} current, {counts['drifted']} drifted, "
        f"{counts['unreachable']} unreachable",
        file=sys.stderr,
    )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
